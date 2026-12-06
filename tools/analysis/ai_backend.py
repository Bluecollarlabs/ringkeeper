#!/usr/bin/env python3
"""Tiny provider layer for RingKeeper's local AI: one `chat()` call, two loopback-only backends.

    ollama    Ollama's native API            POST {url}/api/chat              (default)
    lemonade  AMD Lemonade Server, or any    POST {url}/chat/completions
              OpenAI-compatible local server  (url already ends in /api/v1 or /v1)

Pick one with RINGKEEPER_AI_PROVIDER (or --provider on the CLIs). RINGKEEPER_AI_URL and
RINGKEEPER_AI_MODEL override the per-provider defaults below. Whatever the provider, the URL
must be loopback (assert_loopback): health data never leaves this PC. Stdlib only.
"""
import ipaddress
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

PROVIDERS = {
    'ollama': {'url': 'http://127.0.0.1:11434', 'model': 'qwen3:4b-instruct-2507-q4_K_M'},
    # Lemonade Server >= 9.x listens on 13305 by default (older releases used 8000).
    'lemonade': {'url': 'http://127.0.0.1:13305/api/v1', 'model': 'Qwen3-4B-Instruct-2507-GGUF'},
}
DEFAULT_PROVIDER = 'ollama'
NUM_CTX = 4096


class AIError(Exception):
    pass


def resolve(provider=None, url=None, model=None, env=None):
    """(provider, url, model) from explicit args > RINGKEEPER_AI_* env > provider defaults."""
    env = os.environ if env is None else env
    p = (provider or env.get('RINGKEEPER_AI_PROVIDER') or DEFAULT_PROVIDER).strip().lower()
    if p not in PROVIDERS:
        raise AIError(f'unknown AI provider {p!r} (choose: {", ".join(PROVIDERS)})')
    d = PROVIDERS[p]
    return p, url or env.get('RINGKEEPER_AI_URL') or d['url'], model or env.get('RINGKEEPER_AI_MODEL') or d['model']


def health_url(provider, url):
    """GET endpoint that proves the server is up (used by tools/health_check.py)."""
    return url.rstrip('/') + ('/api/version' if provider == 'ollama' else '/health')


def assert_loopback(url):
    """Refuse anything that is not this machine: the privacy guarantee lives here."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname:
        raise AIError(f'bad AI url: {url!r}')
    h = u.hostname
    if h == 'localhost':
        return
    try:
        if ipaddress.ip_address(h).is_loopback:
            return
    except ValueError:
        pass
    raise AIError(f'refusing non-loopback AI endpoint {h!r}: health data stays on this PC')


def _post(url, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never via a proxy
    try:
        with opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        with e:
            detail = e.read(300).decode('utf-8', 'replace')
        raise AIError(f'HTTP {e.code}: {detail}') from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise AIError(f'{type(e).__name__}: {e}') from None


def _ollama(messages, url, model, timeout, num_predict, temperature):
    j = _post(url.rstrip('/') + '/api/chat', {
        'model': model, 'messages': messages, 'stream': False,
        'options': {'temperature': temperature, 'num_predict': num_predict, 'num_ctx': NUM_CTX, 'seed': 7},
        'keep_alive': '10m',
    }, timeout)
    if j.get('error'):
        raise AIError(str(j['error']))
    ec, ed = j.get('eval_count'), j.get('eval_duration')
    return ((j.get('message') or {}).get('content') or ''), j.get('model', model), ec, \
        (round(ec / ed * 1e9, 1) if ec and ed else None)


def _openai(messages, url, model, timeout, num_predict, temperature):
    j = _post(url.rstrip('/') + '/chat/completions', {
        'model': model, 'messages': messages, 'stream': False,
        'temperature': temperature, 'max_tokens': num_predict, 'seed': 7,
    }, timeout)
    if j.get('error'):
        err = j['error']
        raise AIError(str(err.get('message', err) if isinstance(err, dict) else err))
    choices = j.get('choices') or []
    if not choices:
        raise AIError('no choices in reply')
    text = ((choices[0].get('message') or {}).get('content') or '')
    ec = (j.get('usage') or {}).get('completion_tokens')
    tps = (j.get('timings') or {}).get('predicted_per_second')  # llama.cpp-based servers (Lemonade)
    return text, j.get('model', model), ec, (round(tps, 1) if tps else None)


BACKENDS = {'ollama': _ollama, 'lemonade': _openai}


def chat(messages, provider=None, url=None, model=None, timeout=90, num_predict=220, temperature=0.4):
    """Non-streaming chat on a loopback server -> (text, stats). Raises AIError on any failure."""
    provider, url, model = resolve(provider, url, model)
    assert_loopback(url)
    t0 = time.monotonic()
    text, used_model, ec, tps = BACKENDS[provider](messages, url, model, timeout, num_predict, temperature)
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S).strip()
    return text, {'provider': provider, 'model': used_model, 'wall_s': round(time.monotonic() - t0, 2),
                  'eval_tokens': ec, 'tokens_per_s': tps}
