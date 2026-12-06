#!/usr/bin/env python3
"""Benchmark RingKeeper's local-AI providers (Ollama vs AMD Lemonade) on the same prompt.

Measures, per run, with streaming so the first token is visible:
  ttft_s        time to first generated token (request sent -> first non-empty content chunk)
  total_s       request sent -> stream finished
  tokens        generated tokens (server-reported; falls back to counting chunks)
  tok_per_s     decode speed = (tokens - 1) / (total_s - ttft_s), measured the same way for both

The prompt is RingKeeper's real morning-note prompt built from SYNTHETIC sleep data (never your
data). A unique run id is put at the start of every prompt so neither server can reuse a cached
prompt prefix: each run pays the full prompt cost. One warm-up run per provider is not counted
(it also loads the model). Loopback servers only, stdlib only.

    python3 -I tools/bench_ai.py [--runs 5] [--max-tokens 200] [--providers ollama,lemonade] [--scenario note|long]
                                 [--json-out bench.json] [--markdown]
Env/flags for each server follow ai_backend.py: RINGKEEPER_AI_*-style defaults per provider,
override with --ollama-url/--ollama-model/--lemonade-url/--lemonade-model.
"""
import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'analysis'))
sys.path.insert(0, os.path.join(HERE, 'analysis', 'tests'))
import ai_backend as AB  # noqa: E402
import ai_note as A  # noqa: E402
from test_analysis import fake_nights  # noqa: E402  (synthetic nights shared with the test suite)


LONG_ASK = ('Walk me through the last 7 nights one by one: for each night give sleep time, resting heart rate '
            'and HRV, then explain the overall trend and three everyday habits to try. Be thorough (about 400 words).')


def prompt_messages(run_id, scenario='note'):
    """note = RingKeeper's real morning-note prompt (short reply); long = a chat question with a long reply."""
    ns = fake_nights(21)
    ns[-1].update(hr_low=54, rmssd_avg=70, sleep_min_est=395)
    data = 'Data (JSON):\n' + json.dumps(A.build_context(ns, with_cycle=False), separators=(',', ':'))
    if scenario == 'long':
        return [{'role': 'system', 'content': f'[run {run_id}] ' + A.SYSTEM_ASK.replace(' Plain text, at most 6 short lines.', '')},
                {'role': 'user', 'content': data + '\n\nQuestion: ' + LONG_ASK}]
    return [{'role': 'system', 'content': f'[run {run_id}] ' + A.SYSTEM_NOTE},
            {'role': 'user', 'content': data + '\n\nWrite the morning note now (max 4 short lines).'}]


def _open(url, payload, timeout):
    AB.assert_loopback(url)
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)


def run_ollama(url, model, msgs, max_tokens, timeout):
    t0 = time.perf_counter()
    ttft, chunks, tokens = None, 0, None
    with _open(url.rstrip('/') + '/api/chat', {
            'model': model, 'messages': msgs, 'stream': True, 'keep_alive': '10m',
            'options': {'temperature': 0, 'seed': 7, 'num_predict': max_tokens, 'num_ctx': AB.NUM_CTX}},
            timeout) as r:
        for line in r:
            if not line.strip():
                continue
            j = json.loads(line)
            if (j.get('message') or {}).get('content'):
                chunks += 1
                ttft = ttft or time.perf_counter() - t0
            if j.get('done'):
                tokens = j.get('eval_count')
    return t0, ttft, time.perf_counter() - t0, tokens or chunks


def run_openai(url, model, msgs, max_tokens, timeout):
    t0 = time.perf_counter()
    ttft, chunks, tokens = None, 0, None
    with _open(url.rstrip('/') + '/chat/completions', {
            'model': model, 'messages': msgs, 'stream': True, 'temperature': 0, 'seed': 7,
            'max_tokens': max_tokens, 'stream_options': {'include_usage': True}}, timeout) as r:
        for raw in r:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            j = json.loads(data)
            for c in j.get('choices') or []:
                if (c.get('delta') or {}).get('content'):
                    chunks += 1
                    ttft = ttft or time.perf_counter() - t0
            if j.get('usage'):
                tokens = j['usage'].get('completion_tokens') or tokens
    return t0, ttft, time.perf_counter() - t0, tokens or chunks


RUNNERS = {'ollama': run_ollama, 'lemonade': run_openai}


