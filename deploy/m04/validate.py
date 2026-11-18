"""Read-only validation of a prepared Pi package; never certifies radio hardware."""

import argparse
import configparser
import ipaddress
import json
import re
import tomllib
from pathlib import Path


def result(name, status, detail):
    return dict(check=name, status=status, detail=detail)


def lines(path):
    return [
        line.strip()
        for line in path.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def validate(directory, observed=None):
    """Validate public settings, then compare optional read-only observations."""
    directory = Path(directory)
    checks = []

    def require(name, condition, detail):
        checks.append(result(name, "PASS" if condition else "FAIL", detail))

    try:
        files = {
            p.name: "\n".join(lines(p)) for p in directory.iterdir() if p.is_file()
        }
        required = [
            "NetworkManager.conf",
            "create-ap.sh",
            "hostapd.conf",
            "dnsmasq.conf",
            "chrony.conf",
            "mosquitto.conf",
            "local.acl",
            "gateway.toml",
            "segmentation.nft",
            "datn-node-ap.service",
            "datn-hostapd.service",
            "datn-dhcp.service",
            "datn-local-broker.service",
            "simugw-m04.service",
            "chrony-ap.conf",
            "datn-node-guard.service",
        ]
        if any(name not in files for name in required):
            return [
                result(
                    "configuration",
                    "FAIL",
                    "Missing package files; prepare a complete new directory.",
                )
            ]
        require(
            "network_ownership",
            "unmanaged-devices=interface-name:wlan1" in files["NetworkManager.conf"]
            and "interface-name:wlan0" not in files["NetworkManager.conf"],
            "Only wlan1 may be unmanaged; preserve wlan0.",
        )
        ap = files["hostapd.conf"]
        require(
            "ap_interface",
            "interface=wlan1" in ap and "driver=nl80211" in ap,
            "AP must use wlan1/nl80211.",
        )
        channel = re.search(r"^channel=(\d+)$", ap, re.M)
        checks.append(
            result(
                "ap_channel",
                "PASS" if channel and 1 <= int(channel[1]) <= 14 else "UNVERIFIED",
                "Review regulatory country and actual associated STA channel; placeholders are not deployment-ready.",
            )
        )
        require(
            "ap_authentication",
            all(
                x in ap
                for x in [
                    "wpa=2",
                    "wpa_key_mgmt=WPA-PSK",
                    "rsn_pairwise=CCMP",
                    "wpa_psk_file=",
                ]
            ),
            "Private PSK file required.",
        )
        dhcp = files["dnsmasq.conf"]
        require(
            "dhcp_binding",
            all(
                x in dhcp
                for x in [
                    "interface=wlan1",
                    "listen-address=192.168.50.1",
                    "bind-interfaces",
                    "port=0",
                    "dhcp-range=192.168.50.100,192.168.50.199,255.255.255.0,1h",
                    "dhcp-option=42,192.168.50.1",
                ]
            ),
            "DHCP-only AP binding/subnet and local NTP.",
        )
        ntp = files["chrony.conf"]
        require(
            "ntp_policy",
            not re.search(r"^local\b", ntp, re.M)
            and "allow 192.168.50.0/24" in ntp
            and "bindaddress 192.168.50.1" in ntp
            and bool(re.search(r"^(server|pool)\s+\S+", ntp, re.M)),
            "Trusted upstream required; no fake local stratum.",
        )
        mqtt = files["mosquitto.conf"]
        listeners = re.findall(r"^listener (.+)$", mqtt, re.M)
        require(
            "mqtt_exposure",
            set(listeners) == {"1883 127.0.0.1", "1883 192.168.50.1"},
            "Only loopback and AP listeners permitted.",
        )
        require(
            "mqtt_policy",
            all(
                x in mqtt.splitlines()
                for x in [
                    "allow_anonymous false",
                    "retain_available false",
                    "max_qos 1",
                    "persistence true",
                ]
            ),
            "Authentication, retain prohibition, QoS1 and persistence required.",
        )
        require(
            "mqtt_acl",
            files["local.acl"].splitlines()
            == [
                "user node_01",
                "topic write node/node_01/data",
                "user node_02",
                "topic write node/node_02/data",
                "user gateway_local",
                "topic read node/+/data",
            ],
            "Exact registered-device write and Gateway read ACL.",
        )
        gw = tomllib.loads(files["gateway.toml"])
        upstream = gw["server_mqtt"]
        require(
            "upstream_tls",
            upstream["tls_enabled"] is True
            and upstream["port"] == 8884
            and bool(upstream["ca_cert_path"]),
            "Verified TLS CA/SAN; physical host8884 to container8883 mapping.",
        )
        require(
            "durable_paths",
            gw["replay"]["sqlite_path"] == "/var/lib/simugw/replay.sqlite3",
            "Preserve existing SQLite state path; never reset on rollout.",
        )
        require(
            "segmentation",
            all(
                x in files["segmentation.nft"]
                for x in [
                    'iifname "wlan1" oifname "wlan0" drop',
                    'iifname "wlan0" oifname "wlan1" ct state new drop',
                ]
            )
            and "flush ruleset" not in files["segmentation.nft"],
            "Additive segmentation, never flush installed rules.",
        )
        for name, dependencies in {
            "datn-node-ap.service": ["NetworkManager.service"],
            "datn-hostapd.service": ["datn-node-ap.service"],
            "datn-dhcp.service": [
                "datn-node-ap.service",
                "datn-hostapd.service",
                "datn-node-guard.service",
            ],
            "datn-local-broker.service": [
                "datn-node-ap.service",
                "datn-node-guard.service",
            ],
            "datn-node-guard.service": ["datn-node-ap.service"],
            "chrony-ap.conf": ["datn-node-ap.service"],
            "simugw-m04.service": [
                "datn-local-broker.service",
                "network-online.target",
                "chrony.service",
            ],
        }.items():
            unit = configparser.ConfigParser(interpolation=None, strict=False)
            unit.read_string(files[name])
            after = unit["Unit"].get("After", "").split()
            require(
                "order:" + name,
                all(x in after for x in dependencies),
                "Explicit service dependency ordering required.",
            )
        require(
            "gateway_service",
            all(
                x in files["simugw-m04.service"]
                for x in [
                    "EnvironmentFile=/etc/simugw/gateway.env",
                    "StateDirectory=simugw",
                    "Restart=on-failure",
                    "chronyc waitsync",
                    "/Gateway/.venv/bin/python",
                ]
            ),
            "Locked venv, private environment, durable state and UTC startup gate.",
        )
        checks.append(
            result(
                "resolved_settings",
                "UNVERIFIED"
                if any("REPLACE_" in x for x in files.values())
                else "PASS",
                "Resolve and review every site-specific placeholder privately.",
            )
        )
    except (OSError, ValueError, KeyError, configparser.Error):
        return [
            result(
                "configuration",
                "FAIL",
                "Unreadable or malformed configuration; inspect privately.",
            )
        ]
    observed = observed or {}
    for name, predicate, guidance in [
        (
            "ap_present",
            lambda o: o["ap_present"] is True,
            "wlan1 must exist; inspect AP creation service.",
        ),
        (
            "nm_ownership",
            lambda o: o["ap_managed"] is False and o["sta_managed"] is True,
            "NetworkManager must retain wlan0 and release only wlan1.",
        ),
        (
            "ap_subnet",
            lambda o: ipaddress.ip_interface(o["ap_address"])
            == ipaddress.ip_interface("192.168.50.1/24"),
            "wlan1 must have the approved subnet.",
        ),
        (
            "same_radio_channel",
            lambda o: o["ap_phy"] == o["sta_phy"]
            and o["sta_channel"] == o["ap_channel"]
            and o["channel_combination_verified"] is True,
            "Confirm phy combinations and current STA/AP channel on hardware.",
        ),
        (
            "dhcp_conflict",
            lambda o: o["dhcp_conflict"] is False,
            "Reconcile existing DHCP ownership before installation.",
        ),
        (
            "ntp_synchronized",
            lambda o: o["ntp_synchronized"] is True,
            "Restore a trusted synchronized chrony source; never fake UTC.",
        ),
    ]:
        try:
            passed = predicate(observed)
            checks.append(result(name, "PASS" if passed else "FAIL", guidance))
        except KeyError:
            checks.append(result(name, "UNVERIFIED", guidance))
        except (TypeError, ValueError):
            checks.append(
                result(name, "FAIL", "Malformed observation; inspect privately.")
            )
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory", type=Path, default=Path(__file__).parent / "templates"
    )
    args = parser.parse_args()
    checks = validate(args.directory)
    print(json.dumps(checks, indent=2))
    raise SystemExit(1 if any(c["status"] == "FAIL" for c in checks) else 0)


if __name__ == "__main__":
    main()
