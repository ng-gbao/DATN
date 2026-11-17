"""Fast feedback or complete software release gate. Never deploys hardware or deletes volumes."""
import argparse
import subprocess
import sys
import shutil
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def run(command,cwd=ROOT):
    print('+ '+' '.join(map(str,command)),flush=True)
    subprocess.run(list(map(str,command)),cwd=cwd,check=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full',action='store_true')
    parser.add_argument('--build-ca',type=Path)
    args=parser.parse_args()
    gateway=ROOT/'Gateway/.venv/bin/python';server=ROOT/'Server/.venv/bin/python'
    for command in ([sys.executable,'-B','tools/check_m04_contract.py'],
                    [sys.executable,'-B','tools/generate_m04_runtime.py','--check'],
                    [sys.executable,'-B','tools/generate_node_contract.py','--check'],
                    [sys.executable,'-B','tools/generate_m04_dashboard.py','--check'],
                    [sys.executable,'-B','-m','unittest','discover','-s','tools','-p','test_*.py'],
                    [sys.executable,'Node/test/run_host.py'],
                    [sys.executable,'-B','tools/check_links.py'],
                    [server,'-m','ruff','check','server','scripts','tests']):
        run(command,ROOT/'Server' if 'ruff' in command else ROOT)
    run([gateway,'-B','tools/check_m04_contract.py','--target'])
    run([gateway,'-B','Gateway/scripts/ci-test.py'] if args.full else [gateway,'-B','Gateway/scripts/ci-test.py','--unit-only'])
    run([server,'-m','pytest','-q','-m','not integration'],ROOT/'Server')
    if args.full:
        pio=ROOT/'.venv/bin/pio'
        (ROOT/'work').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='node-release-',dir=ROOT/'work') as temporary:
            node=Path(temporary)
            tracked=subprocess.check_output(['git','ls-files','Node'],cwd=ROOT,text=True).splitlines()
            for name in tracked:
                target=node/Path(name).relative_to('Node');target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,target)
            # Never read or overwrite the operator's private Wi-Fi/MQTT/OTA header.
            shutil.copyfile(node/'include/secrets.example.h',node/'include/secrets.h')
            for environment in ('usb','ota'):
                run([pio,'run','-e',environment],node)
        command=[server,'-B','-m','scripts.verify','--m04','--gateway-python',gateway]
        if args.build_ca:command += ['--build-ca',args.build_ca.resolve()]
        run(command,ROOT/'Server')
        run([sys.executable,'-B','tools/security.py','--self-test'])
    print('PASS: '+('complete local release gate' if args.full else 'fast feedback gate')+'. Physical deployment pending.')
if __name__=='__main__':main()
