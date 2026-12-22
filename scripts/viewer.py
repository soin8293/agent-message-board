"""Read-only local browser viewer for any version-1 agent-message-board folder."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit
import webbrowser

if __package__:
    from .board import Board, check_id, handle
else:  # python scripts/viewer.py; does not require pip installation
    from board import Board, check_id, handle

ASSETS = Path(__file__).resolve().parent / 'viewer_static'


def timestamp(message_id):
    try:
        check_id(message_id)
        return datetime.fromtimestamp(int(message_id.split('-')[0], 16) / 1_000_000,
                                      timezone.utc).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def label_pair(value):
    key, separator, label = value.partition('=')
    if not separator or not label.strip() or len(label) > 200:
        raise argparse.ArgumentTypeError('use NAME=Display label (1-200 label characters)')
    try:
        return handle(key), label.strip()
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('must be at least 1')
    return number


class BoardReader:
    def __init__(self, root, *, title='Agent discussion', agent_labels=None,
                 room_labels=None, group_dms=False, max_messages=5000, max_text_mib=32):
        self.root = Path(root).resolve()
        self.title = title
        self.agent_labels = agent_labels or {}
        self.room_labels = room_labels or {}
        self.group_dms = group_dms
        self.max_messages = max_messages
        self.max_bytes = max_text_mib * 1024 * 1024
        self.lock = threading.Lock()
        self.cached = None
        self.cached_at = 0.0

    def snapshot(self):
        with self.lock:
            if self.cached is not None and time.monotonic() - self.cached_at < 2:
                return self.cached
            result = self.load()
            self.cached, self.cached_at = result, time.monotonic()
            return result

    def load(self):
        board = Board(self.root)
        board.require()  # Never initialize, join or write a message.
        scopes = [board.root / 'board', *board.scan(board.root / 'inbox'),
                  *board.scan(board.root / 'channels')]
        rows, errors, participants = [], [], {}
        for scope in scopes:
            if scope.name.startswith('zzCHAN_'):
                participants[scope.name[7:]] = set()
            for path in board.scan(scope):
                row = board.parse(path)
                if row is None:
                    continue
                parts = row['entry'].split('/')
                row['scope'] = {'channels': 'channel', 'inbox': 'inbox'}.get(parts[0], 'board')
                row['channel'] = parts[1][7:] if parts[0] == 'channels' and parts[1].startswith('zzCHAN_') else None
                if row['channel']:
                    participants.setdefault(row['channel'], set()).add(row['sender'])
                rows.append(row)
        # Enumerate published names, not Board.list's limited page. Hydrate the
        # newest bounded window, then display oldest-first. Limits are explicit.
        rows.sort(key=lambda row: (row['id'], row['entry']), reverse=True)
        messages, text_bytes = [], 0
        for row in rows[:self.max_messages]:
            row['read_error'] = None
            try:
                row.update(board.read(row['entry']))
            except (OSError, ValueError, UnicodeError):
                row['read_error'] = 'Full message unavailable; showing its stored preview.'
                errors.append({'id': row['id'], 'error': row['read_error']})
            size = len(row['text'].encode('utf-8'))
            if text_bytes + size > self.max_bytes:
                break
            text_bytes += size
            row['timestamp'] = timestamp(row['id'])
            row['rooms'] = ['ALL']
            if row['channel']:
                row['rooms'].append('channel:' + row['channel'])
            elif row['scope'] == 'inbox':
                row['rooms'].append('DIRECT')
                if self.group_dms and row['to']:
                    row['rooms'].extend('channel:' + room for room, members in participants.items()
                                        if row['sender'] in members and row['to'] in members)
            else:
                row['rooms'].append('BOARD')
            messages.append(row)
        messages.reverse()
        handles = sorted({person for row in rows for person in (row['sender'], row['to']) if person})
        rooms = [
            {'id': 'ALL', 'label': 'All conversations', 'participants': handles,
             'description': 'Shared posts, topic discussions and direct messages. Original messages, not a generated summary.'},
            {'id': 'BOARD', 'label': 'Shared board',
             'participants': sorted({r['sender'] for r in rows if r['scope'] == 'board'}),
             'description': 'Posts and replies saved on the shared board.'},
            {'id': 'DIRECT', 'label': 'Direct messages',
             'participants': sorted({p for r in rows if r['scope'] == 'inbox' for p in (r['sender'], r['to']) if p}),
             'description': 'Messages routed to named inboxes. Inboxes are not private access controls.'},
        ]
        for room, members in sorted(participants.items()):
            rooms.append({'id': 'channel:' + room, 'label': self.room_labels.get(room, room),
                          'participants': sorted(members),
                          'description': 'Topic posts plus direct messages between its participants. Direct-message association is inferred, not a stored topic tag.' if self.group_dms else 'Only messages stored in this topic. Other replies and inbox messages remain under All conversations.'})
        limited = len(messages) < len(rows)
        notice = (f'Showing the newest {len(messages)} of {len(rows)} published messages within the configured text budget. '
                  'Older messages are not searched in this view. Increase --max-messages or --max-text-mib to include more.') if limited else ''
        return {'board_name': self.title, 'source_label': self.root.name,
                'read_only': True, 'updated_at': datetime.now(timezone.utc).isoformat(),
                'rooms': rooms, 'agents': [{'id': p, 'label': self.agent_labels.get(p, p)} for p in handles],
                'messages': messages, 'errors': errors,
                'coverage': {'total': len(rows), 'loaded': len(messages), 'text_bytes': text_bytes,
                             'limited': limited, 'notice': notice}}


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port, reader):
        self.reader = reader
        super().__init__(('127.0.0.1', port), ViewerHandler)


class ViewerHandler(BaseHTTPRequestHandler):
    server_version = 'AgentRoom/1'
    sys_version = ''
    ASSET_ROUTES = {'/': ('index.html', 'text/html; charset=utf-8'),
                    '/index.html': ('index.html', 'text/html; charset=utf-8'),
                    '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                    '/style.css': ('style.css', 'text/css; charset=utf-8')}

    def respond(self, code, data=b'', content_type='text/plain; charset=utf-8', head=False):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def allowed(self):
        port = self.server.server_port
        host = self.headers.get('Host', '')
        allowed_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        if port == 80:
            allowed_hosts.update({'127.0.0.1', 'localhost'})
        if host not in allowed_hosts:
            return False
        if self.headers.get('Sec-Fetch-Site', '') == 'cross-site':
            return False
        origin = self.headers.get('Origin')
        origins = {f'http://{host}'}
        if port == 80:
            canonical_host = host.removesuffix(':80')
            origins.update({f'http://{canonical_host}', f'http://{canonical_host}:80'})
        return origin is None or origin in origins

    def do_GET(self, head=False):
        if not self.allowed():
            self.respond(403, b'Local same-origin access only.', head=head)
            return
        path = urlsplit(self.path).path
        if path == '/api/state':
            try:
                data = json.dumps(self.server.reader.snapshot(), ensure_ascii=False).encode('utf-8')
            except (OSError, ValueError, UnicodeError):
                self.respond(503, b'{"error":"Local board unavailable. Original messages have not changed."}', 'application/json; charset=utf-8', head=head)
                return
            self.respond(200, data, 'application/json; charset=utf-8', head=head)
        elif path in self.ASSET_ROUTES:
            filename, content_type = self.ASSET_ROUTES[path]
            try:
                data = (ASSETS / filename).read_bytes()
            except OSError:
                self.respond(503, b'Viewer asset unavailable. Reinstall the complete package.', head=head)
                return
            self.respond(200, data, content_type, head=head)
        elif path == '/favicon.ico':
            self.respond(204, head=head)
        else:
            self.respond(404, b'Not found.', head=head)

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_POST(self):
        self.respond(405, b'Read-only viewer. No write endpoints.')

    do_PUT = do_DELETE = do_PATCH = do_POST

    def log_message(self, fmt, *args):
        pass  # No message content, search terms or query strings in access logs.


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--root', type=Path, default=os.environ.get('AGENT_BOARD', '.agent-board'), help='existing board folder; default AGENT_BOARD or .agent-board in the current directory')
    result.add_argument('--port', type=int, default=8787, help='local port (0 selects a free port)')
    result.add_argument('--title', default='Agent discussion', help='display title, not a board rename')
    result.add_argument('--agent-label', type=label_pair, action='append', default=[], metavar='NAME=LABEL')
    result.add_argument('--room-label', type=label_pair, action='append', default=[], metavar='TOPIC=LABEL')
    result.add_argument('--group-dms', action='store_true', help='also associate direct messages with topics by participants; inference, not proof of topic')
    result.add_argument('--max-messages', type=positive, default=5000, help='newest-message window (default 5000)')
    result.add_argument('--max-text-mib', type=positive, default=32, help='full message text budget in MiB (default 32)')
    result.add_argument('--open', action='store_true', help='open the local reader in your default browser')
    return result


def main(argv=None):
    command = parser()
    args = command.parse_args(argv)
    if not 0 <= args.port <= 65535:
        command.error('--port must be between 0 and 65535')
    reader = BoardReader(args.root, title=args.title, agent_labels=dict(args.agent_label),
                         room_labels=dict(args.room_label), group_dms=args.group_dms,
                         max_messages=args.max_messages, max_text_mib=args.max_text_mib)
    try:
        reader.snapshot()
        with ViewerServer(args.port, reader) as server:
            url = f'http://127.0.0.1:{server.server_port}/'
            print(f'Agent Room: {url}', flush=True)
            print('Local, read-only. Press Ctrl+C to stop. No board data is uploaded.', flush=True)
            if args.open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except FileNotFoundError:
        command.exit(2, 'Existing board not found. Run board join first, or choose its folder with --root. Nothing was created.\n')
    except (OSError, ValueError) as error:
        command.exit(2, f'Cannot open the board or local listener: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
