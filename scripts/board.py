"""Filesystem namespace communication. Python 3.10+, no required dependencies."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

TYPES = frozenset('HELP INFO Q ASK ANSWER RESULT IDEA OFFER URG NOTE REPLY STATUS HOLD VETO STOP GO ACK OWNER R'.split())
HANDLE = re.compile(r'[A-Z0-9][A-Z0-9-]{0,11}\Z')
ID = re.compile(r'[0-9a-f]{16}-[0-9a-f]{24}\Z')
ENTRY = re.compile(r'zz([A-Z]+)_([A-Z0-9-]+)_TO_([A-Z0-9-]+)_R_([0-9a-f-]+)_([0-9a-f]{16}-[0-9a-f]{24})_([SO])_(.*)\Z')
MAX_TEXT = 1024 * 1024
MAX_FILE = 16 * 1024 * 1024


def handle(value):
    if not value.isascii():
        raise ValueError('handle/topic must be ASCII')
    value = value.upper()
    if not HANDLE.fullmatch(value):
        raise ValueError('handle/topic must be 1–12 ASCII letters, digits or hyphens, starting alphanumeric')
    return value


def encode(text):
    # Underscore means space; escape all other bytes except ASCII alphanumerics.
    return ''.join(chr(b) if 48 <= b <= 57 or 65 <= b <= 90 or 97 <= b <= 122
                   else '_' if b == 32 else f'~{b:02X}' for b in text.encode('utf-8'))


def decode(text):
    if not re.fullmatch(r'(?:[A-Za-z0-9_]|~[0-9A-F]{2})*', text):
        raise ValueError('invalid encoded text')
    raw = bytearray()
    i = 0
    while i < len(text):
        if text[i] == '~':
            raw.append(int(text[i+1:i+3], 16)); i += 3
        else:
            raw.append(32 if text[i] == '_' else ord(text[i])); i += 1
    return raw.decode('utf-8')


def new_id():
    return f'{time.time_ns() // 1000:016x}-{secrets.token_hex(12)}'


def check_id(value):
    if not ID.fullmatch(value):
        raise ValueError('invalid ID')
    return value


def compact(value):
    # Prevent terminal escapes/control characters from executing in default output.
    return json.dumps(value, ensure_ascii=True)[1:-1]


def write_bytes(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


class Board:
    def __init__(self, root):
        # Resolve the explicitly configured anchor, including macOS /var aliases.
        # Links introduced beneath that anchor remain forbidden by safe().
        self.root = Path(root).resolve()
        self.metrics = {'scandir_calls': 0, 'entries_examined': 0, 'payload_reads': 0}

    def safe(self, path):
        path = Path(path).absolute()
        if '..' in path.parts:
            raise ValueError('parent traversal is unsupported')
        try:
            path.relative_to(self.root)
        except ValueError:
            raise ValueError('path outside board') from None
        for part in (path, *path.parents):
            if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
                raise ValueError('symlinks/junctions are unsupported')
        if len(str(path)) > 240:
            raise ValueError('path too long; choose a shorter board root')
        return path

    def init(self):
        if (self.root / 'VERSION').exists():
            self.require(wait_for_init=True)
        for name in ('board', 'inbox', 'channels', 'files', 'identities'):
            self.safe(self.root / name).mkdir(parents=True, exist_ok=True)
        marker = self.root / 'VERSION'
        try:
            write_bytes(marker, b'1\n')
        except FileExistsError:
            self.require(wait_for_init=True)
        return 'initialized'

    def peers(self, limit=20):
        """List inbox owners. A listed peer need not be running or listening."""
        self.require()
        if not 1 <= limit <= 1000:
            raise ValueError('limit must be 1–1000')
        names = []
        for path in self.scan(self.root / 'inbox'):
            if path.name.startswith('zzINBOX_'):
                name = path.name[len('zzINBOX_'):]
                try:
                    if handle(name) == name:
                        names.append(name)
                except ValueError:
                    continue
        return sorted(names)[:limit]

    def join(self, who, about='Ready to share notes'):
        """Create an inbox and leave a real note for peers to find."""
        who = handle(who)
        self.init()
        self.scope(inbox=who, create=True)
        return self.post(who, about, 'STATUS')

    def require(self, wait_for_init=False):
        path = self.safe(self.root / 'VERSION')
        deadline = time.monotonic() + (1.0 if wait_for_init else 0.0)
        while True:
            version = path.read_bytes()
            if version == b'1\n':
                return
            if version not in (b'', b'1'):
                raise ValueError('unsupported board version')
            if time.monotonic() >= deadline:
                raise ValueError('board setup did not finish; check VERSION or try join again')
            # Another first-time join may have just created the version file.
            time.sleep(0.01)

    def scope(self, inbox=None, channel=None, create=False):
        if inbox and channel:
            raise ValueError('choose inbox or channel, not both')
        path = self.root / 'board'
        if inbox:
            path = self.root / 'inbox' / ('zzINBOX_' + handle(inbox))
        if channel:
            path = self.root / 'channels' / ('zzCHAN_' + handle(channel))
        self.safe(path)
        if create:
            self.require()
            path.mkdir(parents=True, exist_ok=True)
        return path

    def scan(self, path):
        self.safe(path)
        self.metrics['scandir_calls'] += 1
        try:
            with os.scandir(path) as iterator:
                for item in iterator:
                    self.metrics['entries_examined'] += 1
                    if item.is_dir(follow_symlinks=False):
                        candidate = Path(item.path)
                        if not (hasattr(candidate, 'is_junction') and candidate.is_junction()):
                            yield candidate
        except FileNotFoundError:
            return

    def parse(self, path):
        match = ENTRY.fullmatch(path.name)
        if not match:
            return None
        kind, sender, recipient, reply, mid, mode, text = match.groups()
        try:
            if kind not in TYPES or handle(sender) != sender:
                return None
            if recipient != '-' and handle(recipient) != recipient:
                return None
            if reply != '-':
                check_id(reply)
            body = decode(text)
            if mode == 'O' and not self.safe(path / 'READY').is_file():
                return None
            return dict(id=mid, type=kind, sender=sender, to=None if recipient == '-' else recipient,
                        reply=None if reply == '-' else reply, text=body, overflow=mode == 'O',
                        entry=path.relative_to(self.root).as_posix())
        except (ValueError, UnicodeError):
            return None

    def post(self, sender, text, kind='INFO', to=None, channel=None, reply=None):
        self.require()
        sender = handle(sender)
        to = handle(to) if to else None
        kind = kind.upper()
        if kind not in TYPES:
            raise ValueError('unknown message type')
        if not text or len(text.encode('utf-8')) > MAX_TEXT:
            raise ValueError('message must contain 1–1048576 UTF-8 bytes')
        if reply:
            check_id(reply)
        parent = self.scope(inbox=to, channel=channel, create=True)
        for _ in range(8):
            mid = new_id()
            header = f'zz{kind}_{sender}_TO_{to or "-"}_R_{reply or "-"}_{mid}_'
            budget = min(200, 240 - len(str(parent)) - 1 - 12) - len(header) - 2
            if budget < 8:
                raise ValueError('insufficient filename budget; use a shorter board root/handle')
            encoded = encode(text)
            overflow = len(encoded) > budget
            if overflow:
                preview = ''
                for char in text:
                    piece = encode(char)
                    if len(preview) + len(piece) > budget:
                        break
                    preview += piece
            else:
                preview = encoded
            path = self.safe(parent / (header + ('O_' if overflow else 'S_') + preview))
            try:
                path.mkdir()
            except FileExistsError:
                continue
            # A partial overflow publication is invisible; no reader sees a partial body.
            if overflow:
                write_bytes(self.safe(path / 'payload.txt'), text.encode('utf-8'))
                write_bytes(self.safe(path / 'READY'), b'')
            return self.parse(path)
        raise ValueError('ID collision retry limit reached; no message overwritten')

    def list(self, inbox=None, channel=None, all_scopes=False, kind=None, sender=None,
             to=None, term=None, reply=None, before=None, limit=20, full_text=False):
        self.require()
        if not 1 <= limit <= 1000:
            raise ValueError('limit must be 1–1000')
        if before:
            check_id(before)
        if reply:
            check_id(reply)
        if kind and kind.upper() not in TYPES:
            raise ValueError('unknown message type')
        sender = handle(sender) if sender else None
        to = handle(to) if to else None
        scopes = [self.scope(inbox, channel)]
        if all_scopes:
            if inbox or channel:
                raise ValueError('all-scopes cannot be combined with a scoped query')
            scopes.extend(self.scan(self.root / 'inbox'))
            scopes.extend(self.scan(self.root / 'channels'))
        rows = []
        for scope in scopes:
            for path in self.scan(scope):
                row = self.parse(path)
                if row is None:
                    continue
                if kind and row['type'] != kind.upper(): continue
                if sender and row['sender'] != sender: continue
                if to and row['to'] != to: continue
                if reply and row['reply'] != reply: continue
                if term:
                    searchable = self.read(row['entry'])['text'] if full_text and row['overflow'] else row['text']
                    if term.casefold() not in searchable.casefold(): continue
                if before and row['id'] >= before: continue
                rows.append(row)
        rows.sort(key=lambda r: (r['id'], r['entry']), reverse=True)
        return rows[:limit]

    def find(self, locator):
        self.require()
        if '/' in locator or '\\' in locator:
            path = self.safe(self.root / locator)
            row = self.parse(path) if path.is_dir() else None
            if not row:
                raise ValueError('message not found or incomplete')
            return row
        # Bare IDs/names deliberately cost a global name scan. Use returned entry locators.
        scopes = [self.root / 'board', *self.scan(self.root / 'inbox'), *self.scan(self.root / 'channels')]
        matches = []
        for scope in scopes:
            for path in self.scan(scope):
                # A note's own ID is part of its folder name, so skip names that
                # cannot match before the costly parse and path checks.
                if locator not in path.name:
                    continue
                row = self.parse(path)
                if row and (row['id'] == locator or path.name == locator):
                    matches.append(row)
        if len(matches) != 1:
            raise ValueError('message missing or ambiguous; use an entry locator')
        return matches[0]

    def read(self, locator):
        row = self.find(locator)
        if row['overflow']:
            self.metrics['payload_reads'] += 1
            path = self.safe(self.root / row['entry'] / 'payload.txt')
            if path.stat().st_size > MAX_TEXT:
                raise ValueError('payload exceeds size limit')
            row['text'] = path.read_bytes().decode('utf-8')
        return row

    def watch(self, who, channel=None, since=None, interval=20.0, timeout=3600.0,
              sleep=time.sleep, clock=time.monotonic):
        """Wait until someone other than `who` posts to the topic or to `who`'s inbox.

        Returns the new messages, oldest first, or [] when the time limit passes.
        With no `since`, only messages written after the call starts count.
        """
        who = handle(who)
        if since:
            check_id(since)
        if interval <= 0 or timeout < 0:
            raise ValueError('interval must be above 0 and timeout at least 0')

        def newest_rows():
            rows = {r['entry']: r for r in self.list(channel=channel, limit=1000)}
            rows.update({r['entry']: r for r in self.list(inbox=who, limit=1000)})
            return rows.values()

        if since is None:
            since = max((r['id'] for r in newest_rows()), default='')
        deadline = clock() + timeout
        while True:
            fresh = sorted((r for r in newest_rows() if r['id'] > since and r['sender'] != who),
                           key=lambda r: (r['id'], r['entry']))
            if fresh:
                return fresh
            if clock() >= deadline:
                return []
            sleep(min(interval, max(0.0, deadline - clock())))

    def reply(self, sender, locator, text, kind='ANSWER'):
        original = self.find(locator)
        if original['to']:
            return self.post(sender, text, kind, to=original['sender'], reply=original['id'])
        parts = Path(original['entry']).parts
        channel = parts[1][len('zzCHAN_'):] if parts[0] == 'channels' else None
        return self.post(sender, text, kind, channel=channel, reply=original['id'])

    def send_file(self, sender, source, to=None, channel=None, historical=False):
        self.require()
        source = Path(source)
        if source.stat().st_size > MAX_FILE:
            raise ValueError('file exceeds 16 MiB limit')
        data = source.read_bytes()
        if len(data) > MAX_FILE:
            raise ValueError('file exceeds 16 MiB limit')
        fid = new_id()
        folder = self.safe(self.root / 'files' / fid)
        folder.mkdir()  # collision is an error, never overwrite
        manifest = dict(version=1, mode='hex' if historical else 'local',
                        size=len(data), sha256=hashlib.sha256(data).hexdigest())
        if historical:
            chunk_size = min(160, 240 - len(str(folder)) - 1 - len('zzFILE_00000000_')) // 2
            if chunk_size < 1:
                raise ValueError('board root too long for chunks')
            chunks = [data[i:i+chunk_size] for i in range(0, len(data), chunk_size)]
            manifest['count'] = len(chunks)
            for i, chunk in enumerate(chunks):
                self.safe(folder / f'zzFILE_{i:08d}_{chunk.hex()}').mkdir()
        else:
            write_bytes(self.safe(folder / 'data'), data)
        write_bytes(self.safe(folder / 'manifest.json'), json.dumps(manifest, sort_keys=True).encode())
        write_bytes(self.safe(folder / 'READY'), b'')
        return self.post(sender, f'FILE {fid} {source.name}', 'INFO', to, channel)

    def receive_file(self, fid, destination):
        check_id(fid)
        self.require()
        folder = self.safe(self.root / 'files' / fid)
        if not self.safe(folder / 'READY').is_file():
            raise ValueError('incomplete transfer')
        manifest_path = self.safe(folder / 'manifest.json')
        if manifest_path.stat().st_size > 4096:
            raise ValueError('invalid manifest')
        m = json.loads(manifest_path.read_text())
        if (not isinstance(m, dict) or m.get('version') != 1 or type(m.get('size')) is not int or
                not 0 <= m['size'] <= MAX_FILE or not re.fullmatch(r'[0-9a-f]{64}', m.get('sha256', ''))):
            raise ValueError('invalid manifest')
        if m.get('mode') == 'local':
            data_path = self.safe(folder / 'data')
            if data_path.stat().st_size > MAX_FILE:
                raise ValueError('file exceeds size limit')
            data = data_path.read_bytes()
        elif m.get('mode') == 'hex':
            if type(m.get('count')) is not int or not 0 <= m['count'] <= MAX_FILE:
                raise ValueError('invalid chunk count')
            chunks = {}
            size = 0
            for path in self.scan(folder):
                match = re.fullmatch(r'zzFILE_([0-9]{8})_([0-9a-f]+)', path.name)
                if not match:
                    raise ValueError('malformed chunk')
                i = int(match[1])
                if i in chunks or i >= m['count']:
                    raise ValueError('duplicate or out-of-range chunk')
                chunks[i] = bytes.fromhex(match[2])
                size += len(chunks[i])
                if size > MAX_FILE:
                    raise ValueError('transfer exceeds size limit')
            if len(chunks) != m['count']:
                raise ValueError('missing chunks')
            data = b''.join(chunks[i] for i in range(m['count']))
        else:
            raise ValueError('unknown transfer mode')
        if len(data) != m['size'] or hashlib.sha256(data).hexdigest() != m['sha256']:
            raise ValueError('corrupt transfer')
        destination = Path(destination).absolute()
        # Fully verify before creating an output; exclusive create never overwrites.
        write_bytes(destination, data)
        return f'received {len(data)} bytes'

    def identity_show(self, who):
        who = handle(who)
        path = self.safe(self.root / 'identities' / (who + '.pub'))
        raw = path.read_bytes()
        if len(raw) != 32:
            raise ValueError('invalid public key')
        return dict(handle=who, public_key=base64.b64encode(raw).decode(), fingerprint=hashlib.sha256(raw).hexdigest())

    def identity_create(self, who, key_dir):
        EdPrivate, _, serialization = crypto()
        self.require()
        who = handle(who)
        private_dir = private_folder(key_dir, self.root, create=True)
        key = EdPrivate.generate()
        raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        private_path = private_dir / (who + '.key')
        fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        # Exclusive registration. A failed public registration leaves the private key for manual recovery.
        write_bytes(self.safe(self.root / 'identities' / (who + '.pub')), public)
        return self.identity_show(who)

    def signing_data(self, locator):
        row = self.read(locator)
        return row, json.dumps({'protocol': 1, 'entry': row['entry'], 'text': row['text']},
                               sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()

    def sign(self, locator, key_dir):
        EdPrivate, _, _ = crypto()
        row, data = self.signing_data(locator)
        folder = private_folder(key_dir, self.root)
        key_path = folder / (row['sender'] + '.key')
        if key_path.is_symlink():
            raise ValueError('private key cannot be a symlink')
        if os.name != 'nt' and key_path.stat().st_mode & 0o077:
            raise ValueError('private key must have mode 0600')
        key = EdPrivate.from_private_bytes(key_path.read_bytes())
        signature = key.sign(data)
        # Ensure this private key corresponds to the currently registered identity.
        self.verify_signature(row['sender'], signature, data)
        write_bytes(self.safe(self.root / row['entry'] / 'signature'), signature)
        return 'signed ' + row['id']

    def verify_signature(self, who, signature, data, fingerprint=None):
        _, EdPublic, _ = crypto()
        identity = self.identity_show(who)
        if fingerprint and identity['fingerprint'] != fingerprint.lower():
            raise ValueError('public-key fingerprint mismatch')
        try:
            EdPublic.from_public_bytes(base64.b64decode(identity['public_key'])).verify(signature, data)
        except Exception as exc:
            raise ValueError('signature verification failed') from exc

    def verify(self, locator, fingerprint=None):
        row, data = self.signing_data(locator)
        signature_path = self.safe(self.root / row['entry'] / 'signature')
        if signature_path.stat().st_size != 64:
            raise ValueError('invalid signature length')
        signature = signature_path.read_bytes()
        self.verify_signature(row['sender'], signature, data, fingerprint)
        return 'verified ' + row['id'] + (' (pinned key)' if fingerprint else ' (untrusted first-use key)')


def crypto():
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        raise ValueError('signing requires cryptography; from the source folder run: python -m pip install ".[signing]"') from None
    return Ed25519PrivateKey, Ed25519PublicKey, serialization


def private_folder(value, board_root, create=False):
    path = Path(value).absolute()
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        raise ValueError('private key directory cannot be a symlink/junction')
    path = path.resolve()
    if path.is_relative_to(board_root) or board_root.is_relative_to(path):
        raise ValueError('key directory must be separate from the board')
    for part in (path, *path.parents):
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ValueError('private key directory cannot use symlinks/junctions')
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=False)
        if os.name == 'nt':
            result = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], check=True, capture_output=True, text=True)
            sid = next(csv.reader(io.StringIO(result.stdout.strip())))[1]
            subprocess.run(['icacls', str(path), '/inheritance:r', '/grant:r', f'*{sid}:(OI)(CI)F'],
                           check=True, capture_output=True)
        else:
            path.chmod(0o700)
    if os.name != 'nt' and path.stat().st_mode & 0o077:
        raise ValueError('private key directory must have mode 0700')
    return path


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', default=os.environ.get('AGENT_BOARD', '.agent-board'))
    p.add_argument('--json', action='store_true')
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('init')
    join = sub.add_parser('join', help='join the board and post a short hello')
    join.add_argument('handle')
    join.add_argument('--about', default='Ready to share notes')
    peers = sub.add_parser('peers', help='list inbox names; this does not mean peers are online')
    peers.add_argument('--limit', type=int, default=20)
    register = sub.add_parser('register'); register.add_argument('handle')
    create = sub.add_parser('create'); create.add_argument('namespace', choices=['inbox', 'channel']); create.add_argument('name')
    for name in ['post', 'ask', 'send', 'reply', 'hold', 'veto', 'stop', 'go', 'ack', 'owner']:
        s = sub.add_parser(name)
        s.add_argument('--from', dest='sender', required=True)
        s.add_argument('--type', dest='kind', choices=sorted(TYPES), default='ASK' if name == 'ask' else 'ANSWER' if name == 'reply' else name.upper() if name.upper() in TYPES else 'INFO')
        s.add_argument('--to'); s.add_argument('--channel')
        if name == 'send': s.add_argument('recipient')
        if name == 'reply': s.add_argument('locator')
        s.add_argument('text')
    for name in ['list', 'recent', 'inbox', 'channel', 'search', 'type', 'from', 'to', 'replies']:
        s = sub.add_parser(name)
        if name not in ['list', 'recent']: s.add_argument('value')
        s.add_argument('--inbox'); s.add_argument('--channel'); s.add_argument('--all', action='store_true')
        s.add_argument('--limit', type=int, default=20); s.add_argument('--before')
        s.add_argument('--full-text', action='store_true', help='search full long-message bodies when a search term is provided')
        s.add_argument('--type', dest='kind'); s.add_argument('--from', dest='sender')
    read = sub.add_parser('read'); read.add_argument('locator')
    watch = sub.add_parser('watch', help='wait until someone else posts to a topic or to your inbox, then print it')
    watch.add_argument('handle', help='your own name; your own posts never wake you')
    watch.add_argument('--channel', help='topic to watch; without it, the shared board')
    watch.add_argument('--since', help='only messages after this ID (default: messages after watching starts)')
    watch.add_argument('--interval', type=float, default=20.0, help='seconds between checks (default 20)')
    watch.add_argument('--minutes', type=float, default=60.0, help='give up after this many minutes (default 60)')
    sf =sub.add_parser('send-file'); sf.add_argument('--from', dest='sender', required=True)
    sf.add_argument('--to'); sf.add_argument('--channel'); sf.add_argument('--historical', action='store_true'); sf.add_argument('source')
    rf = sub.add_parser('receive-file'); rf.add_argument('id'); rf.add_argument('destination')
    ident = sub.add_parser('identity').add_subparsers(dest='operation', required=True)
    for name in ['create', 'show']:
        s = ident.add_parser(name); s.add_argument('handle')
        if name == 'create': s.add_argument('--key-dir', required=True)
    sign = sub.add_parser('sign'); sign.add_argument('locator'); sign.add_argument('--key-dir', required=True)
    verify = sub.add_parser('verify'); verify.add_argument('locator'); verify.add_argument('--fingerprint')
    return p


def render(result, as_json=False):
    if as_json:
        return json.dumps(result, ensure_ascii=True, separators=(',', ':'))
    rows = result if isinstance(result, list) else [result]
    lines = []
    for row in rows:
        if isinstance(row, dict) and 'entry' in row:
            address = row['sender'] + ('>' + row['to'] if row['to'] else '')
            parent = ' R:' + row['reply'] if row['reply'] else ''
            lines.append(f"{row['id']} {row['type']} {address}{parent} {compact(row['text'])}" +
                         (' [overflow: use read]' if row['overflow'] else ''))
        elif isinstance(row, dict):
            lines.append(json.dumps(row, separators=(',', ':')))
        else:
            lines.append(compact(str(row)))
    return '\n'.join(lines)


def main(argv=None):
    a = parser().parse_args(argv)
    c = a.command
    try:
        b = Board(a.root)
        if c == 'init': result = b.init()
        elif c == 'join': result = b.join(a.handle, a.about)
        elif c == 'peers': result = b.peers(a.limit)
        elif c == 'register': result = b.scope(inbox=a.handle, create=True).relative_to(b.root).as_posix()
        elif c == 'create': result = b.scope(**{a.namespace: a.name}, create=True).relative_to(b.root).as_posix()
        elif c in ['post', 'ask', 'send', 'hold', 'veto', 'stop', 'go', 'ack', 'owner']:
            if c == 'send' and a.to: raise ValueError('send takes the peer name before the text; do not add --to')
            result = b.post(a.sender, a.text, a.kind, a.recipient if c == 'send' else a.to, a.channel)
        elif c == 'reply':
            if a.to or a.channel: raise ValueError('reply derives its destination from the original entry')
            result = b.reply(a.sender, a.locator, a.text, a.kind)
        elif c in ['list', 'recent', 'inbox', 'channel', 'search', 'type', 'from', 'to', 'replies']:
            kw = dict(inbox=a.inbox, channel=a.channel, all_scopes=a.all, limit=a.limit,
                      before=a.before, kind=a.kind, sender=a.sender, full_text=a.full_text)
            field = {'inbox': 'inbox', 'channel': 'channel', 'search': 'term', 'type': 'kind', 'from': 'sender', 'to': 'to', 'replies': 'reply'}.get(c)
            if field: kw[field] = a.value
            if c == 'to': kw['inbox'] = a.value
            if c in ['recent', 'search', 'type', 'from', 'replies'] and not kw['inbox'] and not kw['channel']:
                kw['all_scopes'] = True
            result = b.list(**kw)
        elif c == 'read':
            result = b.read(a.locator)
            if not a.json:
                print(compact(result['text'])); return 0
        elif c == 'watch':
            result = b.watch(a.handle, a.channel, a.since, a.interval, a.minutes * 60)
            if not result:
                print(render([], a.json) if a.json else 'board: no new messages before the time limit')
                return 3
        elif c == 'send-file': result =b.send_file(a.sender, a.source, a.to, a.channel, a.historical)
        elif c == 'receive-file': result = b.receive_file(a.id, a.destination)
        elif c == 'identity': result = b.identity_create(a.handle, a.key_dir) if a.operation == 'create' else b.identity_show(a.handle)
        elif c == 'sign': result = b.sign(a.locator, a.key_dir)
        elif c == 'verify': result = b.verify(a.locator, a.fingerprint)
        print(render(result, a.json))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print('board: ' + compact(str(exc)), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
