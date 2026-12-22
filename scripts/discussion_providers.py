"""Optional official-SDK adapters. Native host discussions do not import these SDKs."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sqlite3
import time

try:
    from .discussion import Discussion, SCHEMAS, canonical, validate
except ImportError:
    from discussion import Discussion, SCHEMAS, canonical, validate

PROVIDERS = {'openai': ('openai', 'OPENAI_API_KEY'),
             'anthropic': ('anthropic', 'ANTHROPIC_API_KEY'),
             'gemini': ('google-genai', 'GEMINI_API_KEY')}


@dataclass
class Completion:
    text: str
    provider: str
    model: str
    usage: dict
    seconds: float
    status: str


def dump(value):
    if value is None:
        return {}
    return value.model_dump(exclude_none=True, mode='json') if hasattr(value, 'model_dump') else dict(value)


def doctor():
    result = {'native': {'ready': True, 'required_dependencies': []}, 'providers': {}}
    for name, (package, variable) in PROVIDERS.items():
        try:
            version = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            version = None
        result['providers'][name] = {'sdk': package, 'version': version, 'key_env': variable,
                                    'key_present': bool(os.environ.get(variable)), 'live_verified': False}
    return result


def preflight(provider, model, max_output_tokens=1200, timeout=45, client=None):
    """Reject locally knowable setup errors before reserving a request key."""
    if not isinstance(provider, str) or provider not in PROVIDERS or not isinstance(model, str) or not model.strip():
        raise ValueError('select an explicit provider and model')
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 16000 or type(timeout) not in (int, float) or not 1 <= timeout <= 120:
        raise ValueError('output limit must be 1-16000; timeout 1-120 seconds')
    if client is None:
        package, variable = PROVIDERS[provider]
        if not os.environ.get(variable):
            raise ValueError(f'{variable} is not configured; use native host agents or configure it locally')
        try:
            importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            raise ValueError(f'{package} SDK is not installed; install the optional provider dependencies') from None


def complete(provider, model, prompt, max_output_tokens=1200, timeout=45, client=None):
    """No automatic retry or provider/model substitution; usage is native, not priced."""
    preflight(provider, model, max_output_tokens, timeout, client)
    if len(prompt) > 120000:
        raise ValueError('prompt exceeds 120000 characters; narrow the discussion')
    owned = client is None
    start = time.monotonic()
    try:
        if provider == 'openai':
            if owned:
                from openai import OpenAI
                client = OpenAI(api_key=os.environ['OPENAI_API_KEY'], max_retries=0, timeout=timeout)
            response = client.responses.create(model=model, input=prompt, max_output_tokens=max_output_tokens, store=False)
            text, usage, status = response.output_text, dump(response.usage), response.status
        elif provider == 'anthropic':
            if owned:
                from anthropic import Anthropic
                client = Anthropic(api_key=os.environ['ANTHROPIC_API_KEY'], max_retries=0, timeout=timeout)
            response = client.messages.create(model=model, max_tokens=max_output_tokens,
                                              messages=[{'role': 'user', 'content': prompt}])
            text = '\n'.join(block.text for block in response.content if block.type == 'text')
            usage, status = dump(response.usage), response.stop_reason
        else:
            from google.genai import types
            if owned:
                from google import genai
                client = genai.Client(api_key=os.environ['GEMINI_API_KEY'], http_options=types.HttpOptions(
                    timeout=int(timeout * 1000), retry_options=types.HttpRetryOptions(attempts=1)))
            response = client.models.generate_content(model=model, contents=prompt,
                config=types.GenerateContentConfig(max_output_tokens=max_output_tokens, response_mime_type='application/json',
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
            text, usage = response.text or '', dump(response.usage_metadata)
            reason = response.candidates[0].finish_reason if response.candidates else None
            status = getattr(reason, 'value', reason) or 'blocked'
        return Completion(text or '', provider, model, usage, time.monotonic() - start, str(status))
    finally:
        if owned and client is not None:
            try:
                client.close()
            except Exception:
                # Transport cleanup must not discard a returned completion or mask a call error.
                pass


def parse_completion(result, kind):
    if result.status not in {'completed', 'end_turn', 'STOP'}:
        raise ValueError('provider response incomplete or blocked: ' + result.status)
    text = result.text.strip()
    if text.startswith('```') and text.endswith('```'):
        if '\n' not in text:
            raise ValueError('malformed fenced JSON response')
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    payload = json.loads(text)
    validate(kind, payload)
    return payload


def api_step(d, sid, agent, kind, key, provider, model, target=None, max_output_tokens=1200, timeout=45, client=None):
    """Reserve the attempt before sending. Unknown/failed attempts are never silently billed twice."""
    try:
        from .board import handle
    except ImportError:
        from board import handle
    sid, agent = handle(sid), handle(agent)
    if not isinstance(key, str) or not 1 <= len(key) <= 128:
        raise ValueError('request key must be 1-128 characters')
    if key.startswith('system:'):
        raise ValueError('system: request keys are reserved for phase records')
    fingerprint = hashlib.sha256(canonical([agent, kind, provider, model, target, max_output_tokens]).encode()).hexdigest()
    with d.connect() as db:
        session = d.session(db, sid)
        if agent not in session['participants'] + ['HOST']:
            raise ValueError('unknown participant')
        old = db.execute('SELECT * FROM api_calls WHERE session=? AND request_key=?', (sid, key)).fetchone()
        if old:
            if old['fingerprint'] != fingerprint:
                raise ValueError('API request key used with different settings')
            if old['status'] == 'complete':
                return json.loads(old['result'])
            if old['status'] == 'received':
                saved = json.loads(old['result'])
            else:
                raise ValueError('this API attempt is pending or failed; inspect it before explicitly using a new key')
        else:
            if db.execute('SELECT 1 FROM records WHERE session=? AND request_key=?', (sid, key)).fetchone():
                raise ValueError('request key already belongs to a saved record; choose a new key before calling a provider')
            preflight(provider, model, max_output_tokens, timeout, client)
            # Eligibility, prompt snapshot and reservation share one write transaction.
            prompt = d.prompt(sid, agent, kind, target, _db=db)
            db.execute('INSERT INTO api_calls VALUES(?,?,?,?,NULL)', (sid, key, fingerprint, 'pending'))
            saved = None
    if saved is None:
        try:
            response = complete(provider, model, prompt, max_output_tokens, timeout, client)
        except Exception as exc:
            # Provider error strings can echo headers or prompt text. Store only the exception class.
            with d.connect() as db:
                db.execute("UPDATE api_calls SET status='failed',result=? WHERE session=? AND request_key=?",
                           (canonical({'error_type': type(exc).__name__}), sid, key))
            raise ValueError(f'{provider} attempt failed ({type(exc).__name__}); no automatic retry') from None
        saved = asdict(response)
        try:
            with d.connect() as db:
                db.execute("UPDATE api_calls SET status='received',result=? WHERE session=? AND request_key=?",
                           (canonical(saved), sid, key))
        except Exception as exc:
            raise ValueError(f'provider returned; local result save failed ({type(exc).__name__}); '
                             'this key will not call again. Unsaved output may be lost; inspect the pending attempt.') from None
    payload = parse_completion(Completion(**saved), kind)
    if target is not None and payload.get('target') != target:
        raise ValueError('provider returned a different target; result retained without submitting it')
    record = d.submit(sid, agent, kind, payload, key, _api_fingerprint=fingerprint)
    result = {'record': record, 'usage': saved['usage'], 'provider': provider, 'model': model,
              'seconds': saved['seconds'], 'cost': None, 'cost_note': 'No price assumed; usage includes provider-native fields.'}
    with d.connect() as db:
        db.execute("UPDATE api_calls SET status='complete',result=? WHERE session=? AND request_key=?",
                   (canonical(result), sid, key))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    calls = sub.add_parser('calls'); calls.add_argument('--root', required=True, type=Path); calls.add_argument('--session', required=True)
    step = sub.add_parser('step')
    step.add_argument('--root', required=True, type=Path); step.add_argument('--session', required=True)
    step.add_argument('--agent', required=True); step.add_argument('--kind', choices=SCHEMAS, required=True)
    step.add_argument('--request-key', required=True); step.add_argument('--target', type=int)
    step.add_argument('--provider', choices=PROVIDERS, required=True); step.add_argument('--model', required=True)
    step.add_argument('--max-output-tokens', type=int, required=True); step.add_argument('--timeout', type=float, default=45)
    a = p.parse_args(argv)
    try:
        if a.command == 'doctor': result = doctor()
        elif a.command == 'calls':
            d = Discussion(a.root)
            with d.connect(write=False) as db:
                session = d.session(db, a.session)
                result = [dict(row) for row in db.execute('SELECT request_key,status,result FROM api_calls WHERE session=? ORDER BY rowid', (session['id'],))]
                for row in result:
                    row['result'] = json.loads(row['result']) if row['result'] else None
        else: result = api_step(Discussion(a.root), a.session, a.agent, a.kind, a.request_key,
                               a.provider, a.model, a.target, a.max_output_tokens, a.timeout)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (ValueError, OSError, ImportError, sqlite3.Error) as exc:
        p.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
