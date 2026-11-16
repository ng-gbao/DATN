"""Offline Markdown file-link checks against versioned (or new unignored) paths."""
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def targets(text):
    fenced = False
    fence = ''
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith(('```', '~~~')):
            mark = stripped[:3]
            if not fenced:
                fenced, fence = True, mark
            elif fence == mark:
                fenced = False
            continue
        if fenced:
            continue
        for match in re.finditer(r'!?\[[^\]]*\]\(\s*(<[^>]+>|[^\s)]+)', line):
            yield number, match[1].strip('<>')
        match = re.match(r'^\s*\[[^\]]+\]:\s*(<[^>]+>|\S+)', line)
        if match:
            yield number, match[1].strip('<>')


def problems(root, paths):
    root = root.resolve()
    known = {str(Path(p)) for p in paths}
    errors = []
    checked = 0
    for name in sorted(known):
        if not name.endswith('.md'):
            continue
        for line, target in targets((root/name).read_text()):
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            checked += 1
            resolved = (root/name).parent / unquote(url.path)
            try:
                relative = str(resolved.resolve().relative_to(root))
            except ValueError:
                errors.append((name, line, target)); continue
            if relative not in known and not any(p.startswith(relative.rstrip('/')+'/') for p in known):
                errors.append((name, line, target))
    return checked, errors


def main():
    paths = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT).decode().split('\0')[:-1]
    checked, errors = problems(ROOT, paths)
    for path, line, target in errors:
        print(f'{path}:{line}: missing repository target: {target}')
    print(f'{"FAIL" if errors else "PASS"}: {checked} internal file links checked; {len(errors)} broken; external URLs and anchors not fetched')
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
