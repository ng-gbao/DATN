"""Provision a fresh testbed atomically; never replace an existing runtime/state."""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import sysconfig
import tempfile
from pathlib import Path

REQUIRED = ('credentials.json', 'gateway.env', 'local.conf', 'server.conf',
            'local.passwd', 'server.passwd', 'mock-ca.crt', 'wrong-ca.crt', 'server.crt',
            'mock-ca.key', 'wrong-ca.key', 'server.key')


def tool_environment(executable):
    lib = Path(executable).resolve().parent.parent / 'lib' / sysconfig.get_config_var('MULTIARCH')
    return dict(os.environ, LD_LIBRARY_PATH=str(lib) + ':' + os.environ.get('LD_LIBRARY_PATH', ''))


def provision(root, local_port=1883, server_port=8883, password_tool=None):
    root = Path(root).resolve()
    if not (1 <= local_port <= 65535 and 1 <= server_port <= 65535) or local_port == server_port:
        raise ValueError('Two distinct valid broker ports are required')
    local, runtime = root / '.local', root / '.local/runtime'
    if local.is_symlink() or runtime.is_symlink():
        raise ValueError('Refusing symlinked runtime directories')
    if runtime.exists():
        if all((runtime / name).is_file() and not (runtime / name).is_symlink() for name in REQUIRED):
            return False
        raise ValueError('Incomplete runtime exists; preserve it and review recovery before provisioning')
    for name in ['local.acl', 'server.acl', 'broker-limits.conf']:
        if not (root / 'config' / name).is_file():
            raise ValueError('Missing public broker configuration')
    password_tool = Path(password_tool or shutil.which('mosquitto_passwd') or
                         root / '.tools/mosquitto/usr/bin/mosquitto_passwd')
    if not password_tool.is_file() or not os.access(password_tool, os.X_OK) or not shutil.which('openssl'):
        raise ValueError('Install OpenSSL and mosquitto_passwd before provisioning')
    local.mkdir(parents=True, exist_ok=True, mode=0o700)
    if local.stat().st_mode & 0o077:
        raise ValueError('Protect the existing .local directory with mode 0700 before provisioning')
    stage = Path(tempfile.mkdtemp(prefix='.runtime-', dir=local))
    old_umask = os.umask(0o077)
    try:
        users = ['node_01', 'node_02', 'gateway_local', 'gateway_server', 'receiver']
        credentials = {user: secrets.token_urlsafe(24) for user in users}
        (stage / 'credentials.json').write_text(json.dumps(credentials))
        for name, members in [('local', users[:3]), ('server', users[3:])]:
            path = stage / (name + '.passwd')
            path.write_text(''.join(f'{user}:{credentials[user]}\n' for user in members))
            subprocess.run([str(password_tool), '-U', str(path)], env=tool_environment(password_tool),
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        def openssl(*args):
            subprocess.run(['openssl', *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for ca in ['mock', 'wrong']:
            openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(stage/f'{ca}-ca.key'),
                    '-out', str(stage/f'{ca}-ca.crt'), '-days', '365', '-subj', f'/CN=SimuGW {ca} test CA',
                    '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
        openssl('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(stage/'server.key'),
                '-out', str(stage/'server.csr'), '-subj', '/CN=localhost')
        (stage/'extensions.cnf').write_text('subjectAltName=DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n')
        openssl('x509', '-req', '-in', str(stage/'server.csr'), '-CA', str(stage/'mock-ca.crt'),
                '-CAkey', str(stage/'mock-ca.key'), '-CAcreateserial', '-out', str(stage/'server.crt'),
                '-days', '365', '-extfile', str(stage/'extensions.cnf'))
        for name, port in [('local', local_port), ('server', server_port)]:
            lines = [f'listener {port} 127.0.0.1', 'allow_anonymous false',
                     f'password_file {runtime}/{name}.passwd', f'acl_file {root}/config/{name}.acl',
                     'persistence false', 'log_dest stdout', 'log_type all', 'connection_messages true']
            lines += (root/'config/broker-limits.conf').read_text().splitlines()
            lines += ['retain_available false', 'max_qos 1']
            if name == 'server':
                lines += [f'certfile {runtime}/server.crt', f'keyfile {runtime}/server.key', 'tls_version tlsv1.2']
            (stage/f'{name}.conf').write_text('\n'.join(lines)+'\n')
        (stage/'gateway.env').write_text('\n'.join([
            'GW_LOCAL_MQTT_USERNAME=gateway_local', f"GW_LOCAL_MQTT_PASSWORD={credentials['gateway_local']}",
            'GW_SERVER_MQTT_USERNAME=gateway_server', f"GW_SERVER_MQTT_PASSWORD={credentials['gateway_server']}"] )+'\n')
        for path in stage.iterdir():
            path.chmod(0o600)
        # rename refuses an existing nonempty directory, including a concurrent provisioner.
        stage.rename(runtime)
        return True
    finally:
        os.umask(old_umask)
        if stage.exists():
            shutil.rmtree(stage)  # only this attempt's new, unpublished staging directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--local-port', type=int, default=1883)
    parser.add_argument('--server-port', type=int, default=8883)
    parser.add_argument('--password-tool', type=Path)
    args = parser.parse_args()
    try:
        created = provision(args.root, args.local_port, args.server_port, args.password_tool)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Never include subprocess output or generated credential content.
        parser.exit(1, f'Provisioning failed ({type(error).__name__}); existing runtime/state preserved.\n')
    print('Protected test runtime created.' if created else 'Existing complete runtime preserved; nothing regenerated.')


if __name__ == '__main__':
    main()
