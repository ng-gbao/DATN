"""Prepare public deployment files in a NEW directory; never installs or creates secrets."""
import argparse
import hashlib
import json
from pathlib import Path
TEMPLATES = Path(__file__).resolve().parent/'templates'

def prepare(destination):
    destination = Path(destination).absolute()
    if destination != destination.resolve() or destination.exists():
        raise ValueError('Require a new non-symlinked destination; existing configuration is preserved')
    destination.mkdir(parents=True, mode=0o700)
    manifest = {}
    for source in sorted(TEMPLATES.iterdir()):
        data = source.read_bytes()
        (destination/source.name).write_bytes(data)
        (destination/source.name).chmod(0o644)
        manifest[source.name] = hashlib.sha256(data).hexdigest()
    (destination/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(); manifest=prepare(args.output)
    print(f'Prepared {len(manifest)} public templates. Review placeholders; nothing installed or started.')
if __name__=='__main__': main()
