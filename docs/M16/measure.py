import json,sys
from pathlib import Path
from results import metrics
from analyze import analyze
from collections import Counter
for name in sys.argv[1:]:
    path=Path(name)
    import tempfile,gzip,shutil
    raw=path
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        path=Path(tmp)/raw.name
        path.mkdir()
        for item in raw.iterdir():
            if item.suffix=='.gz':
                with gzip.open(item,'rb') as src,(path/item.stem).open('xb') as dst:
                    shutil.copyfileobj(src,dst)
            else:
                (path/item.name).symlink_to(item.resolve())
        a=analyze(path)
        m=metrics(path)
        path=raw
    selected={key:value for key,value in a.items() if not isinstance(value,list) or key in ('resources','traffic','clock_samples','crosshost_samples')}
    report={'measurements':selected,'window':m}
    (path/'b14.json').write_text(json.dumps(report,indent=2))
    print(path.name, m['offered'], m['offer_pending_growth'], m['drain_s'], m['cpu_seconds'])
    if not (path.parent.parent/'keys.txt').exists():
        (path.parent.parent/'keys.txt').write_text(str(list(a))+'\n'+str(list(m['latency'])))
