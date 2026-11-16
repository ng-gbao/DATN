"""Own only synthetic brokers created for this pytest sandbox."""
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from scripts.provision import tool_environment


class Brokers:
    def __init__(self):
        root = Path(os.environ['GW_TEST_ISOLATED']).resolve()
        if root != Path.cwd().resolve() or not root.parent.name.startswith('datn-gateway-test-'):
            raise RuntimeError('Broker fixture requires the disposable runner sandbox')
        self.root = root
        self.settings = json.loads((root/'.local/isolated-tests.json').read_text())
        self.processes, self.handles = {}, {}

    def start(self, name):
        if name in self.processes and self.processes[name].poll() is None:
            return
        path = self.root/f'.local/{name}-broker.log'
        handle = path.open('a')
        self.handles[name] = handle
        process = subprocess.Popen([self.settings['broker'], '-c', str(self.root/f'.local/runtime/{name}.conf')],
                                   stdout=handle, stderr=subprocess.STDOUT,
                                   env=tool_environment(self.settings['broker']))
        self.processes[name] = process
        port = self.settings[name+'_port']
        until = time.monotonic()+8
        while time.monotonic() < until:
            if process.poll() is not None:
                raise RuntimeError(f'Synthetic {name} broker exited; check its private sandbox log')
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.1):
                    return
            except OSError:
                time.sleep(.03)
        raise RuntimeError('Synthetic broker startup timed out')

    def stop(self, name):
        process = self.processes.get(name)
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait(5)
        if name in self.handles:
            self.handles.pop(name).close()

    def logs(self, name):
        return (self.root/f'.local/{name}-broker.log').read_text()

    def close(self):
        for name in list(self.processes):
            self.stop(name)
