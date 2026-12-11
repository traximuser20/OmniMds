---
name: omniroute
description: Use OmniRoute v3.8.55 — the local AI gateway on this machine (http://127.0.0.1:20128). Covers service management, health checks, secret-safe credential lookup, CLI commands, the rebuilt 9-provider resilient-failover combo, which providers are connected vs quota/paywall-blocked, compression (on, standard), MCP + A2A (on), the 46 synced OmniRoute agent skills, empty-turn recovery, and Claude Code / OpenCode / Codex integration. Invoke when the user asks about OmniRoute, the local gateway, routing models, provider setup, combos, or flags.
---

# OmniRoute — Local AI Gateway

OmniRoute **v3.8.55** (npm global at `/usr/lib/node_modules/omniroute`, binary `/usr/bin/omniroute`, Node 22/24)
runs as a systemd **user** service. Machine-wide reference: `/home/arch/AGENTS.md`. DB (`~/.omniroute/storage.sqlite`)
is the source of truth for combos, flags, settings, providers — verify against `GET /api/combos`, `GET /api/settings`,
or `key_value`, not against docs.

## Endpoints
- Dashboard: http://127.0.0.1:20128
- API base: http://127.0.0.1:20128/v1 — `/v1/*` requires `Authorization: Bearer <key>` even when `REQUIRES_API_KEY=false`
- Chat: `POST /v1/chat/completions`, `POST /v1/responses`, `POST /v1/completions`, `GET /v1/models`, `POST /v1/models/query`, embeddings, images, audio, OCR, `GET /v1/ws`
- Management REST under `/api/...` (~107 namespaces): providers, combos, keys, models, usage, quota, cache, compression, resilience, mcp, a2a, skills, agent-skills, webhooks, settings, monitoring, logs, batches, backup, radar, …
- Health: `GET /api/monitoring/health` → `{"status":"healthy","setupComplete":true}`
- A2A: `GET /.well-known/agent.json`, JSON-RPC `message/send`, `message/stream`, `tasks/get`, `tasks/cancel` (6 skills); **push notifications NOT implemented** — use webhook dispatcher instead

## Service management
```bash
systemctl --user status omniroute.service
systemctl --user restart omniroute.service   # after any config/secret change
systemctl --user stop omniroute.service
```
Unit: `~/.config/systemd/user/omniroute.service`. Data dir: `~/.omniroute` (`DATA_DIR`); sqlite WAL + backups.
Do **not** run `omniroute serve` in the foreground when the service exists. `omniroute serve --headless` / `OMNIROUTE_HEADLESS=1`
= proxy-only. Binds `127.0.0.1` only; LAN needs `OMNIROUTE_SERVER_HOST=0.0.0.0` + `REQUIRE_API_KEY=true` + restart.
If the dashboard 500s but `/api/*` is fine, restart — stale deleted-cwd from `omniroute update`; don't run a second server.
OmniRoute binds listeners 20128/20131/20132; nothing on legacy 20199.

## Credentials — never print or commit
- API key: use `$(cat ~/.omniroute/.api-key.txt)` in-shell (mode 600); format `sk-…`. Never `echo` it.
- Admin password: `$(cat ~/.omniroute/.admin-password.txt)`. `omniroute reset-password` + restart to reset.
- `STORAGE_ENCRYPTION_KEY`, timeouts in `~/.omniroute/.env` — **never overwrite** `STORAGE_ENCRYPTION_KEY`.
- Dashboard login: `POST /api/auth/login` `{"password":...}` built in-shell from file; `curl -c` cookie jar. Session cookie `auth_token`. `PATCH /api/settings` with Bearer key or `x-omniroute-cli-token` works for settings.
- Other secrets you may find (OAuth tokens, provider keys, webhook secrets): don't print; read where the app stores them; don't commit.

## Verify
```bash
curl -sS http://127.0.0.1:20128/api/monitoring/health
curl -sS -H "Authorization: Bearer $(cat ~/.omniroute/.api-key.txt)" http://127.0.0.1:20128/v1/models
omniroute doctor
```
Compression header check: responses echo `X-OmniRoute-Compression`. Combo trace: `X-OmniRoute-Combo-Trace`. Cache: `X-OmniRoute-Cache(-Hit)`.
Model ids are `<provider>/<model>` (`gemini/gemini-3.1-flash-lite`, `github/gpt-4.1`, `kilocode/...`, `openrouter/openrouter/auto`, …);
auto combos `auto`, `auto/coding`, `auto/fast`, `auto/cheap`, `auto/subscription`, `auto/thrifty`, `auto/offline`, `auto/smart`, `auto/lkgp`, `auto/chaos`, `auto/best-*`, `auto/pro-*`;
named `resilient-failover`. **Prefer `resilient-failover` over `auto`/`auto/*`** (AUTO_COMBO_KEYLESS_TRANSPORT_GATE=true).

## CLI highlights (run `omniroute <cmd> --help`; `--output table|json|jsonl|csv`, `--quiet`, `--no-color`)
```bash
omniroute version|doctor|status|health|models [provider]
omniroute providers {list,available,test,test-all,edit,add,remove,auth,import,sync-models}
omniroute providers test <idOrName>   # oauth connections report SKIP for api-key probe — expected
omniroute keys {list,add,rotate,revoke} ; omniroute usage|cost|quota
omniroute combo {list,create,delete,switch,suggest} ; omniroute resilience reset --provider <p> --all-cooldowns --yes
omniroute compression|context-eng ; omniroute cache
omniroute mcp ; omniroute a2a ; omniroute webhooks ; omniroute skills {list,install,enable,disable,execute,marketplace,skillssh}
omniroute run {claude|codex|aider|goose|opencode|qwen|gemini} ; omniroute configure <cli> ; omniroute setup <cli>
omniroute backup|restore ; omniroute sync ; omniroute remote... (connect/contexts/tokens)
```
Top-level groups also include memory, logs, policy, pricing, packs, plugin, telemetry, translator, openapi, radar, tunnels.

## Resilient combo `resilient-failover` (rebuilt 2026-12-10, priority, id `eaee2d37-67ff-4d2b-99fd-230236ea9662`)
Live-tested chain (all 16 active providers rescanned; only verified-working kept; full detail in `AGENTS.md`):
1. `kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`
2. `aihorde/koboldcpp/Llama-3.2-3B-Instruct`
3. `openrouter/openrouter/auto`
4. `gemini/gemini-3.1-flash-lite`
5. `grok-cli/grok-4.7`
6. `github/gpt-4.1`
7. `agy/gemini-3.1-flash-lite`
8. `antigravity/gemini-3.1-flash-lite`
9. `freeaiapikey/anthropic/claude-opus-4.7`

Update: `PUT /api/combos/<id>` `{"name":"resilient-failover","strategy":"priority","models":["provider/model",...]}` (models as strings).
**Connected but inference-blocked today:** `codex` (quota ~21 h), `kiro` (quota ~23 m; `tos: avoid`, reset after checking `retry_after`),
`ollama-cloud` (connected, full catalog, needs provider credits; `importFreeModelsOnly=true`), `opencode-zen`
(`importFreeModelsOnly=true`; `[403] Model access is disabled`, `[402]` needs balance; free ids `*-free`,`big-pickle` cooling down),
`freebuff` (**`[410] This version of Freebuff is out of date`**; not fixable from OmniRoute — check server
`x-freebuff-client-version`/minimum; connection `rate_limited_until`; `POST /api/resilience/reset`; `reset after 24h`;
local Freebuff CLI `0.2.38` + OmniRoute re-login; `x-freebuff-client-version`, `CODEBUFF_CLI_VERSION`, model/agent ids,
headers + source + compiled tested + **reverted**; use Freebuff CLI / Freebuff Desktop; see AGENTS Freebuff),
`chutes` (`[402]` no credits), `zed-hosted` (no live models).
Removed bad stale ids: `agy/claude-sonnet-4.6`, `antigravity/claude-opus-4.6-thinking`, `aihorde/koboldcpp/Angelic_Eclipse-12B`, `aihorde/koboldcpp/gemma-4-12B-it`,
`opencode-zen/qwen3.5-plus`, `kiro/auto`, `codex/gpt-5.6-terra`, `freebuff/deepseek/deepseek-v4-flash`, `ollama-cloud/gpt-oss:20b`.
Re-scan: `omniroute resilience reset --provider <p> --all-cooldowns` + test `provider/model`.

**Empty-turn / stream recovery** (flags read live, no restart; `FLUSH_EMPTY_RETRY_ENABLED`, `EMPTY_STREAM_SIBLING_RECOVERY_ENABLED`,
`STREAM_RECOVERY_ENABLED`, `STREAM_READINESS_STALL_RETRY` = true; `EMPTY_TURN_RETRY_MAX=4`; `AUTO_COMBO_KEYLESS_TRANSPORT_GATE=true`).
Nemotron + `gemini-3.1-flash-lite` are reasoning-heavy; empty `content` can just mean output budget spent on reasoning — retest
with larger `max_tokens`. Claude Code caps reasoning `MAX_THINKING_TOKENS=8192` under `CLAUDE_CODE_MAX_OUTPUT_TOKENS=16384`.
Diagnose `call_logs`: `has_content`, `tokens_out`, `tokens_reasoning`, `error_type`. Avoid repeated identical retries.

## Compression (key_value `compression`) — ENABLED `defaultMode=standard`, `preserveSystemPrompt=true`
12 engines (Session-Dedup, CCR, Lite, RTK, Responses Tool Output, Headroom, Relevance, Caveman, Aggressive, LLMLingua-2, Ultra, OmniGlyph);
modes off/lite/standard/aggressive/ultra/rtk/codex-responses/omniglyph/stacked; standard echo `X-OmniRoute-Compression: stacked; source=default`.
Configure `PUT /api/settings/compression` `{"enabled":true,"defaultMode":"standard"}` (PATCH → 405; not `/api/compression`).
Precedence: per-request `x-omniroute-compression` header > combo override > named profile > adaptive/auto-trigger > panel default > off.
CLI `omniroute compression ...` / `omniroute context-eng ...`. `mcpAccessibility` (maxTextChars, collapseThreshold, keepHead/keepTail),
`cavemanConfig`, `comboOverrides`, `activeComboId`. Presets Lite ~15% / Standard ~30% / Aggressive ~50% / Ultra ~75% / RTK 60–90% / Stacked 78–95%.

## MCP + A2A (enabled 2026-12-10) + OmniRoute MCP wired into all 3 CLIs
- **MCP**: `{"mcpEnabled":true,"mcpTransport":"streamable-http"}`. `POST /api/mcp/stream`; handshake `initialize` →
  `Mcp-Session-Id` → `notifications/initialized` → `tools/list`; **110 tools**, protocol `2025-03-26`, `streamable-http`
  only (`/api/mcp/sse` 400s while set; SSE vs streamable exclusive); `/api/mcp/status`, `/api/mcp/tools`, `/api/mcp/audit`,
  `/api/mcp/restart`. stdio `omniroute --mcp`. Scoped auth (33 scopes); audit trail.
  `GET /api/mcp/tools` returns a **45-entry lightweight registry** (`total=45`, `mappedTotal=45`); full **110-tool**
  inventory requires `tools/list`. Registered as MCP server `omniroute` in
  Claude Code (user scope, Bearer header), OpenCode (`mcp.servers`, `type: remote`, Bearer header; `mcp add --global` **before** `--`;
  config is JSONC not strict JSON; don't `json.load` raw), Codex (`[mcp_servers.omniroute]`, `bearer_token_env_var=OMNIROUTE_API_KEY`;
  `codex exec` needs `--dangerously-bypass-approvals-and-sandbox` or tools are cancelled; `OMNIROUTE_API_KEY` from
  `~/.omniroute/.api-key.txt`, set in bashrc/profile + environment.d). Verified `omniroute_get_health`/`get_health` → `healthy`.
- **A2A**: `{"a2aEnabled":true}`. `/.well-known/agent.json`; `message/send`, `message/stream`, `tasks/get`, `tasks/cancel`
  (+ `SendMessage`, `SendStreamingMessage`); `pushNotifications=false` hardcoded; `capabilities.pushNotifications` NOT
  implemented. **Webhooks** (`POST /api/webhooks`, HMAC `X-Webhook-Signature: sha256=<hmac(secret,rawBody)>`; events
  `request.completed`, `request.failed`, `quota.exceeded`, `provider.exhausted`, `proxy.*`, `token.refresh_failed`, `test.ping`, `*`;
  `POST /api/webhooks/<id>/test`); `PUT /api/webhooks/<id>`. SSRF guard blocks loopback/private `blocked_private` unless
  `OMNIROUTE_ALLOW_PRIVATE_PROVIDER_URLS=true`. Current subscription id `c79cf474-e001-418f-81c8-e2089e985ddf`
  (webhook.site placeholder; swap later).
- Radar: `RADAR_ENABLED=true`, `radar_settings.opt_in=1`; `GET /api/radar/*`, `omniroute radar {status,sync}` (CLI prints nothing);
  catalog syncing, referrals; offers/intel need supporter key; Bearer key not `x-omniroute-cli-token`. Dashboard `/dashboard/*`
  (needs login); Copilot + GitHub CLI + plugins; Kiro imported OAuth; provider OAuth handled by OmniRoute dashboard/CLI.

## OmniRoute agent skills (all 46 synced 2026-12-10)
- Source: `GET /api/agent-skills`, raw `/api/agent-skills/<id>/raw`, GitHub `skills/<id>/SKILL.md`; generated by
  `src/lib/agentSkills/generator.ts`. `GET /api/agent-skills/coverage` → **api 23/23 · cli 21/21 · config 1/1 · totalSkills=45**
  + external `ponytail`.
- **API `omni-*`**: omni-auth, omni-providers, omni-models, omni-combos-routing, omni-api-keys, omni-usage-logs, omni-budget,
  omni-settings, omni-proxies, omni-cache, omni-compression, omni-context-rtk, omni-resilience, omni-cli-tools, omni-tunnels,
  omni-sync-cloud, omni-db-backups, omni-webhooks, omni-mcp, omni-agents-a2a, omni-version-manager, omni-inference, omni-github-skills.
- **CLI `cli-*`**: cli-serve, cli-health, cli-providers, cli-keys, cli-models, cli-chat, cli-routing, cli-resilience, cli-compression,
  cli-contexts, cli-cost-usage, cli-mcp, cli-a2a, cli-tunnel, cli-backup-sync, cli-policy-audit, cli-batches, cli-eval,
  cli-plugins-skills, cli-setup, cli-skill-collector.
- **Config**: config-codex-cli. **External**: ponytail. Installed to `~/.claude/skills`, `~/.config/opencode/skills`,
  `~/.codex/skills`, `~/.agents/skills`, `/usr/lib/node_modules/omniroute/dist/skills`. Re-sync `python3 ~/sync_omniroute_agent_skills.py`
  (+ `dist/skills` copy needs pkexec; `dist/skills` + source patches are **lost on `omniroute update`**; re-apply then).
  Pre-existing `omniroute` skill + `config-*` + ECC skills untouched. `omniroute skills` CLI = separate server-side runtime
  (sandbox/builtin/custom/hybrid + `skillssh` + `marketplace`, `install`, `enable`, `disable`, `execute`); empty here; no
  marketplace/skillssh installs without approval.

## Providers (active connections: 16; combo-relevant status checked 2026-12-10)
- **Serving verified**: `kilocode`, `aihorde`, `openrouter`, `gemini`, `grok-cli`, `github`, `agy`, `antigravity`, `freeaiapikey`.
- **Connected, currently quota/paywall/version-blocked**: `codex`, `kiro`, `ollama-cloud`, `opencode-zen`, `freebuff`, `chutes`;
  `zed-hosted`. Retired triggers in DB: `felo-web`, `qwen-web`, `chatgpt-web`/`cgpt-web`, `microsoft-designer-web`.
- **GitHub Copilot**: `github/gpt-4.1`, `github/gpt-4.1-2025-04-14`, `github/gpt-4o*`, `github/claude-haiku-4.5` (plan-gated
  `model_not_supported` on free Copilot); other listed ids may 400. Copilot `model_picker_enabled===false` filter **patched**
  in `dist/.build/next/server/chunks/1438.js` + `open-sse/services/githubCopilotModels.ts`; **not** `chunks/57705.js`;
  connection `isActive=true`, `defaultModel=github/gpt-4.1`, pricing $0; `operatorDisabledAt`/`autoDisabledAt`/`banDisabledAt`
  cleared; restart after patching; re-apply after `omniroute update`. Connection id `14a02509-8cce-4092-8813-165ee1f3841c`.
- **Kiro**: `kiro/auto`, `claude-sonnet-4.5`, `claude-haiku-4.5`, `deepseek-3.2`, `minimax-m2.5`, `minimax-m2.1`, `glm-5`,
  `qwen3-coder-next`, `*-low/-medium/-high`, `no-think/*`, `kr/*`; quota reset time-based; credits (`KIRO_CREDIT_PRICE_USD`);
  OAuth imported (Google); profile ARN set; `tos: avoid`.
- **Codex**: `gpt-5.6-terra`, `gpt-5.6-luna`, `gpt-6-luna`, `gpt-reserve`, `codex-auto-review`, `*-image`, …; ChatGPT account quota.
- **AI Horde**: `koboldcpp/*`, `Qwen/*`, `koboldcpp/L3-8B-Stheno-v3.2`, `Qwen3-0.6B`, `Llama-3.2-*`, `Cydonia-24B` (varies by live workers);
  `horde/*` alias. AIHorde key may itself be expired but anonymous/kudos models may still serve.
- **Claude Code + OpenCode + Codex + other CLIs** wired to `resilient-failover`; OpenCode provider `omniroute`, package
  `@opencode/ai/providers/openai-compatible`, `@omniroute/opencode-plugin`, base `http://127.0.0.1:20128/v1`, key from file,
  `model`/`small_model` = `omniroute/resilient-failover`, `omniroute setup opencode --auth`. Claude Code `modelPicker`
  label `Resilient Failover (OmniRoute)` = real 9-step chain; `env.ANTHROPIC_MODEL` + top-level `model` both `resilient-failover`;
  hooks + `settings.local.json` managed by external harness `~/.local/share/harness/` — don't overwrite; permissions
  `bypassPermissions`; `GITHUB_PERSONAL_ACCESS_TOKEN`, `MCP_*`, `GATEWAY`, `CLAUDE_CODE_*` env set in `settings.json` `env`.

## Safety
- Never print or commit secrets; read `~/.omniroute/*.txt` / `.env`, provider creds; `$(cat ...)`, don't `echo`. Don't touch
  `~/.claude/settings.json` hooks or `STORAGE_ENCRYPTION_KEY`. Don't edit `/usr/lib/node_modules/omniroute` except explicitly
  requested + reversible pkexec patches; note **lost on `omniroute update`**. Backup before combo/flag changes
  (`omniroute backup`; combo JSON snapshot). Cooldowns/quota are time-based; check `retry_after`. Don't `git commit` secrets.
- Upstream docs in repo; machine truth `/home/arch/AGENTS.md`; keep both + this skill in sync with DB after changes.
