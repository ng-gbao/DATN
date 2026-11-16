"""Update only provisioned project broker limits; preserve credentials and evidence."""
from pathlib import Path
import shutil
import time

root=Path.cwd()
limits=(root/'config/broker-limits.conf').read_text().splitlines()
names={line.split()[0] for line in limits if line and not line.startswith('#')}
backup=root/'.local/history'/('broker-limits-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime()))
backup.mkdir(parents=True,mode=0o700)
for name in ('local','server'):
    path=root/f'.local/runtime/{name}.conf'
    old=path.read_text().splitlines()
    assert f'password_file {root}/.local/runtime/{name}.passwd' in old, 'Not a project broker'
    shutil.copy2(path,backup/path.name)
    kept=[line for line in old if not line.split() or line.split()[0] not in names]
    path.write_text('\n'.join(kept+limits)+'\n')
print('Updated project runtime limits; restart simugw-local and simugw-server to apply. Backup:',backup)
