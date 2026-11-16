import tomllib
import ssl
from pathlib import Path

def server_tls(section):
    """Fail closed, including callers constructing a Forwarder without load()."""
    if section.get("tls_enabled") is not True:
        raise ValueError("Server TLS is mandatory (tls_enabled must be true)")
    trust = section.get("tls_trust", "ca_file")
    if trust == "system":
        return ssl.create_default_context()
    if trust != "ca_file" or not section.get("ca_cert_path"):
        raise ValueError("Server TLS requires a CA file or explicit tls_trust = system")
    return ssl.create_default_context(cafile=section["ca_cert_path"])

def load(environment="config/vm.toml"):
    with open("config/common.toml", "rb") as f:
        config = tomllib.load(f)
    with open(environment, "rb") as f:
        overrides = tomllib.load(f)
    def merge(a, b):
        for k, v in b.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                merge(a[k], v)
            else:
                a[k] = v
    merge(config, overrides)
    server_tls(config["server_mqtt"])
    for section, key, maximum in [("ingress", "max_queue_bytes", 1048576),
                                   ("ingress", "max_queue_messages", 1000),
                                   ("storage", "database_max_bytes", 67108864),
                                   ("storage", "budget_bytes", 268435456)]:
        value = config[section][key]
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"Invalid finite resource bound: {section}.{key}")
    import math
    bounds = {"max_pending_messages": (1, 100000), "max_pending_bytes": (1024, 33554432),
              "wal_max_bytes": (2097152, 16777216), "min_free_bytes": (0, 1073741824),
              "batch_size": (1, 100), "retry_initial_seconds": (0.1, 300),
              "retry_max_seconds": (0.1, 3600), "max_per_second": (0.1, 100),
              "poll_interval_seconds": (0.01, 1)}
    integer_keys = {"max_pending_messages", "max_pending_bytes", "wal_max_bytes", "min_free_bytes", "batch_size"}
    for key, (low, high) in bounds.items():
        value = config["outbox"][key]
        if (type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high
                or (key in integer_keys and type(value) is not int)):
            raise ValueError(f"Invalid finite outbox bound: {key}")
    if config["outbox"]["retry_max_seconds"] < config["outbox"]["retry_initial_seconds"]:
        raise ValueError("Outbox retry maximum must be >= initial interval")
    if config["replay"]["cache_ttl_seconds"] < 600:
        raise ValueError("Replay TTL must be at least 600 seconds")
    if not Path(config["validation"]["schema_path"]).is_file():
        raise ValueError("Schema missing")
    return config
