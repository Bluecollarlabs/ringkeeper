"""Tests for tools/analysis/ai_backend.py: provider selection and the Lemonade (OpenAI-compatible)
backend against a MOCKED local server (synthetic data only, no real model, 127.0.0.1 only).

    python3 -I -m unittest discover -s tools/analysis/tests -v
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ai_backend as AB  # noqa: E402
import ai_note as A  # noqa: E402
from test_ai_note import GOOD  # noqa: E402
from test_analysis import fake_nights  # noqa: E402


def oai(text, **kw):
    return (200, {'id': 'chatcmpl-x', 'object': 'chat.completion', 'model': 'mock-gguf',
                  'choices': [{'index': 0, 'finish_reason': 'stop',
                               'message': {'role': 'assistant', 'content': text}}],
                  'usage': {'prompt_tokens': 300, 'completion_tokens': 42, 'total_tokens': 342},
                  'timings': {'predicted_per_second': 150.04}} | kw)


class MockOAI(http.server.BaseHTTPRequestHandler):
    replies, seen = [], []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        MockOAI.seen.append((self.path, body))
        status, payload = MockOAI.replies.pop(0) if MockOAI.replies else oai(GOOD)
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class TestResolve(unittest.TestCase):
    def test_default_is_ollama(self):
        self.assertEqual(AB.resolve(env={}), ('ollama', 'http://127.0.0.1:11434', 'qwen3:4b-instruct-2507-q4_K_M'))

    def test_lemonade_defaults(self):
        p, u, m = AB.resolve(env={'RINGKEEPER_AI_PROVIDER': 'Lemonade'})
        self.assertEqual((p, u, m), ('lemonade', 'http://127.0.0.1:13305/api/v1', 'Qwen3-4B-Instruct-2507-GGUF'))

    def test_env_and_args_override(self):
        env = {'RINGKEEPER_AI_PROVIDER': 'lemonade', 'RINGKEEPER_AI_URL': 'http://localhost:8000/api/v1',
               'RINGKEEPER_AI_MODEL': 'Llama-3.2-3B-Instruct-GGUF'}
        self.assertEqual(AB.resolve(env=env), ('lemonade', 'http://localhost:8000/api/v1', 'Llama-3.2-3B-Instruct-GGUF'))
        self.assertEqual(AB.resolve('ollama', None, 'x', env={})[2], 'x')

    def test_unknown_provider(self):
        with self.assertRaises(AB.AIError):
            AB.resolve(env={'RINGKEEPER_AI_PROVIDER': 'openai'})

    def test_health_url(self):
        self.assertEqual(AB.health_url('ollama', 'http://127.0.0.1:11434/'), 'http://127.0.0.1:11434/api/version')
        self.assertEqual(AB.health_url('lemonade', 'http://127.0.0.1:13305/api/v1'),
                         'http://127.0.0.1:13305/api/v1/health')

    def test_lemonade_still_loopback_only(self):
        for u in ('http://198.51.100.20:13305/api/v1', 'https://api.example.com/v1'):
            with self.assertRaises(AB.AIError):
                AB.chat([{'role': 'user', 'content': 'hi'}], provider='lemonade', url=u, model='m', timeout=1)


class TestLemonade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), MockOAI)
        cls.url = f'http://127.0.0.1:{cls.srv.server_address[1]}/api/v1'
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        MockOAI.replies, MockOAI.seen = [], []
        self.tmp = tempfile.TemporaryDirectory()
        self.nolog = os.path.join(self.tmp.name, 'none.json')
        self.nights = fake_nights(1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_request_shape_and_stats(self):
        text, st = AB.chat([{'role': 'user', 'content': 'hi'}], provider='lemonade', url=self.url,
                           model='mock-gguf', timeout=5, num_predict=99, temperature=0.2)
        path, body = MockOAI.seen[0]
        self.assertEqual(path, '/api/v1/chat/completions')
        self.assertEqual((body['model'], body['max_tokens'], body['temperature'], body['stream']),
                         ('mock-gguf', 99, 0.2, False))
        self.assertNotIn('options', body)  # Ollama-only field
        self.assertEqual(text, GOOD)
        self.assertEqual((st['provider'], st['eval_tokens'], st['tokens_per_s']), ('lemonade', 42, 150.0))

    def test_think_stripped_and_errors(self):
        MockOAI.replies = [oai('<think>hmm</think>\nHello.'), (500, {'error': {'message': 'model not loaded'}}),
                           (200, {'choices': []})]
        self.assertEqual(AB.chat([], provider='lemonade', url=self.url, model='m')[0], 'Hello.')
        with self.assertRaisesRegex(AB.AIError, 'HTTP 500'):
            AB.chat([], provider='lemonade', url=self.url, model='m')
        with self.assertRaisesRegex(AB.AIError, 'no choices'):
            AB.chat([], provider='lemonade', url=self.url, model='m')

    def test_note_via_lemonade(self):
        n = A.make_note(self.nights, url=self.url, model='mock-gguf', timeout=5, cycle_log=self.nolog,
                        provider='lemonade')
        self.assertEqual((n['source'], n['provider']), ('ai', 'lemonade'))
        self.assertEqual(n['lines'][-1], A.DISCLAIMER)

    def test_note_rejects_then_template_via_lemonade(self):
        MockOAI.replies = [oai('You may have a fever.'), oai('Possible infection.')]
        n = A.make_note(self.nights, url=self.url, model='m', timeout=5, cycle_log=self.nolog, provider='lemonade')
        self.assertEqual(n['source'], 'template')
        self.assertEqual(len(MockOAI.seen), 2)

    def test_ask_via_lemonade(self):
        r = A.ask(self.nights, 'How did I sleep?', url=self.url, model='m', timeout=5, cycle_log=self.nolog,
                  provider='lemonade')
        self.assertTrue(r['ok'])
        self.assertEqual(r['provider'], 'lemonade')

    def test_ask_down_names_provider(self):
        r = A.ask(self.nights, 'hi', url='http://127.0.0.1:9/api/v1', timeout=1, cycle_log=self.nolog,
                  provider='lemonade')
        self.assertFalse(r['ok'])
        self.assertIn('lemonade', r['answer'])

    def test_cli_provider_switch(self):
        import contextlib
        import io
        nightly = os.path.join(self.tmp.name, 'nightly.json')
        with open(nightly, 'w') as f:
            json.dump({'nights': self.nights}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = A.main(['ask', 'How did I sleep?', '--provider', 'lemonade', '--url', self.url,
                         '--nightly', nightly, '--cycle-log', self.nolog, '--json'])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.getvalue())['provider'], 'lemonade')
        self.assertEqual(MockOAI.seen[0][1]['model'], 'Qwen3-4B-Instruct-2507-GGUF')  # lemonade default model


if __name__ == '__main__':
    unittest.main()
