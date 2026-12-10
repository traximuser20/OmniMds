#!/usr/bin/env python3
"""Sync ALL OmniRoute agent-skills (SKILL.md) into every local agent harness.

Usage:  python3 sync_omniroute_agent_skills.py

Reads key from ~/.omniroute/.api-key.txt (never prints it).
Requires a running OmniRoute at http://127.0.0.1:20128.
Does NOT touch pre-existing skills (only writes <id>/SKILL.md for OmniRoute ids).
Separately (root): copy staged skills into <omniroute>/dist/skills for /api/agent-skills/coverage.
"""
import json, os, urllib.request

HOME = os.path.expanduser('~')
BASE = os.environ.get('OMNIROUTE_BASE_URL', 'http://127.0.0.1:20128')
KEY_FILE = os.path.join(HOME, '.omniroute', '.api-key.txt')

with open(KEY_FILE) as f:
    KEY = f.read().strip()
H = {'Authorization': 'Bearer ' + KEY}


def get(path, base=None):
    req = urllib.request.Request((base or BASE) + path, headers=H)
    return urllib.request.urlopen(req, timeout=30).read().decode()


def get_raw_url(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'sync'})
    return urllib.request.urlopen(req, timeout=30).read().decode()


catalog = json.loads(get('/api/agent-skills'))
skills = catalog.get('skills') or catalog
ids = [s['id'] for s in skills if isinstance(s, dict) and s.get('id')]
raws = {s.get('id'): s for s in skills if isinstance(s, dict)}
print('catalog size:', len(ids))

TARGETS = [
    os.path.join(HOME, '.claude', 'skills'),
    os.path.join(HOME, '.config', 'opencode', 'skills'),
    os.path.join(HOME, '.codex', 'skills'),
    os.path.join(HOME, '.agents', 'skills'),
    os.path.join(HOME, '.kimi-code', 'skills'),      # optional
    os.path.join(HOME, '.config', 'agents', 'skills')  # optional
]
for t in TARGETS:
    os.makedirs(t, exist_ok=True)

failed = []
staged = os.path.join(HOME, '.omniroute', 'skills-export')
os.makedirs(staged, exist_ok=True)

for sid in ids:
    try:
        body = get('/api/agent-skills/%s/raw' % sid)
    except Exception as e:
        raw_url = (raws.get(sid) or {}).get('rawUrl')
        try:
            body = get_raw_url(raw_url) if raw_url else None
        except Exception as e2:
            failed.append((sid, str(e), str(e2))); continue
        if not body:
            failed.append((sid, str(e), 'no rawUrl')); continue
    if not body or not body.strip():
        failed.append((sid, 'empty body', '')); continue
    for t in TARGETS:
        d = os.path.join(t, sid); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'SKILL.md'), 'w') as f:
            f.write(body)
    d = os.path.join(staged, sid); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'SKILL.md'), 'w') as f:
        f.write(body)

print('failed:', len(failed))
for sid, e1, e2 in failed[:10]:
    print(' -', sid, '|', e1[:60], '|', e2[:60])
print('staged for dist/skills:', staged)
print('done;', len(ids) - len(failed), 'of', len(ids))