def bench(provider, url, model, runs, max_tokens, timeout, scenario='note'):
    out = []
    for i in range(runs + 1):  # run 0 = warm-up (model load), not counted
        _, ttft, total, tokens = RUNNERS[provider](url, model, prompt_messages(f'{provider}-{i}-{time.time_ns()}', scenario),
                                                   max_tokens, timeout)
        if i == 0:
            continue
        tps = (tokens - 1) / (total - ttft) if ttft and tokens > 1 and total > ttft else None
        out.append({'run': i, 'ttft_s': round(ttft, 4) if ttft else None, 'total_s': round(total, 3),
                    'tokens': tokens, 'tok_per_s': round(tps, 1) if tps else None})
        print(f'{provider:9s} run {i}: ttft {out[-1]["ttft_s"]}s  total {out[-1]["total_s"]}s  '
              f'{tokens} tok  {out[-1]["tok_per_s"]} tok/s', file=sys.stderr)
    return out


def summarize(rows):
    def stat(k):
        v = [r[k] for r in rows if r[k] is not None]
        return {'median': round(statistics.median(v), 3), 'mean': round(statistics.mean(v), 3),
                'min': round(min(v), 3), 'max': round(max(v), 3)} if v else None
    return {k: stat(k) for k in ('ttft_s', 'tok_per_s', 'total_s', 'tokens')}


def _cmd(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def hardware():
    cpu = None
    try:
        with open('/proc/cpuinfo') as f:
            cpu = next((ln.split(':', 1)[1].strip() for ln in f if ln.startswith('model name')), None)
    except OSError:
        pass
    gpu = None
    for smi in ('nvidia-smi', '/usr/lib/wsl/lib/nvidia-smi'):
        gpu = _cmd(smi, '--query-gpu=name,memory.total,driver_version', '--format=csv,noheader')
        if gpu:
            break
    return {'os': platform.platform(), 'cpu': cpu or platform.processor(), 'gpu': gpu,
            'python': platform.python_version(), 'ollama': _cmd('ollama', '--version'),
            'lemonade': _cmd('lemonade', '--version')}


def markdown(res):
    lines = ['| Provider | Model | TTFT median (s) | Decode tok/s median | Total median (s) | Tokens (median) |',
             '|---|---|---|---|---|---|']
    for p, r in res['providers'].items():
        s = r['summary']
        lines.append(f"| {p} | `{r['model']}` | {s['ttft_s']['median']:.3f} | {s['tok_per_s']['median']:.1f} | "
                     f"{s['total_s']['median']:.2f} | {s['tokens']['median']:.0f} |")
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Ollama vs Lemonade benchmark (loopback, synthetic prompt)')
    ap.add_argument('--runs', type=int, default=5)
    ap.add_argument('--max-tokens', type=int, default=200)
    ap.add_argument('--timeout', type=float, default=300)
    ap.add_argument('--providers', default='ollama,lemonade')
    ap.add_argument('--scenario', choices=('note', 'long'), default='note',
                    help='note: real morning-note prompt (~60-token reply); long: chat question, ~400-word reply')
    for p in AB.PROVIDERS:
        ap.add_argument(f'--{p}-url', default=AB.PROVIDERS[p]['url'])
        ap.add_argument(f'--{p}-model', default=AB.PROVIDERS[p]['model'])
    ap.add_argument('--json-out')
    ap.add_argument('--markdown', action='store_true', help='also print a Markdown table')
    a = ap.parse_args(argv)
    res = {'date': time.strftime('%Y-%m-%d'), 'scenario': a.scenario, 'runs': a.runs, 'max_tokens': a.max_tokens,
           'hardware': hardware(), 'providers': {}}
    for p in [x.strip() for x in a.providers.split(',') if x.strip()]:
        url, model = getattr(a, f'{p}_url'), getattr(a, f'{p}_model')
        rows = bench(p, url, model, a.runs, a.max_tokens, a.timeout, a.scenario)
        res['providers'][p] = {'url': url, 'model': model, 'runs': rows, 'summary': summarize(rows)}
    if a.json_out:
        with open(a.json_out, 'w') as f:
            json.dump(res, f, indent=1)
    print(json.dumps({p: r['summary'] for p, r in res['providers'].items()} | {'hardware': res['hardware']}, indent=1))
    if a.markdown:
        print(markdown(res))
    return 0


if __name__ == '__main__':
    sys.exit(main())
