"""Install a self-contained skill without overwriting unrecognized user changes."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.install-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def installation_lock(destination):
    """OS-owned lock is released even if the installer process dies."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (destination.parent / '.agent-discussion.install.lock').open('a+b') as stream:
        if stream.seek(0, os.SEEK_END) == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('another skill installation is running; retry after it finishes') from None
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def install(destination, source=None):
    destination = Path(destination).resolve()
    if destination.name != 'agent-discussion':
        raise ValueError('destination folder must be named agent-discussion')
    with installation_lock(destination):
        return _install(destination, source)


def _install(destination, source):
    source = Path(source or Path(__file__).resolve().parents[1])
    files = {}
    template = source / 'skills' / 'agent-discussion'
    for file in template.rglob('*'):
        if file.is_file() and '__pycache__' not in file.parts:
            files[file.relative_to(template).as_posix()] = file.read_bytes()
    if 'SKILL.md' not in files:
        raise ValueError('source is missing skills/agent-discussion/SKILL.md')
    for name in ('__init__.py', 'board.py', 'discussion.py', 'discussion_providers.py', 'discussion_metrics.py', 'viewer.py'):
        files['scripts/' + name] = (source / 'scripts' / name).read_bytes()
    for file in (source / 'scripts' / 'viewer_static').iterdir():
        if file.is_file() and file.suffix in {'.py', '.html', '.css', '.js'}:
            files['scripts/viewer_static/' + file.name] = file.read_bytes()
    files['LICENSE'] = (source / 'LICENSE').read_bytes()
    files['requirements-providers.lock'] = (source / 'requirements-providers.lock').read_bytes()
    for name in ('LICENSE', 'NOTICE.md'):
        files['third_party/DebateLLM/' + name] = (source / 'third_party' / 'DebateLLM' / name).read_bytes()
    marker = destination / 'installation.json'
    previous_files = {}
    if destination.exists():
        if marker.exists():
            previous = json.loads(marker.read_text(encoding='utf-8'))
            if not isinstance(previous, dict) or previous.get('skill') != 'agent-discussion' or previous.get('format') != 1 or not isinstance(previous.get('files'), dict):
                raise ValueError('invalid installation manifest; nothing overwritten')
            previous_files = previous['files']
            for name, expected in previous_files.items():
                if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts:
                    raise ValueError('invalid path in installation manifest; nothing overwritten')
                path = destination / name
                allowed = [expected] + ([digest(files[name])] if name in files else [])
                if not path.is_file() or digest(path.read_bytes()) not in allowed:
                    raise ValueError('installed file changed; preserve/reconcile it before update: ' + name)
    for name, data in files.items():
        path = destination / name
        if not path.resolve().is_relative_to(destination):
            raise ValueError('installed path leaves the skill folder: ' + name)
        if path.exists() and name not in previous_files and (not path.is_file() or path.read_bytes() != data):
            raise ValueError('unmanaged file would be overwritten: ' + name)
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = destination / name
        if target.is_file() and target.read_bytes() == data:
            continue
        atomic_write(target, data)
    manifest = {'skill': 'agent-discussion', 'format': 1, 'files': {name: digest(data) for name, data in sorted(files.items())}}
    for name, expected in manifest['files'].items():
        if digest((destination / name).read_bytes()) != expected:
            raise ValueError('installation readback mismatch: ' + name)
    atomic_write(marker, (json.dumps(manifest, indent=2) + '\n').encode('utf-8'))
    return {'destination': str(destination), 'verified_files': len(files), 'implicit_invocation': True}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination', type=Path, default=Path.home() / '.codex' / 'skills' / 'agent-discussion')
    a = p.parse_args(argv)
    try:
        print(json.dumps(install(a.destination), indent=2))
    except (ValueError, OSError) as exc:
        p.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    main()
