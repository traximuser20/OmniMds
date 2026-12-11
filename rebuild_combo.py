#!/usr/bin/env python3
"""Rebuild + verify `resilient-failover` with the verified 9-provider chain.

Re-scan first! Chain verified live on 2026-12-10 on the reference machine;
current membership, order, strategy, and combo ID re-verified on 2026-12-11.
Run `scan_providers.py` / `test_candidates.py`-style checks on THIS account before/after.
"""
import json, os, urllib.request

HOME = os.path.expanduser('~')
BASE = os.environ.get('OMNIROUTE_BASE_URL', 'http://127.0.0.1:20128')
KEY_FILE = os.path.join(HOME, '.omniroute', '.api-key.txt')

with open(KEY_FILE) as f:
    KEY = f.read().strip()

COMBO_ID = os.environ.get('COMBO_ID', '')   # find via GET /api/combos ; match name 'resilient-failover'
COMBO_NAME = 'resilient-failover'

CHAIN = [
    "kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "aihorde/koboldcpp/Llama-3.2-3B-Instruct",
    "openrouter/openrouter/auto",
    "gemini/gemini-3.1-flash-lite",
    "grok-cli/grok-4.7",
    "github/gpt-4.1",
    "agy/gemini-3.1-flash-lite",
    "antigravity/gemini-3.1-flash-lite",
    "freeaiapikey/anthropic/claude-opus-4.7",
]


def req(path, method='GET', payload=None, timeout=60, v1=False):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + ('/v1' if v1 else '') + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    return urllib.request.urlopen(r, timeout=timeout).read().decode()


def find_combo_id():
    combos = json.loads(req('/api/combos'))
    items = combos.get('combos') or combos.get('data') or combos
    if isinstance(items, dict): items = list(items.values())
    for c in items:
        if isinstance(c, dict) and c.get('name') == COMBO_NAME:
            return c.get('id')
    raise SystemExit('combo %r not found; list combos' % COMBO_NAME)


def test(model, timeout=90):
    payload = {'model': model, 'messages': [{'role': 'user', 'content': 'Reply with the single word OK.'}],
               'max_tokens': int(os.environ.get('TEST_MAX_TOKENS', '256')),
               'stream': False, 'temperature': 0}
    try:
        body = json.loads(req('/chat/completions', 'POST', payload, timeout=timeout, v1=True))
        content = (body['choices'][0].get('message') or {}).get('content') or ''
        return content.strip() != '', content[:40]
    except Exception as e:
        return False, str(e)[:120]


def main():
    combo_id = COMBO_ID or find_combo_id()
    print('combo id:', combo_id)

    # pre-test every member individually
    results = []
    for m in CHAIN:
        ok, detail = test(m)
        print(('OK  ' if ok else 'FAIL'), m, '|', detail[:80])
        results.append((m, ok))
    bad = [m for m, ok in results if not ok]
    if bad:
        print('\nNot perfectly working right now:', bad)
        print('Remove/replace failing entries or re-scan; combo NOT changed. Set FORCE=1 to write anyway.')
        if not os.environ.get('FORCE'):
            raise SystemExit(1)

    working = [m for m, ok in results if ok] if os.environ.get('ONLY_WORKING') else CHAIN
    backup = req('/api/combos/' + combo_id)
    backup_path = os.environ.get('COMBO_BACKUP_FILE', os.path.expanduser('~/combo_backup.json'))
    with open(backup_path, 'w') as f:
        json.dump(json.loads(backup), f, indent=1)

    body = {'name': COMBO_NAME, 'strategy': 'priority', 'models': working}
    req('/api/combos/' + combo_id, 'PUT', body)

    after = json.loads(req('/api/combos/' + combo_id)); c = after.get('combo') or after
    got = [(m.get('model') if isinstance(m, dict) else m) for m in (c.get('models') or [])]
    print('\ncombo now (%d):' % len(got))
    for g in got: print(' -', g)

    ok, detail = test(COMBO_NAME, timeout=300)
    print('\nend-to-end resilient-failover:', 'OK' if ok else 'FAIL', '|', detail[:80])


if __name__ == '__main__':
    main()
