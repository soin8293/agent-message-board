"""Real installed SDKs over local mock HTTP transports; no live provider requests."""
import json
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from scripts.discussion import Discussion
from scripts.discussion_providers import Completion, api_step, complete, parse_completion, preflight

try:
    import httpx2
    from openai import OpenAI
    from anthropic import Anthropic
    from google import genai
    from google.genai import types
    SDKS = True
except ImportError:
    SDKS = False

PAYLOAD = {'answer': 'A', 'rationale': 'source supports A', 'evidence': ['fixture: A'], 'uncertainties': []}


@unittest.skipUnless(SDKS, 'optional provider SDKs are not installed')
class ProviderWireTests(unittest.TestCase):
    def test_owned_sdk_clients_disable_retries(self):
        import openai
        import anthropic
        for provider, module, attribute, variable in (
                ('openai', openai, 'OpenAI', 'OPENAI_API_KEY'),
                ('anthropic', anthropic, 'Anthropic', 'ANTHROPIC_API_KEY'),
                ('gemini', genai, 'Client', 'GEMINI_API_KEY')):
            with self.subTest(provider=provider):
                requests = []
                def handler(request):
                    requests.append(request)
                    return httpx2.Response(503, json={'error': {'code': 503, 'status': 'UNAVAILABLE', 'message': 'offline fixture'}})
                transport = httpx2.Client(transport=httpx2.MockTransport(handler))
                original = getattr(module, attribute)
                def constructor(**kwargs):
                    if provider == 'gemini':
                        options = kwargs['http_options']
                        self.assertEqual(options.retry_options.attempts, 1)
                        self.assertEqual(options.timeout, 7000)
                        kwargs['http_options'] = options.model_copy(update={'httpx_client': transport})
                    else:
                        self.assertEqual(kwargs['max_retries'], 0)
                        self.assertEqual(kwargs['timeout'], 7)
                        kwargs['http_client'] = transport
                    return original(**kwargs)
                try:
                    with patch.dict(os.environ, {variable: 'offline-placeholder'}), patch.object(module, attribute, side_effect=constructor):
                        with self.assertRaises(Exception) as raised:
                            complete(provider, 'chosen', 'offline fixture', 80, timeout=7)
                    self.assertIn('503', str(raised.exception))
                    self.assertEqual(len(requests), 1)
                finally:
                    transport.close()

    def test_cleanup_error_does_not_discard_completion(self):
        client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(
            output_text=json.dumps(PAYLOAD), usage={}, status='completed')))
        def close(): raise OSError('injected transport cleanup failure')
        client.close = close
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'offline-placeholder'}), patch('openai.OpenAI', return_value=client):
            result = complete('openai', 'chosen', 'offline fixture', 80)
        self.assertEqual(parse_completion(result, 'proposal'), PAYLOAD)

    def test_openai_responses_request_and_usage(self):
        requests = []
        def handler(request):
            requests.append(json.loads(request.content))
            self.assertEqual(request.url.path, '/v1/responses')
            return httpx2.Response(200, json={'id': 'resp_fixture', 'object': 'response', 'created_at': 0,
                'status': 'completed', 'model': 'chosen-model', 'output': [{'type': 'message', 'id': 'm1',
                'status': 'completed', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': json.dumps(PAYLOAD), 'annotations': []}]}],
                'usage': {'input_tokens': 20, 'output_tokens': 30, 'total_tokens': 50}})
        with OpenAI(api_key='test-placeholder', http_client=httpx2.Client(transport=httpx2.MockTransport(handler)), max_retries=0) as client:
            result = complete('openai', 'chosen-model', 'prompt', 80, client=client)
        self.assertEqual(parse_completion(result, 'proposal'), PAYLOAD)
        self.assertEqual(result.usage['input_tokens'], 20)
        self.assertFalse(requests[0]['store'])
        self.assertEqual(requests[0]['max_output_tokens'], 80)
        self.assertEqual(requests[0]['model'], 'chosen-model')

    def test_anthropic_messages_request_and_usage(self):
        requests = []
        def handler(request):
            requests.append(json.loads(request.content))
            self.assertEqual(request.url.path, '/v1/messages')
            return httpx2.Response(200, json={'id': 'msg_fixture', 'type': 'message', 'role': 'assistant',
                'model': 'chosen-model', 'content': [{'type': 'text', 'text': json.dumps(PAYLOAD)}],
                'stop_reason': 'end_turn', 'stop_sequence': None, 'usage': {'input_tokens': 21, 'output_tokens': 31}})
        with Anthropic(api_key='test-placeholder', http_client=httpx2.Client(transport=httpx2.MockTransport(handler)), max_retries=0) as client:
            result = complete('anthropic', 'chosen-model', 'prompt', 81, client=client)
        self.assertEqual(parse_completion(result, 'proposal'), PAYLOAD)
        self.assertEqual(result.usage['output_tokens'], 31)
        self.assertEqual(requests[0]['max_tokens'], 81)

    def test_gemini_current_sdk_and_usage(self):
        requests = []
        def handler(request):
            requests.append(json.loads(request.content))
            self.assertIn('chosen-model:generateContent', request.url.path)
            return httpx2.Response(200, json={'candidates': [{'content': {'parts': [{'text': json.dumps(PAYLOAD)}], 'role': 'model'}, 'finishReason': 'STOP'}],
                'usageMetadata': {'promptTokenCount': 22, 'candidatesTokenCount': 32, 'totalTokenCount': 54}})
        client = genai.Client(api_key='test-placeholder', http_options=types.HttpOptions(
            httpx_client=httpx2.Client(transport=httpx2.MockTransport(handler)), retry_options=types.HttpRetryOptions(attempts=1)))
        try:
            result = complete('gemini', 'chosen-model', 'prompt', 82, client=client)
        finally:
            client.close()
        self.assertEqual(parse_completion(result, 'proposal'), PAYLOAD)
        self.assertEqual(result.usage['prompt_token_count'], 22)
        self.assertEqual(requests[0]['generationConfig']['maxOutputTokens'], 82)


class ProviderStateTests(unittest.TestCase):
    def setUp(self):
        setup = patch('scripts.discussion_providers.preflight')
        setup.start(); self.addCleanup(setup.stop)
        self.temp = tempfile.TemporaryDirectory(prefix='ad-api-'); self.addCleanup(self.temp.cleanup)
        self.d = Discussion(Path(self.temp.name) / 'b', create=True)
        self.d.start('TEST', 'A question', ['A', 'B'])

    def test_replay_does_not_call_again(self):
        result = Completion(json.dumps(PAYLOAD), 'openai', 'chosen', {'input_tokens': 10}, .1, 'completed')
        with patch('scripts.discussion_providers.complete', return_value=result) as call:
            first = api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
            second = api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
        self.assertEqual(first['record']['id'], second['record']['id'])
        self.assertEqual(call.call_count, 1)
        self.assertIsNone(second['cost'])

    def test_failed_call_is_not_retried_or_logged_with_secret_text(self):
        with patch('scripts.discussion_providers.complete', side_effect=RuntimeError('private prompt text')) as call:
            with self.assertRaisesRegex(ValueError, 'RuntimeError'): api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
            with self.assertRaisesRegex(ValueError, 'pending or failed'): api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
        self.assertEqual(call.call_count, 1)
        with self.d.connect() as db:
            self.assertNotIn('private prompt', db.execute('SELECT result FROM api_calls').fetchone()[0])

    def test_incomplete_or_invalid_output_never_submits(self):
        result = Completion(json.dumps(PAYLOAD), 'openai', 'chosen', {}, .1, 'incomplete')
        with patch('scripts.discussion_providers.complete', return_value=result) as call:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, 'incomplete'):
                    api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
        self.assertEqual(call.call_count, 1)
        self.assertEqual(self.d.status('TEST')['counts']['proposal'], 0)

    def test_invalid_phase_fails_before_network(self):
        with patch('scripts.discussion_providers.complete') as call:
            with self.assertRaisesRegex(ValueError, 'phase'):
                api_step(self.d, 'TEST', 'A', 'review', 'key', 'openai', 'chosen', target=1)
            call.assert_not_called()

    def test_saved_or_reserved_key_fails_before_network(self):
        self.d.submit('TEST', 'A', 'proposal', PAYLOAD, 'native-key')
        with patch('scripts.discussion_providers.complete') as call:
            for key in ('native-key', 'system:phase:proposal'):
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'request key'):
                    api_step(self.d, 'TEST', 'B', 'proposal', key, 'openai', 'chosen')
            call.assert_not_called()

    def test_malformed_fence_has_actionable_error(self):
        result = Completion('```json```', 'openai', 'chosen', {}, .1, 'completed')
        with self.assertRaisesRegex(ValueError, 'malformed'):
            parse_completion(result, 'proposal')

    def test_native_cannot_take_pending_api_key(self):
        def response(*args):
            with self.assertRaisesRegex(ValueError, 'reserved for an API'):
                self.d.submit('TEST', 'B', 'proposal', PAYLOAD, 'api-key')
            return Completion(json.dumps(PAYLOAD), 'openai', 'chosen', {}, .1, 'completed')
        with patch('scripts.discussion_providers.complete', side_effect=response) as call:
            result = api_step(self.d, 'TEST', 'A', 'proposal', 'api-key', 'openai', 'chosen')
        self.assertEqual(result['record']['author'], 'A')
        self.assertEqual(call.call_count, 1)

    def test_preflight_errors_leave_no_attempt(self):
        cases = [{'provider': 'unknown', 'model': 'chosen'}, {'provider': 'openai', 'model': ''},
                 {'provider': 'openai', 'model': 'chosen', 'max_output_tokens': 0},
                 {'provider': 'openai', 'model': 'chosen', 'timeout': 0},
                 {'provider': 'openai', 'model': 'chosen'}]
        with patch('scripts.discussion_providers.preflight', wraps=preflight), patch.dict(os.environ, {}, clear=True), patch('scripts.discussion_providers.complete') as call:
            for options in cases:
                with self.subTest(options=options), self.assertRaises(ValueError):
                    api_step(self.d, 'TEST', 'A', 'proposal', 'reusable-key', **options)
            call.assert_not_called()
        with self.d.connect(write=False) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM api_calls').fetchone()[0], 0)

    def test_successful_response_save_failure_stays_pending_without_rebill(self):
        real_connect = self.d.connect
        class Connection:
            def __init__(self, db): self.db = db
            def execute(self, sql, *args):
                if "SET status='received'" in sql:
                    raise sqlite3.OperationalError('injected local storage failure')
                return self.db.execute(sql, *args)
        @contextmanager
        def failing_connect(*args, **kwargs):
            with real_connect(*args, **kwargs) as db:
                yield Connection(db)
        response = Completion(json.dumps(PAYLOAD), 'openai', 'chosen', {}, .1, 'completed')
        with patch('scripts.discussion_providers.complete', return_value=response) as call:
            with patch.object(self.d, 'connect', side_effect=failing_connect):
                with self.assertRaisesRegex(ValueError, 'provider returned; local result save failed'):
                    api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
            with self.assertRaisesRegex(ValueError, 'pending or failed'):
                api_step(self.d, 'TEST', 'A', 'proposal', 'key', 'openai', 'chosen')
        self.assertEqual(call.call_count, 1)
        with self.d.connect(write=False) as db:
            row = db.execute('SELECT status,result FROM api_calls').fetchone()
        self.assertEqual(tuple(row), ('pending', None))


if __name__ == '__main__': unittest.main()
