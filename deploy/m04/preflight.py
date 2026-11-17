"""Read-only inspection. Output is private evidence, never deployment qualification."""
import argparse
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path

COMMANDS = {
    'gateway': [['ip','-j','address'],['iw','dev'],['iw','phy'],
                ['nmcli','-t','-f','DEVICE,TYPE,STATE','device'],
                ['chronyc','tracking'],['chronyc','sources','-v'],['ss','-lntup']],
    'server': [['docker','version','--format','{{.Server.Version}}'],['docker','compose','version'],['ss','-lntup']],
}

def inspect(role):
    checks=[]
    for command in COMMANDS[role]:
        if not shutil.which(command[0]):
            checks.append({'command':command,'status':'UNAVAILABLE'});continue
        try:
            result=subprocess.run(command,capture_output=True,text=True,timeout=10)
            checks.append({'command':command,'status':'OBSERVED' if result.returncode==0 else 'UNVERIFIED',
                           'returncode':result.returncode,'output':result.stdout[:16000]})
        except subprocess.TimeoutExpired:
            checks.append({'command':command,'status':'TIMEOUT'})
    return {'role':role,'platform':platform.platform(),'qualification':'INSPECTION_ONLY',
            'hardware_acceptance':'PENDING','checks':checks}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--role',choices=COMMANDS,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists() or args.output.is_symlink(): parser.error('refusing to overwrite evidence')
    os.umask(0o077); args.output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    args.output.write_text(json.dumps(inspect(args.role),indent=2)+'\n')
    print('Read-only inspection saved. Network, UTC and hardware readiness are not certified.')
if __name__=='__main__': main()
