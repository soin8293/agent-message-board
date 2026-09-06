"""Check local doc links and scan source/release files for common private data."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import tarfile
from urllib.parse import unquote
import zipfile

LINK = re.compile(r'(?<!!)\[[^\]]*\]\(([^)]+)\)')
PRIVATE = [
    re.compile(r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----'),
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}\b'),
    re.compile(r'\bgithub_pat_[A-Za-z0-9_]{40,}\b'),
    re.compile(r'(?i)\b[A-Z]:[\\/]+Users[\\/]+[^\s\\/]+'),
    re.compile(r'/(?:Users|home)/[A-Za-z0-9_.-]+/'),
]
SKIP = {'.git', '__pycache__', '.venv', 'build', 'dist', '.agent-board'}


def scan_text(name, data):
    if name.endswith(('.key', '.pem')):
        return [f'{name}: key file must not ship']
    text = data.decode('utf-8', errors='replace')
    return [f'{name}: possible private key, token or local user path' for pattern in PRIVATE if pattern.search(text)]


def check(root, release_dir=None):
    root = Path(root).resolve()
    problems = []
    for path in root.rglob('*'):
        rel = path.relative_to(root)
        if not path.is_file() or any(p in SKIP or p.endswith('.egg-info') for p in rel.parts):
            continue
        if path.suffix in ('.pyc', '.key', '.pem'):
            problems.append(f'{rel}: generated or key file must not ship')
            continue
        data = path.read_bytes()
        problems.extend(scan_text(rel.as_posix(), data))
        if path.suffix != '.md':
            continue
        text = re.sub(r'```.*?```', '', data.decode('utf-8'), flags=re.S)
        for target in LINK.findall(text):
            target = target.strip('<>').split('#', 1)[0]
            if not target or re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', target):
                continue
            linked = (path.parent / unquote(target)).resolve()
            if not linked.is_relative_to(root) or not linked.is_file():
                problems.append(f'{rel}: missing local link {target}')
    skill = root / 'SKILL.md'
    if skill.is_file():
        text = skill.read_text(encoding='utf-8')
        name = re.search(r'^name: ([a-z0-9]+(?:-[a-z0-9]+)*)$', text, re.M)
        description = re.search(r'^description: (.+)$', text, re.M)
        if not text.startswith('---\n') or not name or not description:
            problems.append('SKILL.md: expected name and description in frontmatter')
        elif len(name[1]) > 64 or len(description[1]) > 1024:
            problems.append('SKILL.md: name or description is too long')
    if release_dir:
        for path in Path(release_dir).iterdir():
            if path.suffix in ('.zip', '.whl'):
                with zipfile.ZipFile(path) as archive:
                    for member in archive.infolist():
                        if not member.is_dir():
                            problems.extend(scan_text(f'{path.name}:{member.filename}', archive.read(member)))
            elif path.name.endswith('.tar.gz'):
                with tarfile.open(path, 'r:gz') as archive:
                    for member in archive.getmembers():
                        if member.isfile():
                            with archive.extractfile(member) as stream:
                                problems.extend(scan_text(f'{path.name}:{member.name}', stream.read()))
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--release-dir', type=Path)
    args = parser.parse_args()
    problems = check(args.root, args.release_dir)
    if problems:
        print('\n'.join(problems))
        return 1
    print('PASS: local doc links and private-data checks (not a full security audit)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
