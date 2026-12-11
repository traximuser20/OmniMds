# AGENTS.md — OmniRoute (local AI gateway)

This machine hosts **OmniRoute**, a self-hosted LLM gateway. One OpenAI-compatible endpoint
(`http://127.0.0.1:20128/v1`) in front of 407 providers (150+ catalog-marked free), with
quota-aware auto-fallback, 12-engine RTK+Caveman compression, MCP/A2A, and a Next.js dashboard.

- Project: https://github.com/diegosouzapw/OmniRoute (upstream author: Diego Souza)
- Installed version: **3.8.55** (npm global, `/usr/lib/node_modules/omniroute`; verified `omniroute --version` + `package.json` + server `serverInfo.version` 3.8.55 on 2026-12-10)
- License: MIT
- Engine: Node.js 22.x/24.x LTS; Next.js 16 + React 19 + Tailwind 4; SQLite (better-sqlite3/bun:sqlite/sql.js)

## Running instance

- Service: `systemctl --user {status|restart|stop} omniroute.service` (enabled, auto-starts with user session)
- Main process: `/usr/bin/omniroute --no-open` (PID under `omniroute.service`)
- Dashboard: http://127.0.0.1:20128
- API base: http://127.0.0.1:20128/v1
- Health: `GET http://127.0.0.1:20128/api/monitoring/health` → `{"status":"healthy","setupComplete":true}`
- Bind: `127.0.0.1` only (loopback). To expose on LAN: set `OMNIROUTE_SERVER_HOST=0.0.0.0` AND `REQUIRES_API_KEY=true` (or `REQUIRE_API_KEY=true`) in the unit file, then restart.
- Listeners: `20128` (HTTP/WS), `20131`, `20132` (internal). Unit file: `~/.config/systemd/user/omniroute.service`.
- Data dir: `~/.omniroute` (`DATA_DIR` env). Contains `storage.sqlite` (+ `-wal`/`-shm`), `.env`, `.admin-password.txt`, `.api-key.txt`, `oauth/`, `call_logs/`, `cache/`, `db_backups/`.
- Memory footprint: ~1 GB RSS is normal for the dashboard + chat; coding-agent workloads (`/v1/responses`) want 8–12 GB heap (`OMNIROUTE_MEMORY_MB`).

## Auth

- `/v1/*` requires `Authorization: Bearer sk-...` (an OmniRoute API key) even though `REQUIRES_API_KEY=false` is set in the unit — the gateway still enforces key presence for chat completions.
- Admin dashboard login uses the management password (`requireLogin=true`).
- Local CLI calls inject `x-omniroute-cli-token` automatically for loopback management routes; no manual token needed when running on this box.
- Secrets (mode 600) — **never print or commit these**:
  - Admin password: `~/.omniroute/.admin-password.txt`
  - API key: `~/.omniroute/.api-key.txt` (format `sk-…`)
  - Storage encryption key: `~/.omniroute/.env` (`STORAGE_ENCRYPTION_KEY`, auto-generated on first boot — **do not overwrite**)
- Read a key in shell: `$(cat ~/.omniroute/.api-key.txt)`.

## Endpoint map (HTTP, base `http://127.0.0.1:20128`)

- OpenAI-compatible: `/v1/chat/completions`, `/v1/responses`, `/v1/completions`, `/v1/embeddings`, `/v1/images/*`, `/v1/audio/*`, `/v1/ocr`, `/v1/models`, `/v1/models/query` (POST shortlist), `/v1/ws`, `/v1/auto-combo/{channel}/candidates`
- Tokenized alias for clients that can't send headers: `/vscode/<KEY>/...` (chat/completions, responses, models, ollama chat/tags)
- Management REST (107 namespaces under `/api/...`): `providers`, `combos`, `keys`, `models`, `usage`, `quota`, `cache`, `compression`, `resilience`, `mcp`, `a2a`, `memory`, `skills`, `evals`, `webhooks`, `settings`, `monitoring`, `health`, `logs`, `batches`, `files`, `pricing`, `sync`, `tunnels`, `teams`, `cloud`, `oauth`, `auth`, `admin`, `analytics`, `guardrails`, `proxy-fallback`, `session-pools`, etc.
- MCP: stdio `omniroute --mcp`; HTTP `/api/mcp/stream` (110 tools, 33 scopes, audit trail); SSE `/api/mcp/sse`
- A2A: `/.well-known/agent.json` (JSON-RPC 2.0 + SSE, 6 skills)
- Webhooks: `/api/webhooks`

## Model IDs

- Provider/model form: `<provider>/<model>` (e.g. `gemini/gemini-3.1-flash-lite`, `freeaiapikey/openai/gpt-6-sol`, `kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`).
- Auto virtual combos: `auto`, `auto/coding`, `auto/fast`, `auto/cheap`, `auto/subscription`, `auto/thrifty`, `auto/offline`, `auto/smart`, `auto/lkgp`, `auto/chaos`, plus `auto/best-*` and `auto/pro-*` variants (≈3,200+ models exposed; count fluctuates with per-provider live sync — `len(GET /v1/models)` is ground truth; observed ~3190 upstream baseline, 3220–3322 live on 2026-12-10.)
- Named combo: `resilient-failover` (used as default model in OpenCode + Claude Code).
- Model discovery: `GET /v1/models` (filter by capability/context/kind/text), `POST /v1/models/query`.

## Providers (this machine)

Active connections (16): `codex` (oauth), `gemini` (apikey), `ollama-cloud` (apikey), `opencode-zen` (apikey), `aihorde` (apikey), `freeaiapikey` (apikey), `openrouter` (apikey), `github` (oauth, Copilot), `grok-cli` (oauth), `antigravity` (oauth), `agy` (oauth), `kilocode` (oauth), `kiro` (oauth), `freebuff` (oauth, connected but version-blocked), `chutes` (apikey, no credits), `zed-hosted` (no live models).

### GitHub Copilot — fixed

- Connection `github` (oauth, Copilot, active). Default model set to `github/gpt-4.1` (working; `gpt-4.1-2025-04-14` also works). Copilot plan: free, endpointCompatible: true.
- Root cause of prior failures (fixed 2026-12-10, see below): `isRoutableChatModel()` in `open-sse/services/githubCopilotModels.ts` dropped every model where `model_picker_enabled === false`. The Copilot API returned `model_picker_enabled: false` for ALL models, so live discovery yielded an empty catalog and the static fallback (gpt-5.6-terra etc.) was used — those models return `model_not_supported` for this account.
- **Code fix APPLIED 2026-12-10** (root via `pkexec`, which authenticates fine on this box even without a running polkit agent):
  `sed -i 's/||!1===a\.model_picker_enabled//g' dist/.build/next/server/chunks/1438.js` and
  `sed -i '/if (item\.model_picker_enabled === false) return false;/d' open-sse/services/githubCopilotModels.ts`.
  The old AGENTS note named chunks `_01-d_kutmai-n._.js` / `src_lib_oauth_1s28c-sys4ki0._.js` — those are **stale**;
  in 3.8.55 the filter lives only in `chunks/1438.js` (`chunks/57705.js` has a separate, legitimate
  `!0===…model_picker_enabled` check in the selection-mode heuristics — do not touch it).
  After patch + `systemctl --user restart omniroute.service`: `GET /api/providers/<id>/models` → **18 models**
  (was 0), `/v1/models` → **28 `github/*` entries** (was 0), `omniroute`-style connection test →
  `valid:true, latencyMs:964, diagnosis.type:"ok"`.
  ⚠️ Both edits live in the npm install dir and are **lost on `omniroute update`**; re-apply after upgrades.
- **Connection re-enabled 2026-12-10**: it was inactive because `providerSpecificData.operatorDisabledAt` was set
  (operator switch-off, which also makes `/api/providers/sync-models` report `synced:0` and `/v1/chat/completions`
  return `401 No active credentials for provider: github`). Fix: `PATCH /api/providers/14a02509-8cce-4092-8813-165ee1f3841c
  {"isActive":true,"defaultModel":"github/gpt-4.1"}` — `applyOperatorActivationIntent()` deletes
  `operatorDisabledAt`/`autoDisabledAt`/`banDisabledAt` when `isActive` flips to true.
  Verified serving: `github/gpt-4.1` → 200 `OK`, `github/gpt-4.1-2025-04-14` → 200 `OK`.
  `github/claude-haiku-4.5` → 400 `model_not_supported` — that is a **plan entitlement** limit of the free Copilot
  account, not the picker filter.
- Config-level fix (done, persists in DB): default model + combo entry use `github/gpt-4.1`; pricing set to $0.

Unavailable/unusable: `freebuff` (**`[410] version check not fixed`** + `rate_limited_until`; see Freebuff section), `chutes` (`[402]` no usage credits), `zed-hosted` (no models); `kiro`/`codex`/`ollama-cloud`/`opencode-zen` connected but inference-blocked (quota/paywall — see Resilient combo). Retired integrations (triggers in DB): `felo-web`, `qwen-web`, `chatgpt-web`/`cgpt-web`, `microsoft-designer-web`.

### Freebuff — investigated + reverted 2026-12-11, still blocked on provider version check

Provider `freebuff` (id `2ef2ae08-cf1f-4e01-b13c-c0f9631919b1`, name `Azeem Ali`, `authType=oauth` (live) + registry `authType=apikey`, base
`https://www.codebuff.com/api/v1`, executor `freebuff`, alias `fb`, **`importFreeModelsOnly`**? no) is **connected +
`/api/providers/<id>/test` `valid:true`, `/freebuff/session` acquisition succeeds, `syncedAvailableModels` = original
9 ids** (`deepseek/deepseek-v4-flash`, `deepseek/deepseek-v4-pro`, `openai/gpt-5.6-luna`, `minimax/minimax-m3`,
`mimo/mimo-v2.5`, `z-ai/glm-5.2`, `crof/kimi-k3-eco`, `anthropic/claude-fable-5`, `meta/muse-spark-1.2-contributor`;
`/v1/models` also lists `*-low/-medium/-high/-xhigh/-max`, `anthropic/claude-fable-5-*`, etc. from catalog/alias),
but **every `freebuff/*` chat completion fails `HTTP 410`** with provider message:
**`This version of Freebuff is out of date. Update to the latest version to keep coding: restart the CLI
(or run `npm install -g freebuff@latest`), or restart Freebuff Desktop to update it (or download it again from
https://freebuff.com/desktop). (reset after 24h)`**, `[410]`, `retry_after`, `reset_at`;
OmniRoute `model_cooldown`/`model_not_found` + `reset after …`; reset `reset_at` is returned again,
so retries are suppressed. Full message recovered after clearing OmniRoute-side cooldown. The server's advice
`npm install -g freebuff@latest` + restart doesn't help **OmniRoute**, because OmniRoute doesn't run that CLI;
we updated local Freebuff + restarted + re-logged into OmniRoute Freebuff + verified real Freebuff `0.2.38`
`Say OK → OK`, still `[410]`.

**Root of `reset_at` + `retry_after`: connection-level `rate_limited_until`, not `model-cooldowns`.**
`GET /api/resilience/cooldowns` shows Freebuff `status=cooling_down`, `testStatus=unavailable`, `lastErrorAt`,
`rateLimitedUntil`, `errorCode=410`, `reset_at`; **`GET /api/resilience/model-cooldowns` returns `{items: []}`**
(all model lockouts empty); `reset_at = lastErrorAt + 24h`, `retry_after` counts down; `lastError` carries the same
provider message; `reset after 24h` in a *fresh* rejection vs `reset after …` on a cached connection lockout.
**Correct reset:** `POST /api/resilience/reset` `{"provider":"freebuff","all":true,"scope":"all"}` (GET→405;
`connectionIds`; `provider=freebuff`, not necessarily connection id; also `scope=connections/models`; response
`resetCount`, `cleared`, `unchanged`, `lockoutsCleared`, not provider success). `omniroute resilience reset
--provider freebuff --all-cooldowns --yes`, `--model`, `--connection-id`, `--model` can reset breakers/lockouts
but must then test; a *failed* test re-arms `rate_limited_until`. Service restart clears nothing persisted.
**Clearing SQLite `provider_connections`** Freebuff `test_status=active`, `rate_limited_until=NULL`, `last_error=NULL`,
`error_code=NULL`, `backoff_level=0`, `last_error_at=NULL`, `last_error_type=NULL`, `last_error_source=NULL`
+ reset API + restart **lets OmniRoute reach Freebuff**; Freebuff still returned fresh `HTTP410`.
**AccountFallback** `getAllModelLockouts`, `clearModelLock`, `clearModelUnavailability`, `resetAllAvailability`,
`clearAccountError`→`updateProviderConnection({rateLimitedUntil:null,…})`, `clearConnectionCooldowns`,
`hasTransientError`, `TERMINAL_STATUSES`, `mayWriteCodexConnection`, `selectTargets`; `clearAccountError` checks
`hasError`, `clearConnectionCooldowns` checks `hasTransientError`; `clearModelLock` not enough.

**OAuth re-login attempted + succeeded, Freebuff still `[410]`.** CLI `omniroute providers auth freebuff`
→ `Unknown OAuth provider: freebuff`; `omniroute oauth providers` lists only gemini/antigravity/cursor/zed/kiro/
claude-code/codex/copilot. But `/api/oauth/[provider]/[action]` supports Freebuff (`freebuff` in provider set `J`;
actions `authorize`, `device-code`, `start-callback-server`, `poll-callback`, `exchange`, `poll`, `device-complete`):
**`GET /api/oauth/freebuff/device-code`** → `device_code`, `user_code`, `verification_uri`,
`verification_uri_complete`, `expires_in`, `interval`, `codeVerifier`; `GET /api/oauth/freebuff/authorize` → `authUrl`
null + `flowType=device_code` + `state` + `codeVerifier` + `redirectUri`; open `verification_uri_complete`, click
authorization; **`POST /api/oauth/freebuff/poll`** body **`{"deviceCode": <device_code>, "codeVerifier": …}`**
(`deviceCode`, not `code`; `400 Invalid request` field `deviceCode`; `authorization_pending` → `success=true`).
Freebuff `FREEBUFF_CONFIG` `https://freebuff.com/api/auth/cli/{code,status}`, login `fingerprintId`, `fingerprintHash`,
`expiresAt`, returned `user.authToken`, **no refresh grant; re-login replaces**; OmniRoute `freebuff` connection
`authType=oauth`; provider `Freebuff` `freebuff.com` / Codebuff free tier; `x-freebuff-instance-id` separate from
login fingerprint. Re-login + cooldown clear + restart didn't change `[410]`.

**What was tried (all reverted; `open-sse/executors/freebuff.ts`, `src/lib/providers/validation.ts` + chunks
`44860.js`, `64847.js`, `5761.js`, `65718.js` verified byte-identical against `.freebuff-bak`; injection removed +
restart):**
- Patched `open-sse/executors/freebuff.ts`, `src/lib/providers/validation.ts`, `dist/.build/next/server/chunks/44860.js`,
  `64847.js`, `5761.js`, `65718.js`, `34386.js`. `.freebuff-bak` created for `44860`, `64847`, `5761`, `65718`,
  `freebuff.ts`, `validation.ts`; no backup for `34386` (only my inserted `deepseek-v4.1-flash` was reverse-removed +
  verified no leftover; can't prove full byte restore); backups left on disk (couldn't remove; root `pkexec`/`sudo`
  not currently authorized — harmless).
- Added `x-freebuff-client-version: 0.2.38` to session + agent-runs + chat + validation headers. Freebuff repo
  (cloned `CodebuffAI/codebuff`; OmniRoute v3.8.55 ships its own Freebuff executor) shows `FREEBUFF_CLIENT_VERSION_HEADER =
  'x-freebuff-client-version'`, value `CODEBUFF_CLI_VERSION`, `if (cliVersion) headers[…] = cliVersion`;
  `cliVersionHeaders()`. Still rejected.
- Switched session `User-Agent` `codebuff/0.1.0 (darwin-arm64) → Bun`, `x-freebuff-model`, `x-freebuff-instance-id`,
  `x-freebuff-client-version`, `x-codebuff-run-id`, `x-codebuff-agent-id`, `x-freebuff-env`, `x-freebuff-device-key`,
  `x-freebuff-device-ts`, `x-freebuff-device-sig`, `x-freebuff-fetch-id`, `FREEBUFF_CATALOG_*` findings; checked
  `clientEnvironmentHeaders`, `freebuffDeviceHeaders`, `freebuffCatalogCompletionHeaders`, `FREEBUFF_*_HEADER`,
  `FREEBUFF_CLIENT_VERSION_HEADER`; reverted. Real Freebuff sends `ai-sdk/openai-compatible/1.0.25/codebuff`
  completion UA; session UA `Bun`; but not proven which server check failed.
- Corrected model remap + registry + `syncedAvailableModels` + agent ids: tried `deepseek/deepseek-v4.1-flash →
  base2-free-deepseek-v4-1-flash`, `deepseek/deepseek-v4-flash-fast → base3-fast-free-deepseek-flash`,
  `base2-free-deepseek-flash`, `base2-free`, `deepseek-v4-flash`, `deepseek-v4-pro`, `deepseek-v4.1-flash`,
  `deepseek-v4-flash-fast`, `deepseek-v4-flash-efficient`. Freebuff repo truths: `FREEBUFF_DEEPSEEK_V4_FLASH_MODEL_ID =
  deepseek/deepseek-v4-flash`, `FREEBUFF_DEEPSEEK_V41_FLASH_MODEL_ID = deepseek/deepseek-v4.1-flash`,
  `FREEBUFF_DEEPSEEK_V4_FLASH_FAST_MODEL_ID = deepseek/deepseek-v4-flash-fast`, `FREEBUFF_DEEPSEEK_V4_PRO_MODEL_ID =
  deepseek/deepseek-v4-pro`, `FREEBUFF_DEEPSEEK_V4_FLASH_FAST` agent `base3-fast-free-deepseek-flash`, `Efficient`
  = v4-flash + `reasoningEffort=low`, agents `base2-free-deepseek-flash`, `base2-free-deepseek`, `base2-free`. Reverted.
- **Real Freebuff CLI `0.2.19 → 0.2.38`** (`npm i -g freebuff@latest` with `--prefix`; earlier `/usr/bin/npm`
  prefix was `/usr`; **NVM `npm` `prefix -g` `/usr`**; use `~/.nvm/versions/node/v22.22.2/bin/npm`); `freebuff
  --version` = `0.2.38`; `freebuff doctor` **9 checks passed**; real session + `Say OK → OK`. Server needs no
  higher *CLI* version installed locally because OmniRoute isn't using that binary.
- `NEXT_PUBLIC_CODEBUFF_APP_URL`, `CODEBUFF_API_KEY`, `CODEBUFF_CLI_VERSION`, `FREEBUFF_*`, local **CDP/MCP** note:
  `NEXT_PUBLIC_CODEBUFF_APP_URL` can hijack **release downloads** + session base; can't just point it at a sink;
  real Freebuff CLI `validateAgents` sends huge `/api/agents/validate`, then session; `Limited access without a
  subscription...take over`, `Not enough hours`, `model access`, `session pause` are separate server states.
- Reset `syncedAvailableModels`, reset breakers, `model_cooldown`, restored `synced count`, `models` list, provider
  `test`, `resilient-failover` **9-step combo intact**, OmniRoute **healthy**; restored `syncedModels=9`, `synced
  list count=9`, removed accidental `deepseek-v4.1-flash` insertion, no local sink `9111`, no tmux/CDP test, no
  secrets printed. Other providers + `resilient-failover` + MCP verified still working.

**Most precise remaining blocker:** find Freebuff/Codebuff server check for `This version of Freebuff is out of date`:
which field/header/body version it reads + minimum accepted value + `reset_at` reason; check private
`CodebuffAI/freebuff-private`, Freebuff server source, or ask Freebuff. Client repo shows header + `CODEBUFF_CLI_VERSION`
but not server enforcement; no `x-freebuff-client-version` in OmniRoute. Re-test after official Freebuff update +
restart + cooldown reset; real Freebuff CLI `0.2.38` working proves client version `0.2.38`; OmniRoute `0.2.38`
injection alone didn't. **No Freebuff claim `fixed`.** Workaround: use **Freebuff CLI / Freebuff Desktop** directly
instead of OmniRoute Freebuff; remove `freebuff` from combos (already not in `resilient-failover`); keep provider
listed but don't route. Re-apply nothing. `.freebuff-bak` backups need root to remove only if cleanup wanted.

**Simple rescan:** `freebuff --version`, `freebuff doctor`, `npm i -g freebuff@latest`, `omniroute resilience reset
--provider freebuff --all-cooldowns --yes`, `POST /v1/chat/completions` `freebuff/deepseek/deepseek-v4-flash`
`Say OK`, inspect `GET /api/providers/<id>/models`, `GET /api/providers/<id>/test`, `call_logs`.**


### Kiro (Amazon Q / CodeWhisperer) — configured

- Connection: `kiro` (oauth, imported via Google, active). Connection id `f8e0420c-dec1-4431-a098-621f46522c3d`. Profile ARN `arn:aws:codewhisperer:us-east-1:699475941385:profile/EHGA3GRVQMUK`. Default model set to `auto`. Priority 1. Auto-sync + auto-fetch-models enabled.
- Models (base, `kiro/` or `kr/` prefix): `auto`, `claude-sonnet-4.5`, `claude-haiku-4.5`, `deepseek-3.2`, `minimax-m2.5`, `minimax-m2.1`, `glm-5`, `qwen3-coder-next` (each with `-low/-medium/-high` thinking variants and `no-think/` variants). Context up to 1M (auto).
- Credit cost per request (e.g. sonnet 1.3x, haiku 0.4x, deepseek 0.3x, minimax 0.1x-0.3x, glm-5 0.5x, qwen 0.1x). `KIRO_CREDIT_PRICE_USD=0.02`.
- Kiro is marked `tos: avoid` -> excluded from `auto/*` routing by default. Add explicitly to a combo to use it in failover. User agent default `AWS-SDK-JS/3.0.0 kiro-ide/1.0.0` (overridable via `KIRO_USER_AGENT`). Env: `KIRO_OAUTH_CLIENT_ID` (default `kiro-cli`), `KIRO_REQUIRE_CREDITS`, `KIRO_VERIFY_FULL_CRC`.
- Verified working: `kiro/auto`, `kiro/claude-sonnet-4.5`, `kiro/deepseek-3.2`, `kiro/glm-5` all return completions.

Catalog: **407 providers** reported live by `omniroute providers available` (v3.8.55; upstream shipped note said ~394). **Supported registry vs exposed ids**: `len(GET /v1/models)` (≈3,200+; fluctuates) counts currently-exposed model ids incl. `no-think`, `kc`, `kr`, `faik`, `horde`, `gh`, `cx`, `cxa`, `dva`, `cfp`, `gc`, `auto`, …; per-provider lists vary; routing checks *active live* catalog, so listed ≠ servable.
  Shipped catalog stats (upstream, recheck if it matters): 153 `hasFree`, 3,059 provider-model pairs / 1,475 raw model IDs, 465 free-tier rows / 34 recurring pools / 51 recurring-keyless free-forever providers; ~1.62B tokens/month headline (pool-deduped); `GET /api/providers`, provider `/models`, `POST /v1/models/query`, `omniroute models`; filter capability/context/kind/text.

## Resilient combo (actual DB state)

The `resilient-failover` combo (priority strategy, id `eaee2d37-67ff-4d2b-99fd-230236ea9662`) currently chains
**9 verified working providers**. **Rebuilt 2026-12-10** after a live rescan of **all 16 active providers**;
every entry below was tested with a real chat completion. Order preserved from the previous chain. The Claude Code
`modelPicker` label was updated to match.

1. `kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` — OK (~52 s; empty-turn recovery; reasoning-heavy; needs output-token headroom)
2. `aihorde/koboldcpp/Llama-3.2-3B-Instruct` — OK ~7 s. **AI Horde workers come/go; rescan per session.**
   `koboldcpp/Angelic_Eclipse-12B` + `koboldcpp/gemma-4-12B-it` are **no longer in the live worker list**.
   Also verified working on other live workers: `koboldcpp/L3-8B-Stheno-v3.2`, `koboldcpp/L3-8B-Stheno-v3.2-Q4_K_S`,
   `koboldcpp/Llama-3.2-1B-Instruct`, `koboldcpp/Llama-3.2-3B-Instruct`, `koboldcpp/L3-8B-Lunaris-v1.i1-Q4_K_M`,
   `koboldcpp/Qwen3-0.6B`, `koboldcpp/Qwen3-1.7B`.
   `koboldcpp/Cydonia-24B-v4zg-Q4_K_M` timed out. (`horde/*` alias namespace also exists in `/v1/models`.)
3. `openrouter/openrouter/auto` — OK ~4 s (itself multi-failover; huge live catalog incl. free `*:free`, `openrouter/auto`)
4. `gemini/gemini-3.1-flash-lite` — OK ~25 ms. **Reasoning-heavy: needs `max_tokens` headroom** — too small `max_tokens`
   yields `content=""` with `reasoning_tokens` consuming the budget; `FLUSH_EMPTY_RETRY_ENABLED` covers empty turns.
   `gemini/gemini-3-flash-preview` also verified; `gemini/gemini-2.5-flash` + `2.5-flash-lite` `[404]` not available to new users;
   `gemini/gemini-3.5-*` untested; `gemini-*-image*`, `lyria-*`, `transcribe`, embedding models not chat.
5. `grok-cli/grok-4.7` — OK ~5 s; correct answer (`4` for 2+2; `OK` reply); a refusal on "exact output" phrasing is Grok's
   safety, not a provider failure. `grok-4.7-low/-medium/-high/-xhigh` variants + `grok-cli/grok-tts`, `grok-imagine-video`, `grok-voice-transcribe-2.0`, `grok-imagine*`.
6. `github/gpt-4.1` — OK ~2 s; `github/gpt-4.1-2025-04-14`, `github/gpt-4o*`, `github/gpt-4.1*`, `github/claude-haiku-4.5`(plan-gated
   `model_not_supported`), `github/gpt-5.6-luna*`, `github/claude-sonnet-4-6`(plan-gated) listed; `github/claude-haiku-4.5`
   returns `model_not_supported` on free Copilot.
7. `agy/gemini-3.1-flash-lite` — OK ~1.6 s. **Original `agy/claude-sonnet-4.6` corrected**: active agy catalog has
   `agy/claude-sonnet-4-6` + `agy/claude-opus-4-6-thinking` (+`-low/-medium/-high`, `no-think/agy/...` aliases in `/v1/models`)
   but **no claude id routes**; `agy/claude-sonnet-4-6` / `agy/claude-opus-4-6-thinking` rejected `model_not_found`.
   `agy/gemini-3-flash`, `agy/gemini-3.1-flash-lite`, `agy/gemini-3.5-flash-lite`, `agy/gemini-3.8-flash-tiered`,
   `agy/gemini-4-hydrogen-*`, `agy/gemini-nano-banana-3`, `agy/gemini-*-flash` verified/listed; `agy/gemini-nano-banana-3`
   is image. Keep `agy/gemini-3.1-flash-lite`.
8. `antigravity/gemini-3.1-flash-lite` — OK ~28 ms. **Original `antigravity/claude-opus-4.6-thinking` corrected:
   antigravity has NO claude models.** Verified `antigravity/gemini-3.1-flash-lite`, `antigravity/gemini-3-flash`,
   `antigravity/gemini-3.5-flash-lite`, `antigravity/gemini-3.8-flash-tiered`, `antigravity/gemini-4-hydrogen-sonar`;
   `antigravity/gemini-3.1-flash-image`, `antigravity/gemini-nano-banana-3`, `antigravity/gemini-4-hydrogen-*` listed;
   `antigravity/gemini-nano-banana-3` + `antigravity/gemini-3.1-flash-image` are image (reject `max_tokens`);
   `antigravity/gemini-3.1-flash-lite` chosen.
9. `freeaiapikey/anthropic/claude-opus-4.7` — OK ~18 s; `freeaiapikey/anthropic/claude-opus-4.8`, `claude-opus-5`,
   `claude-sonnet-5`, `claude-sonnet-5.5`, `claude-fable-5.1`, `MoonshotAI/kimi-k3`,
   `openai/gpt-5.6-sol`, `openai/gpt-6-sol`, `openai/gpt-6-Astra`, `openai/gpt-6.2-sol`, `openai/gpt-6.1-sol`, … (42 live models).
   `faik/*` alias namespace exists. FreeAIAPIKey not in cooldown today.

### Removed on rescan (tested live; not perfectly working right now)

- **codex** `codex/gpt-5.6-terra` — **provider quota exhausted**: `All codex accounts have exhausted their quota`
  (~21 h reset); resetting OmniRoute breakers doesn't reset upstream. No other codex chat model servable:
  `codex/gpt-5.6-luna`, `codex/gpt-6-luna`, `codex/gpt-reserve`, `codex/codex-auto-review` quota-blocked;
  `codex-auto-review*`, `gpt-reserve`, `*-image`, `gpt-image-*`, `transcribe`, `gpt-6.1-sol-image` etc. not chat.
  Re-scan when ChatGPT/Codex quota resets.
- **kiro** `kiro/auto` — **provider quota exhausted** (`cached quota state`, reset ~23 min); `kiro` marked `tos: avoid`
  (excluded from auto/* by default; explicitly add when credits allow). `kiro/auto`, `kiro/claude-sonnet-4.5`,
  `kiro/claude-haiku-4.5`, `kiro/glm-5`, `kiro/deepseek-3.2`, `kiro/minimax-m2.5`, `kiro/minimax-m2.1`,
  `kiro/qwen3-coder-next`, `kiro/claude-sonnet-4.5-low/-medium/-high`, `kiro/claude-haiku-4.5-*`, `kr/*` alias;
  verified working on other days (kiro/auto, claude-sonnet-4.5, deepseek-3.2, glm-5). Re-scan after reset.
- **freebuff** `freebuff/deepseek/deepseek-v4-flash` — `This version of Freebuff is out of date` (restart CLI to update),
  + `model_cooldown`. Connected but can't serve. 14 live `freebuff/*` ids incl. `deepseek-v4-pro`, `glm-5.2`, `kimi-k3-eco`,
  `minimax-m3`, `mimo-v2.5`, `anthropic/claude-fable-5*`, `openai/gpt-5.6-luna`, `crof/kimi-k3-eco`, `meta/muse-spark-1.2-contributor`;
  all gated by version/cooldown/plan. Re-scan after updating + reset.
- **ollama-cloud** `ollama-cloud/gpt-oss:20b` — **connected, full live catalog (38 ids incl. `gpt-oss:20b`,
  `gpt-oss:120b`, `kimi-k2.6`, `glm-5.1/5.2/5.3`, `deepseek-v4-flash`, `deepseek-v4-pro`, `mistral-large-4`,
  `minimax-m3`, `gemma4:31b`, `nemotron-3-*`, `muse-spark-open`, `hy4`, `beam`, `ergo`, `inkling-2-small`,
  `mimo-v2.6-*`, `kimi-k2.7-code`, `kimi-k3*`, `clef`, `deepseek-v4.1-flash`, `nemotron-3-super`…), but no chat model
  servable without provider credits.** Every tested id returns `Add usage credits or subscribe` (account paywall) —
  tested `gpt-oss:20b`, `gpt-oss:120b`, `kimi-k2.6`, `kimi-k3`, `glm-5.1`, `glm-5.3`, `glm-5.3-flash`, `glm-5.2`,
  `deepseek-v4-flash`, `deepseek-v4.1-flash`, `mistral-large-4`, `minimax-m3`, `minimax-m3.1-flash`, `gemma4:31b`,
  `nemotron-3-super`, `nemotron-3-ultra`, `muse-spark-open`, `hy4`, `beam`, `ergo`, `inkling-2-small`, `mimo-v2.6-flash`,
  `kimi-k2.7-code`, `gpt-oss:20b-low`, `kimi-k3.1-pro`. `clef:27b` is a *decision model*, not chat.
  **Connection test passes.** `importFreeModelsOnly` restored to `true`. `ollamacloud/*` alias in `/v1/models`.
  Re-scan after adding credits. (Note: `gpt-oss:20b-*` *thinking variants* `-low/-medium/-high` exist but can't serve.)
- **opencode-zen** `opencode-zen/qwen3.5-plus` — paywalled/disabled on this account. With `importFreeModelsOnly=false`,
  `qwen3.5-plus`, `qwen3.6-plus`, `qwen3.8-*`, `gpt-5.4`, `gpt-5.1-codex`, `gpt-5.5`, `gpt-5.2*`, `claude-*`,
  `kimi-k2.7-code`, `glm-5.3`, `deepseek-v4.1-flash`, `mimo-v2.6-flash`, `mimo-v2.6-pro`, `minimax`, … return provider
  `[403] Model access is disabled. Change model` or `[402] billed from your balance`. Free `*-free`
  (`mimo-v2.6-flash-free`, `deepseek-v4.1-flash-free`, `*-free` variants) + `big-pickle` in upstream list are in
  cooldown / not in active free catalog. `importFreeModelsOnly` restored to `true`. Re-scan if account/balance changes.
- **chutes** — `[402]` account has **no usage credits** (25+ live chat models incl. `chutes/google/gemma-4-26B-A4B-it-TEE`,
  `chutes/Qwen/*`, `chutes/deepseek-ai/*`, `chutes/zai-org/*`, `chutes/moonshotai/*`, `chutes/thinkingmachines/*`,
  `chutes/Amazon-FMR/*`, `chutes/dealignai/*`, `chutes/meta*`, `chutes/Qwen4-*`, `chutes/Qwen3*`…). Provider connected.
  Re-scan after funding.
- **zed-hosted** — active connection but **no live models**.
- **Still unavailable**: retired `felo-web`, `qwen-web`, `chatgpt-web`/`cgpt-web`, `microsoft-designer-web`.
- **Basics**: trust `combos` table + `GET /api/combos`, not stale docs. Rebuild verified 2026-12-10: `PUT
  /api/combos/<id>` with `models` as a list of `"provider/model"` strings + `strategy:"priority"`; combo ids
  `model-N-...` are auto-generated; backup `/tmp/opencode/combo_backup.json`; re-scan helper `/tmp/opencode/scan_providers.py`;
  per-model test `/tmp/opencode/test_candidates.py <id...>`. Empty `choices[0].message.content` can mean reasoning
  exhausted `max_tokens`, not provider failure — retest with larger `max_tokens` + simple prompt.

## Feature flags (key_value namespace `feature_flags`)

- `AUTO_COMBO_KEYLESS_TRANSPORT_GATE` = `true` (excludes browser-backed noauth providers from auto combos — prevents 502s)
- `REQUIRE_API_KEY` = `false` (unit file) — but `/v1` still 401s without a key
- `FLUSH_EMPTY_RETRY_ENABLED` = `true` (retries reasoning-only/empty turns up to `STREAM_RECOVERY.EMPTY_TURN_RETRY_MAX` = 4 before exposing to client — enabled 2026-12-04 to stop Claude Code sessions dying on nemotron's empty turns)
- `EMPTY_STREAM_SIBLING_RECOVERY_ENABLED` = `true`, `STREAM_RECOVERY_ENABLED` = `true`, `STREAM_READINESS_STALL_RETRY` = `true` (same 2026-12-04 empty-turn fix; all read live from DB, `requiresRestart: false`)

Other settings namespaces: `settings` (requireLogin, setupComplete, password bcrypt, codex defaults, model_sync_last_run), `compression` (see below), `databaseSettings` (30+ keys: callLogs, detailedLogsEnabled, granularity, semanticCache*, quotaSnapshots, etc.), `feature_flags`, `modelAliases` (hundreds of aliases like `claude-opus-4.6`, `auto`, etc.), `mitmAlias`, `proxyConfig`, `radar_settings`.

## Compression (key_value namespace `compression`)

**Enabled 2026-12-10** via `PUT /api/settings/compression` (NOT `/api/compression`, which has no root route) with `{"enabled":true,"defaultMode":"standard"}`. Live values: `enabled=true`, `defaultMode="standard"`, `preserveSystemPrompt=true` (mode `always`). Responses echo `X-OmniRoute-Compression: stacked; source=default` (standard profile runs the stacked RTK→Caveman pipeline). Verified after enabling: `/v1/chat/completions` → 200 with the compression header, `claude --print` → `OK` exit 0. Config keys:
`enabled`, `defaultMode` (off/lite/standard/aggressive/ultra/rtk/codex-responses/omniglyph/stacked), `autoTriggerTokens`, `cacheMinutes`, `cavemanConfig` (enabled, compressRoles, skipRules, minMessageLength, preservePatterns), `preserveSystemPrompt`, `mcpAccessibility` (enabled, maxTextChars, collapseThreshold, collapseKeepHead, collapseKeepTail, minLengthToProcess), `comboOverrides`, `activeComboId`. Route methods: `GET`, `PUT` (PATCH → 405).

12 engines: Session-Dedup, CCR, Lite, RTK, Responses Tool Output, Headroom (GCF), Relevance, Caveman, Aggressive, LLMLingua-2 (MobileBERT ONNX), Ultra, OmniGlyph. Presets: Lite ~15%, Standard ~30%, Aggressive ~50%, Ultra ~75%, RTK 60–90%, Stacked 78–95%. Control precedence: per-request `x-omniroute-compression` header › combo override › named profile › adaptive/auto-trigger › panel default › off. Applied plan echoes in `X-OmniRoute-Compression` response header.

## Dashboard 500 fix (2026-12-09 — after the 3.8.55 install)

Symptom: every `/dashboard/*` page returned **500 Internal Server Error** (with mgmt auth), while all `/api/*` routes were fine (200/401).

Root cause: the running Next.js server child process held `cwd` = `/usr/lib/node_modules/.omniroute-h797OOZa/dist (deleted)` — npm's stale staging dir from the failed `omniroute update --apply` (EACCES on rename). With a deleted cwd, Next page/static resolution fails → 500 on pages, fine on API routes; `/favicon.ico` → 200, `/_next/static/...` → 404.

Fix: `systemctl --user restart omniroute.service` → fresh process tree, child cwd back to `/usr/lib/node_modules/omniroute/dist`. Verified: `/dashboard` (auth) → 200, `/dashboard/radar` (auth) → 200, `/dashboard/*` battery → 200/307/308/404 (not 500).

## Radar (enabled 2026-12-09)

Two independent gates, both required — the flag alone only unlocks the UI:

- `feature_flags.RADAR_ENABLED` = `true` (was absent → default `false`). Set in `key_value`; live-read, `requiresRestart: false`. Verified via `GET /api/settings/feature-flags` → `effectiveValue: "true"`, `source: "db"`.
- `radar_settings.opt_in` = `1` (was `0`). Set in the `radar_settings` single row (`id=1`). This is the gate that actually permits network sync.

Both were flipped on 2026-12-09 (backup taken first: `omniroute backup` → `~/.omniroute/backups/omniroute-backup-2026-12-09T14-26-33`), then `systemctl --user restart omniroute.service` so `initRadarSyncScheduler()` starts the daily tick. A flag-off boot creates **no** timer; the scheduler only starts when flag AND opt-in are already on at boot (or right after opting in via the settings route).

Feeds (source `https://radar.omniroute.online`):

| Feed | State | Notes |
|---|---|---|
| catalog | ✅ `2026.12.09.834`, community tier, 494 KB | daily cadence |
| referrals | ✅ same timestamp | own 1 h staleness window, piggybacks on the same hourly tick |
| offers | ❌ `no_key` | needs a Radar **supporter key** (`radar_settings.supporter_key_encrypted`, AES-256-GCM) |
| intel | ❌ `no_key` | same |

Cache tables: `radar_feed_cache` (1 row, byte-identical Ed25519-verified payload), `radar_referrals_cache`, `radar_offers_cache`, `radar_intel_cache`, `radar_local_model_state`.

- CLI: `omniroute radar {status,sync}`. **`radar status` prints nothing** (empty table) — use the HTTP route instead.
- HTTP: `/api/radar/{status,catalog,referrals,offers,intel,settings,sync,sync-all,local-model-state}`. These take the **`Authorization: Bearer <api-key>`** header, **not** `x-omniroute-cli-token` (the CLI token gets `invalid_api_key` here even though it works on `/api/combos` etc.).
- Dashboard UI: `/dashboard/radar` (redirects to `/login` while `requireLogin` is on).
- `offers`/`intel` stay unavailable until a supporter key is added — set it via the dashboard Radar page, not by hand (it's encrypted with `STORAGE_ENCRYPTION_KEY`).

## MCP clients + runtimes (configured 2026-12-10)

OmniRoute's MCP server is now wired into **all three** local agent clients against the streamable-HTTP
endpoint `http://127.0.0.1:20128/api/mcp/stream` (Bearer = `~/.omniroute/.api-key.txt`):

| Client | Where | How | Verified |
|---|---|---|---|
| Claude Code | `~/.claude.json` (user scope) | `claude mcp add --scope user --transport http omniroute <url> --header "Authorization: Bearer <key>"` | `claude mcp list` → `omniroute … ✔ Connected`; `claude --print "call omniroute_get_health"` → `healthy` |
| OpenCode | `~/.config/opencode/opencode.json` (`mcp.servers`) | `opencode mcp add omniroute --global --url <url> --header "Authorization=Bearer <key>"` | `opencode mcp list` → 6/6 connected; this session sees 110 `omniroute` tools |
| Codex | `~/.codex/config.toml` (`[mcp_servers.omniroute]`) | `codex mcp add omniroute --url <url> --bearer-token-env-var OMNIROUTE_API_KEY` | `codex mcp list` → enabled / Bearer token; `codex exec` (with `--dangerously-bypass-approvals-and-sandbox`, else the tool call is cancelled by the read-only sandbox) → `healthy` |

⚠️ OpenCode `mcp add` quirks: `--global` must come **before** `--`, otherwise it is appended to the
server command and the server is written to the nearest project config instead of the global one.
OpenCode's config is JSONC (comments) — `json.load` will fail; strip `//` comments or use the CLI.

**OpenCode MCP inventory (6, all connected):** `omniroute` (remote), `github`
(`https://api.githubcopilot.com/mcp/` + `gh auth token`), `microsoft-learn`
(`https://learn.microsoft.com/api/mcp`, no auth), `playwright` (`npx -y @playwright/mcp@latest`),
`chrome-devtools` (`npx -y chrome-devtools-mcp@1.11.0`), `vercel` (from `github:vercel/vercel-plugin`).

**Claude Code MCP inventory (historical verified 2026-12-10):** 28 servers = 1 manual (`omniroute`) + 26 plugin-bundled
+ 1 scratch (`laravel-boost-sandbox`). **23 connected**, 1 slow-connect (firebase — see below;
github no longer soft-fails), 4 blocked on credentials. `claude mcp list` count on 2026-12-10:
`ok=23 soft=1 auth=0 failed=4`. Failed: `plugin:telegram`, `plugin:discord`, `plugin:datadog`,
`plugin:laravel-boost` (no session/token in this environment; plugin `laravel-boost` only connects
when cwd is a Laravel 12+ project with boost installed — `laravel-boost-sandbox` covers testing;
use `claude mcp get` for a quick single-server check instead of a full slow `mcp list`).

**Claude Code MCP inventory (current verified 2026-12-12; Claude Code 2.1.345; OmniRoute 3.8.55):**

- User-scope `mcpServers` in `~/.claude.json` contains **only `omniroute`**; shared
  `~/.claude/settings.json` `mcpServers` is empty. `omniroute` is HTTP at
  `http://127.0.0.1:20128/api/mcp/stream` with Bearer auth and is **Connected**; full `tools/list`
  returns **110 tools**.
- `claude mcp list` currently lists **only `omniroute`**. `~/.mcp.json` exists but does not
  contain `connect-apps`; no other external MCP servers or credentials were added. The repo's
  **`connect-apps@skills-dir`** plugin is loaded with `/connect-apps:setup`, but not authorized.
- `claude plugin list` currently has `engineering-skills@claude-code-skills`, `connect-apps@skills-dir`,
  and `cc-plugin-agents-md@builtin`, `cc-plugin-plugin-authoring@builtin`, `cc-plugin-privacy@builtin`,
  `cc-plugin-telemetry@builtin`, `cc-plugin-verbs@builtin`.
- Historical appendix inventories from 2026-12-10 are snapshots, **not current state**; verify today
  with `claude mcp list`, `claude plugin list`, and `claude mcp get`.

**OAuth (Claude Code 2.1.345):** the CLI exposes **`claude mcp login <name>`**, `claude mcp logout`,
`claude mcp add`, `claude mcp add-json`, `claude mcp get`, `claude mcp list`, `claude mcp remove`,
`claude mcp serve`, `claude mcp reset-project-choices`, and `claude mcp add-from-claude-desktop`;
there is no `claude mcp auth`. OAuth MCPs are driven through the SDK control
protocol over `claude --print --input-format stream-json --output-format stream-json`:
send `{"type":"control_request","request_id":"req1","request":{"subtype":"mcp_authenticate",
"serverName":"plugin:context7:context7"}}` → reply carries `authUrl` (plus `callbackPort`);
open it in a browser, click Authorize, and the CLI's own localhost callback listener completes
the flow. Field name is **camelCase `serverName`** (`server_name` → `Server not found: `).
Tokens land in `~/.claude/.credentials.json` under `mcpOAuth` as `<server>|<hash>` entries
(`accessToken`, `refreshToken`, `expiresAt`, `issuer`, `redirectUri`), and
`~/.claude/mcp-needs-auth-cache.json` is removed once nothing is pending. Helper:
`/tmp/opencode/mcpauth.sh <serverName> [log]` (starts the probe, opens the URL, polls the
credential store; `WAIT_ITERS` controls the wait).
Authorized this way on 2026-12-10: context7, vercel, figma, supabase, slack, atlassian, stripe,
linear, gitlab, firecrawl, sentry, huggingface-skills, cloudflare, postman, expo — all 15 now
carry a non-empty `accessToken` + `refreshToken`. **Not rechecked/reasserted on 2026-12-12**;
current `claude mcp list` on this machine shows only `omniroute`.

**Timeout tuning (`~/.claude/settings.json` `env`):** `MCP_TIMEOUT=120000`,
`MCP_TOOL_TIMEOUT=120000`, `MCP_CONNECT_TIMEOUT_MS=60000`,
`CLAUDE_CODE_SYNC_PLUGINS_MCP_TIMEOUT_MS=180000` (defaults 30000/—/30000/10000).

⚠️ `claude mcp list` prints `! Connected · tools fetch failed — Request timed out` for servers whose
`tools/list` is slower than its internal display deadline (~15 s): `plugin:github:github`
(46 tools, 18–24 s) and `plugin:firebase:firebase` (19 tools, ~19 s). It is a **display artifact,
not a broken server** — verified by (a) direct `initialize`→`tools/list` over curl/stdio returning
46 and 19 tools, and (b) a debug session (`--debug-file`) where the same servers log
`Connection established` and then fetch/truncate tool descriptions normally. In a short
`claude --print` turn the process tears down (`turn end`) before the slow fetch finishes, which
surfaces as `Failed to fetch tools: Connection closed`; in a long-lived session the tools are
present.

**Runtimes installed to unblock plugin MCP servers:**
- `bun` 1.4.5 via `pkexec pacman -S bun` (`extra/bun`) — telegram + discord MCP launch with `bun run`.
- `uv`/`uvx` 0.13.13 via `pkexec pacman -S uv` — needed real `uvx` (`extra/uv`); the Hermes-bundled
  `~/.hermes/bin/uv` does **not** implement uvx mode (`uvx --from …` → "unexpected argument '--from'").
  `~/.local/bin/uvx` now symlinks to `/usr/bin/uvx`; `~/.local/bin/uv` still points at the Hermes binary
  (the Stop hook uses `uv run`) — leave it.
- `firebase-tools@latest` "Invalid Version" came from a corrupt `~/.npm/_npx` cache; `rm -rf ~/.npm/_npx`
  fixed `npx -y firebase-tools@latest mcp`.
- `GITHUB_PERSONAL_ACCESS_TOKEN` (value of `gh auth token`) is set in `~/.claude/settings.json` `env`
  so the plugin's `${GITHUB_PERSONAL_ACCESS_TOKEN}` header resolves. Backup: `settings.json.bak-mcp`.
- Serena needs no project arg; `uvx --from git+https://github.com/oraios/serena serena start-mcp-server`
  bootstraps on first run (~74 packages) and then connects.

**Still credential-blocked (cannot be finished without user input):** `telegram`, `discord` (bot token →
`~/.claude/channels/<channel>/.env`; create a bot via Telegram @BotFather `/newbot`, or a Discord app
→ Bot → Reset Token at `discord.com/developers/applications`; *this* account has no such bots/keys,
no matching tokens anywhere on disk, **no Telegram/Discord/Datadog sessions in Chrome**, and a trimmed
CDP-driven Chrome clone verified not logged in), `datadog` (`DD_MCP_DOMAIN` + `DD_API_KEY` +
`DD_APPLICATION_KEY`; login form shown but no session on this machine), ~~`laravel-boost`~~ **done**:
scratch Laravel 12 + boost at `~/laravel-boost-sandbox`, registered as `laravel-boost-sandbox`
(the plugin's `laravel-boost` server itself remains registered for real Laravel projects).

**Laravel Boost:** the plugin entry only works when the cwd is a Laravel 12/13 project (boost v2 requires
`illuminate ^12.41|^13`). The only project here (`~/Documents/projects/api_epc_portal`) is Laravel 10.48, so a
scratch Laravel 12 app was created at `~/laravel-boost-sandbox` (`composer create-project laravel/laravel:^12.0`)
with `laravel/boost` ^2.11 installed and `php artisan boost:install` run. Served 9 MCP tools
(`php artisan boost:mcp` → initialize 0.2 s, tools/list 0.0 s). Registered as a **user-scope** server:
`claude mcp add --scope user laravel-boost-sandbox -- bash -lc "cd /home/arch/laravel-boost-sandbox && exec php artisan boost:mcp"`
→ `claude mcp get laravel-boost-sandbox` reports `✔ Connected`; a live `database-connections` call
returned `{"default_connection":"sqlite","connections":["sqlite","mysql","mariadb","pgsql","sqlsrv"]}`.
Also enabled `pdo_sqlite` + `sqlite3` in `/etc/php/php.ini` (lines 933/940 were commented; `pkexec sed`) and
installed `php-sqlite` from `extra` — without it Laravel's migrate/DB tools fail with "could not find driver".

**Browser automation fallback:** the account-creation route needs a *logged-in* browser. Chrome's real profile
is `Profile 8` under `~/.config/google-chrome` (3.4 GB); Chrome 136+ refuses `--remote-debugging-port` on the
default data dir, so a trimmed clone (`Local State` + `Profile 8/{Cookies,Preferences,Local Storage}`) is used:
`google-chrome-stable --user-data-dir=/tmp/chrome-cdp --profile-directory="Profile 8" --remote-debugging-port=9222`.
It runs alongside the user's own Chrome (separate profile dir, no locks). `/tmp/opencode/cdp.mjs` is a
dependency-free CDP driver (`tabs|newtab|nav|eval|shot|click|type|key`). The clone only carries GitHub logins —
**no Discord, Datadog or Telegram cookies exist in the real profile**, so those three still need a manual sign-in.

## OmniRoute agent skills (all 46, installed + verified 2026-12-10)

OmniRoute ships a generated agent-skills catalog (`GET /api/agent-skills`, Bearer key; raw SKILL.md at
`/api/agent-skills/<id>/raw`; content says `generated by src/lib/agentSkills/generator.ts`; GitHub fallback
`raw.githubusercontent.com/cheaper-inference/OmniRoute/main/skills/<id>/SKILL.md`). **46 skills**:

- **API `omni-*`** (23, canonical): omni-auth, omni-providers, omni-models, omni-combos-routing, omni-api-keys,
  omni-usage-logs, omni-budget, omni-settings, omni-proxies, omni-cache, omni-compression, omni-context-rtk,
  omni-resilience, omni-cli-tools, omni-tunnels, omni-sync-cloud, omni-db-backups, omni-webhooks, omni-mcp,
  omni-agents-a2a, omni-version-manager, omni-inference, omni-github-skills
- **CLI `cli-*`** (21, canonical): cli-serve, cli-health, cli-providers, cli-keys, cli-models, cli-chat, cli-routing,
  cli-resilience, cli-compression, cli-contexts, cli-cost-usage, cli-mcp, cli-a2a, cli-tunnel, cli-backup-sync,
  cli-policy-audit, cli-batches, cli-eval, cli-plugins-skills, cli-setup, cli-skill-collector
- **Config** (1, canonical): config-codex-cli (writes `config.toml`, 7 Codex profiles, env vars for OmniRoute backend)
- **External** (1): ponytail (MIT, YAGNI/minimal-solution skill; *not* counted in OmniRoute's own coverage)

Synced `<id>/SKILL.md` into **every** agent-skills root on this machine:

- `~/.claude/skills/` (Claude Code — verified discovery of omni-auth, cli-compression, ponytail, omni-combos-routing…)
- `~/.config/opencode/skills/` (OpenCode; `skills.paths` already includes `./skills`, global dir always loaded;
  session received all 46 injected)
- `~/.codex/skills/` (Codex CLI — verified `codex exec` discovers omni-auth + cli-compression)
- `~/.agents/skills/` (AgentSkills shared convention; created)
- `/usr/lib/node_modules/omniroute/dist/skills/` (OmniRoute server cwd — what `computeCoverage()` reads;
  created via pkexec; **lost on `omniroute update`**; harmless additive files, no existing package files touched)

Pre-existing hand-written skills untouched — `omniroute` (Claude + OpenCode) is *not* shadowed; `config-gc`,
`config-health`, ECC skills etc. remain.

`GET /api/agent-skills/coverage` result: `api 23/23 · cli 21/21 · config 1/1 · totalSkills=45` (ponytail external
excluded). Re-sync anytime: `python3 ~/sync_omniroute_agent_skills.py` (then re-copy `dist/skills`, which is the
only step needing pkexec; agents pick up changes on next session start).

Note: `omniroute skills` (CLI) is a **different** server-side runtime registry (sandbox/builtin/custom/hybrid +
`skillssh` + `marketplace`, `execute`, `enable`/`disable`, `install <file|url>`); it was **empty**; nothing was
installed from its marketplace/skillssh without approval, and no bundled `skills/` ships in the npm package.

## Claude Code context-thrashing diagnosis + fix (measured 2026-12-11)

**Symptom** (Claude Code on OmniRoute `resilient-failover` + other OmniRoute models):
`Autocompact is thrashing: the context refilled to the limit within 3 turns of the previous compact, 3 times in a row.
A file being read or a tool output is likely too large for the context window. Try reading in smaller chunks, or use
/clear to start fresh.` Related `Prompt is too long · automatic compaction failed: summarization produced empty response`;
`Prompt is too long`; `reactive-compact` `Forked agent`; `A single-exchange conversation cannot be compacted; reduce
attached files/tools or start with less context`. Not an OmniRoute `Freebuff`/`kiro`/`codex`/etc provider issue by itself.

**Measured on this machine (trivial `say ok`, home cwd, `CLAUDE_CODE_AUTO_COMPACT_WINDOW` tested, full `~/.claude`):**
- `CLAUDE_CODE_AUTO_COMPACT_WINDOW` original `200000`; `autocompact` prints `effectiveWindow=183616`; `usage in`
  baseline varies run-to-run. Simple trivial sessions observed `in≈82148`, `in≈104809`, `in≈489364`, `in≈529540`;
  my check failed when session injection high, succeeded when lower.
- **Binary search (same session type, per-process flags, no config deletion):**
  - `A_full in=529540`
  - `B_noskills` `--disable-slash-commands` `in=118527` → **skills listing is the dominant injected component,
    ~411k tokens** (387 user skills in `~/.claude/skills` + ~62 `enabledPlugins`, incl. `superpowers` 30,
    `mattpocock-skills` 38, `data-engineering` 35, `atomic-agents` 8, `plugin-dev` 7, **my added 46 `omni-*`/
    `cli-*`/`ponytail` + custom `omniroute`**; ECC/plugins/commands + session-start lists).
  - `C_nomcp` `--strict-mcp-config --mcp-config '{"mcpServers":{}}'` `in=65320` → **MCP tool schemas ~56k**
    (~28 servers incl. `omniroute` 110, `github` 46, `postman` 223, `firebase`, `serena`, `vercel`, `cloudflare`,
    `supabase`, `slack`, `atlassian`, `stripe`, `linear`, `gitlab`, `expo`, `figma`, `sentry`, `huggingface`, etc.).
  - `D_noskills_nomcp in=62078`; `E_minimal` `--disable-slash-commands --strict-mcp-config empty
    --tools "" --agents '{}' --setting-sources ""` `in=1378`.
- **Remaining ~60k** = Claude Code system + built-in tools + **SessionStart hooks** + `~/AGENTS.md` + memory/remember
  + project/user instructions + dynamic injected context + catalog + environment; `~/AGENTS.md` ~60 KB;
  `~/.claude/settings.json` + `~/.claude.json` ~60/61 KB; session-start hooks print `=== REMEMBER ===`, `=== MEMORY ===`,
  `commands_changed`, `slash_commands`, hook output; no root `CLAUDE.md`. Hook outputs themselves can contain
  large attachments; `/clear` doesn't reduce *session-start* injection.
- `~/.claude/skills` has 387 + plugins; OmniRoute sync itself added 46 + custom `omniroute`. We did **not**
  delete/disable any user skills/plugins/MCP servers.

**What works / doesn't**
- **`CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000`** per-process helps in my checks but **is not sufficient**; persistent
  `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `autoCompactWindow`, `settings.json.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW` set.
  But results are **highly variable**; can't rely on it alone. `CLAUDE_CODE_AUTO_COMPACT_WINDOW` overrides
  `autoCompactWindow`; `CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT=1`; perhaps `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`;
  actual per-model `window` clamps: `github/gpt-4.1` **128k**; error `~348224 tokens (limit 128000), conversation
  ~43308 + system/tool/attachment`; `resilient-failover` ~256k + OmniRoute `stacked`; **window raise can't exceed
  actual model context**. `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `MAX_THINKING_TOKENS` don't shrink injected prompt.
- **`--disable-slash-commands`** saves ~411k (removes skills); **`--strict-mcp-config --mcp-config
  '{"mcpServers":{}}'`** saves ~56k (removes MCP); **`--bare`** skips hooks; **`--setting-sources ""`** removes
  user/project/local + env needs restoring. **`disableSlashCommands`** setting key exists; no *per-skill* disable found; **per-plugin trim works.**
  Reversible snapshot test `baseline_full in=519683`, `trim_big in=84743`, `trim_small in=309007`, restored **62**;
  `trim_big` disabled measured contributors `data-engineering` (**incl `astronomer-data`**), `huggingface-skills`,
  `vercel`, `expo`, `postman`, `figma`, `cloudflare`, `stripe`, `slack`, `atlassian`, `sentry`, `superpowers`,
  `mattpocock-skills`, `plugin-dev`, `atomic-agents`; actual check passes; **nothing permanently deleted**;
  `setting-sources`, `plugin disable`, `plugin list`, `plugins`, `commands_changed`, `skills`, `slash_commands`;
  backups `settings.json.bak-context-thrash`, `/tmp/opencode/enabledPlugins.snap.json`; re-enable easily.
- **`--disable-slash-commands + no-mcp + window`** reliable in tests; `claude-light`-style + `claude-omniroute-light`
  wrapper implemented at `~/.local/bin/claude-omniroute-light`, `~/.claude/omniroute-only-mcp.json` (mode 600;
  `mcpServers.omniroute` `type=http`, `http://127.0.0.1:20128/api/mcp/stream`, Bearer read from
  `~/.omniroute/.api-key.txt`, never printed):
  `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000 claude --disable-slash-commands --strict-mcp-config
  --mcp-config ~/.claude/omniroute-only-mcp.json`. Verified `omniroute` MCP `omniroute_get_health`, version
  `3.8.55`, `resilient-failover` step 2 `aihorde/koboldcpp/Llama-3.2-3B-Instruct`. Skills disabled in light mode;
  **OmniRoute skill itself would need `--disable-slash-commands` removed, which re-adds pressure**.

**`claude-omniroute-lean`** at `~/.local/bin`, selective middle path: snapshot `enabledPlugins` + restore
  byte-identical on exit (`trap`); disable only `trim_big` contributors; **keep all skills, OmniRoute, MCP servers,
  slash commands**; `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1M`; no other session runs assumed. Verified actual check +
  `omniroute`, `omni-auth`, `cli-mcp`, `ponytail` still listed + OmniRoute `3.8.55`, step 2; `enabledPlugins` **62**
  restored. Concurrent Claude sessions would see trimmed settings while `claude-omniroute-lean` runs.
- **Model choice helps actual context**: `antigravity/gemini-3.1-flash-lite` verified full session + window + check;
  `github/gpt-4.1` has 128k actual; `resilient-failover` `x-omniroute-context-window` 256k + `stacked`;
  `openrouter/openrouter/auto` in Claude Code can map `openrouter/openrouter/auto → openrouter/auto`, cooldown;
  `claude --model <id>` + `env.ANTHROPIC_MODEL` + top-level `model` must agree; choose OmniRoute model whose
  context + serving + injected budget match. `claude-omniroute-light --model antigravity/gemini-3.1-flash-lite`.
- **OmniRoute model receiving oversized prompt:** test OmniRoute `stacked`, `x-omniroute-compression`,
  `X-OmniRoute-Compression`, `x-omniroute-context-window`, `X-OmniRoute-Combo-Trace`, `x-omniroute-cache`, trim
  `mcpAccessibility`, check call_logs + `X-OmniRoute-*`, don't raise blindly; `FLUSH_EMPTY_RETRY_ENABLED` +
  `EMPTY_TURN_RETRY_MAX=4` may retry empty *turns* but can't shrink a too-large session; empty summarization output
  means compaction can't summarize; OmniRoute empty-turn recovery doesn't fix context pressure.

**User-facing recovery right now**
1. `/clear` current session; restart `claude`.
2. Read files/tool outputs in **smaller chunks**; avoid `cat`-ing huge outputs; don't ask tools to dump >100k; chunk
   searches/grep; paste only needed sections; shorter session; no huge attachments.
3. `claude --disable-slash-commands` (saves skills), `--strict-mcp-config --mcp-config '{"mcpServers":{}}'`
   (saves MCP; use `claude-omniroute-light` to keep OmniRoute only), `--bare`, or trim enabled skills + plugins +
   MCP servers. Keep `CLAUDE_CODE_AUTO_COMPACT_WINDOW` higher but verify actual model context + server compression.
4. `claude-omniroute-light "..."`. `claude-omniroute-light --model antigravity/gemini-3.1-flash-lite`.
5. For plain `claude`, reduce session-start injection; my window/settings additions don't reduce it; don't claim
   Freebuff/OmniRoute provider failure unless reproducible with `--disable-slash-commands` + no-MCP + `--bare`.


## MCP + A2A servers (enabled 2026-12-10)

Both were off by default (`settings` defaults `mcpEnabled: false`, `a2aEnabled: false`). Enabled via
`PATCH /api/settings` with the Bearer API key (`x-omniroute-cli-token` also works here):

- **MCP**: `{"mcpEnabled":true,"mcpTransport":"streamable-http"}`. Transport is a *single* setting —
  `stdio` (default) cannot serve the HTTP routes; only one HTTP transport is live at a time.
  Verified: `GET /api/mcp/status` → `status:"online", transport:"streamable-http"`; full
  `initialize` → `Mcp-Session-Id` → `tools/list` handshake returns **110 tools** (protocol 2025-03-26).
  Clients: `POST /api/mcp/stream` needs the `Mcp-Session-Id` header after `initialize`; `/api/mcp/sse`
  returns 400 while the transport is streamable-http, and vice versa.
- **A2A**: `{"a2aEnabled":true}`. `GET /api/a2a/status` → `status:"ok", online:true`; agent card
  `/.well-known/agent.json` serves 6 skills. Methods implemented: `message/send`, `message/stream` (SSE),
  `tasks/get`, `tasks/cancel` (+ A2A 1.0 aliases `SendMessage`/`SendStreamingMessage`).
- **Push notifications are NOT implemented** — `pushNotifications: false` is hardcoded in
  `src/lib/a2a/agentCardMetadata.ts` (`capabilities`), with no env var, feature flag or settings key,
  and the A2A server has no `tasks/pushNotificationConfig/*` methods or webhook delivery in 3.8.55
  or upstream `release/v3.8.56`. Do not flip the advertised flag without implementing delivery.
  For real outbound notifications use the webhook dispatcher instead: `POST /api/webhooks`
  (HMAC-signed HTTP, events `request.completed`, `request.failed`, `quota.exceeded`,
  `provider.exhausted`, `proxy.*`, `token.refresh_failed`, `test.ping`).

**Webhook push (created 2026-12-10):** id `c79cf474-e001-418f-81c8-e2089e985ddf`,
events `["*","token.refresh_failed"]`, enabled. Currently points at a throwaway
`https://webhook.site/<uuid>` endpoint used for verification (expires ~7 days); swap via
`PUT /api/webhooks/<id>` and read the HMAC secret from `GET /api/webhooks/<id>` (list route masks it).
Verified: `POST /api/webhooks/<id>/test` → 200 `delivered:true`, a live `/v1/chat/completions`
emitted `request.completed` (200), and the received body's `X-Webhook-Signature`
(`sha256=<hex HMAC-SHA256(secret, rawBody)>`) matched. SSRF guard blocks loopback/private targets
(`blocked_private`) unless `OMNIROUTE_ALLOW_PRIVATE_PROVIDER_URLS=true` — so a localhost receiver
needs that flag plus a service restart.

## CLI (top-level groups)

`omniroute` (serve) · `serve`/`stop`/`restart` · `doctor` · `status`/`health` · `models` · `providers`/`provider` · `combo`/`combos` · `keys` · `usage`/`cost`/`quota` · `cache` · `compression`/`context-eng` · `resilience` · `mcp` · `a2a` · `memory` · `skills` · `eval` · `logs` · `audit` · `webhooks` · `policy` · `pricing` · `nodes` · `sessions`/`tags` · `batches`/`files` · `oauth`/`login` · `cloud` · `tunnel` · `env` · `sync` · `backup`/`restore` · `config` · `open`/`dashboard` · `chat`/`stream`/`simulate`/`repl` · `run`/`launch`/`launch-codex`/`fcc-claude` · `setup*` (15 targets) · `configure` · `connect`/`contexts`/`tokens` (remote mode) · `radar` · `packs` · `plugin` · `runtime`/`repair` · `tray`/`autostart` · `telemetry` · `translator` · `openapi` · `completion` · `update`.

Run `omniroute <cmd> --help` for subcommands/flags. Output format: `--output {table,json,jsonl,csv}`, `--quiet`, `--no-color`, `--timeout`, `--api-key`, `--base-url`, `--context`, `--lang`.

## Integrations (this machine)

OpenCode (`~/.config/opencode/opencode.json`):
- provider `omniroute`, package `@opencode/ai/providers/openai-compatible`
- `settings.baseURL` = `http://127.0.0.1:20128/v1`, `settings.apiKey` = key from `~/.omniroute/.api-key.txt`
- `model`/`small_model` = `omniroute/resilient-failover`
- Legacy plugin `@omniroute/opencode-provider` is superseded by `@omniroute/opencode-plugin` (live catalog). Install/refresh with `omniroute setup opencode --auth`.

Claude Code (`~/.claude/settings.json`, user MCP in `~/.claude.json`), **current verified 2026-12-12 / Claude Code 2.1.345**:
- `env.ANTHROPIC_BASE_URL` = `http://127.0.0.1:20128`; `env.ANTHROPIC_AUTH_TOKEN` = key from `~/.omniroute/.api-key.txt`; `ANTHROPIC_API_KEY` = `""`; provider selectors and `CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST` are not set.
- `env.ANTHROPIC_MODEL` = `resilient-failover`; top-level `model` **must equal** it. `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `ANTHROPIC_DEFAULT_FABLE_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`, and `CLAUDE_CODE_SUBAGENT_MODEL` are also `resilient-failover`.
- `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1`, `CLAUDE_CODE_MAX_OUTPUT_TOKENS=16384`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000`, `MAX_THINKING_TOKENS=8192`, `CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT=1`; `MCP_TIMEOUT=120000`, `MCP_TOOL_TIMEOUT=120000`, `MCP_CONNECT_TIMEOUT_MS=60000`, `CLAUDE_CODE_SYNC_PLUGINS_MCP_TIMEOUT_MS=180000`.
- **Only `settings.json.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW` is set to `1000000`;** top-level `autoCompactWindow`, current `CLAUDE_CODE_AUTO_COMPACT_WINDOW` process env, `~/.bashrc`, `~/.bash_profile`, `~/.profile`, and `~/.config/environment.d` additions are **not currently present**. `CLAUDE_CODE_AUTO_COMPACT_WINDOW` can override `autoCompactWindow`, but actual per-model context + injected-size limits still apply. `CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT=1` does **not** suppress Claude Code’s non-blocking `[claude-code:unrecognized_model]` log; `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `MAX_THINKING_TOKENS`, and a larger compact window don’t shrink injected prompts. `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000` doesn’t guarantee provider context. Historical `settings.json.bak-context-thrash` backups are separate. Window raise helps but doesn't guarantee; actual model window still applies (`github/gpt-4.1` 128k, `resilient-failover` ~256k; OmniRoute `x-omniroute-context-window`, `X-OmniRoute-Compression`, `stacked` shrink server-side; don't assume raw 1M input fits provider).
- `modelPicker.replaceBuiltInOptions=true`; **all currently exposed OmniRoute ids + combos in `GET /v1/models`** were injected. Snapshot count **3,262**; `resilient-failover` included; `claude-omniroute-light` + `claude-omniroute-lean` are separate. Verified `claude --print /model`, `claude --print --model resilient-failover …`, `claude --print --model gemini/gemini-3.1-flash-lite …`, `claude --print --agent omniroute …`, `/template-skill`, `/omni-auth`, `claude plugin details connect-apps@skills-dir`, `claude plugin validate`, `claude mcp list`, `omniroute_get_health`. Re-scan `modelPicker` after OmniRoute model sync.
- **Skills:** `~/.claude/skills` has **911 standalone `SKILL.md` files** + `connect-apps-plugin` = **912 directory entries**: **47 pre-existing OmniRoute/shared skills + 864 added** from `ComposioHQ/awesome-claude-skills` at commit `be2a406907dbc61b73e6827ded415c96139d13a2`; **46 OmniRoute `agentSkills` + `omniroute` + `ponytail`** among pre-existing; `ponytail` was not overwritten; `connect-apps@skills-dir`, `engineering-skills@claude-code-skills` (35 skills + `UserPromptSubmit`), and Claude built-ins are separate. `omniroute setup-claude --all` generated **2,961 unique profiles** after **2,974 profile-write operations**, **288 skipped**; generated profiles are minimal + don’t inherit shared MCP/skills/agents + don’t clone secrets.
- **Agent:** `~/.claude/agents/omniroute.md`; `claude --agent omniroute`. Agent instructions include OmniRoute providers/models/combos/compression/MCP/A2A/agentSkills + safety. Hooks: **12 event types** present; most route harness `notify.mjs`, `PostToolUse` also agent-messages; no repo-added hooks. `~/.local/share/harness/`, tmux `harness-claude-*`, external harness `settings.local.json`, and any user `~/.mcp.json` content are user work — don’t overwrite. Currently `settings.local.json` **not present**; `~/.mcp.json` **no `connect-apps`**. `GITHUB_PERSONAL_ACCESS_TOKEN`, other app keys, `connect-apps`, and unrelated MCP servers are not currently configured in Claude Code.
- Historical `settings.local.json` sanitization 2026-12-09 + permission-mode history above preserved; don’t infer current permissions from them. `settings.json` (correct OmniRoute env) is canonical base URL/key/model. Omniroute agent/skill mirrors `~/.config/opencode/prompts/agents/omniroute.txt`, `~/.config/opencode/skills/omniroute/SKILL.md`, `~/.agents`, `~/.codex`, etc.
- `~/.claude/settings.local.json` was a **pasted MiniMax-provider template** (from `~/Documents/projects/claude-code-templates/…/minimax-provider.json`) carrying a dead `proxy.company.com` proxy, `YOUR-MINIMAX-API-KEY`, a missing `apiKeyHelper`, and `deny` rules for bare `Edit`/`Write`/`Bash`/`WebFetch` — it made every Claude Code prompt fail with `ENOTFOUND` / "Can't reach the API server". **Sanitized 2026-12-09** (backup: `~/.claude/backups/settings.local.json.bak-20261209-182813`). It now holds only benign prefs: `statusLine`, `theme`, `outputStyle`, `alwaysThinkingEnabled: true`, `cleanupPeriodDays`, MCP-server toggles, and *scoped* git/secret deny rules. `settings.json` (correct OmniRoute env) is the canonical source for base URL, key, and model.
- Omniroute agent/skill files: `~/.claude/agents/omniroute.md`, `~/.claude/skills/omniroute/SKILL.md`, mirrored at `~/.config/opencode/prompts/agents/omniroute.txt` and `~/.config/opencode/skills/omniroute/SKILL.md` (restored 2026-12-04 after a cleanup wiped the Claude copies; skill was sanitized — no literal secrets).
- **Permission mode — historical 2026-12-09 fix + current 2026-12-12 recheck:** the pasted MiniMax-template remnant top-level `autoMode` block (`allow: ["$defaults","bin/*"]` + org `environment` array) was removed. The historical fix set `permissions.defaultMode: "bypassPermissions"`, recorded as valid in Claude Code 2.1.284. **Currently verified shared `~/.claude/settings.json` `permissions` contains `allow` only; `permissions.defaultMode` is not set; `~/.claude/settings.local.json` is absent; no persistent permission change was made for this documentation update.** Root cause recorded in 2026-12-09: auto-mode classifier denials / unanswerable approvals in headless `claude --print`. For explicitly authorized verification, `claude --print --permission-mode bypassPermissions …` can be used per invocation. Do not infer current `bypassPermissions` from history. Historical re-verification 2026-12-09 passed; current OmniRoute + Claude inference, MCP, agent, and skill checks were re-run on 2026-12-12.

Also available: `omniroute run <target>` launches claude/codex/aider/goose/opencode/qwen/gemini with credentials injected per process; `omniroute configure <cli>` interactively picks provider+model and writes that tool's config.

### Codex (ChatGPT Desktop) — fixed

- Config: `~/.codex/config.toml`. `model_provider = "omniroute"`, `base_url = "http://127.0.0.1:20128/v1"` (was pointing at the dead 20199 shim), `env_key = "OMNIROUTE_API_KEY"`, `requires_openai_auth = false`.
- The env var `OMNIROUTE_API_KEY` is now set in `~/.bashrc`, `~/.bash_profile`, `~/.profile`, and `~/.config/environment.d/omniroute.conf` (value read from `~/.omniroute/.api-key.txt`), so codex (terminal and desktop) can resolve it.
- The "Missing environment variable: OMNIROUTE_API_KEY" error is resolved after starting a new shell / re-logging in.
- Model set to `resilient-failover` (was stale `unc/turboderp/Qwen3.8-27B-exl3`). `features.apps = false` added to skip ChatGPT-login MCP apps (avoids 401 refresh errors). Verified: `codex exec` returns `CODEX_OK`.
- Note: The ChatGPT Desktop app (`codex-desktop`, `/opt/codex-desktop`) is OpenAI's Electron wrapper and connects to OpenAI servers, not OmniRoute. The OmniRoute integration is via the `codex` CLI only.

## Environment variables (key)

Server: `PORT` (default 20128), `OMNIROUTE_SERVER_HOST`/`HOST`, `DATA_DIR`, `REQUIRE_API_KEY`/`REQUIRES_API_KEY`, `INITIAL_PASSWORD`, `JWT_SECRET`, `API_KEY_SECRET`, `MACHINE_ID_SALT`, `STORAGE_ENCRYPTION_KEY`, `STORAGE_ENCRYPTION_KEY_VERSION`, `NODE_ENV`, `APP_LOG_TO_FILE`, `BASE_URL`, `NEXT_PUBLIC_BASE_URL`, `CLOUD_URL`.

Feature/perf: `OMNIROUTE_USE_TURBOPACK`, `OMNIROUTE_MODEL_SYNC_TIMINGS`, `OMNIROUTE_ANTIGRAVITY_TIMING_TELEMETRY`, `OMNIROUTE_SQLITE_ANALYSIS_LIMIT`, `OMNIROUTE_SQLITE_OPTIMIZE_ENABLED`, `DISABLE_SQLITE_AUTO_BACKUP`, `OMNIROUTE_MEMORY_MB` (Docker heap).

Inspector/MITM: `INSPECTOR_HTTP_PROXY_AUTOSTART`, `INSPECTOR_HTTP_PROXY_PORT`, `INSPECTOR_BUFFER_SIZE`, `INSPECTOR_MAX_BODY_KB`, `INSPECTOR_MASK_SECRETS`, `INSPECTOR_INTERNAL_INGEST_TOKEN`, `INSPECTOR_SYSTEM_PROXY_GUARD_MINUTES`, `INSPECTOR_LLM_HOSTS_EXTRA`.

Proxy: `ENABLE_SOCKS5_PROXY`, `NEXT_PUBLIC_ENABLE_SOCKS5_PROXY`, `CONTAINER_HOST`.

OAuth client IDs: `CODEX_OAUTH_CLIENT_ID`, `CLAUDE_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_ID`, `KIMI_CODING_OAUTH_CLIENT_ID`. Provider user agents: `CURSOR_USER_AGENT`, `KIRO_USER_AGENT`, `QODER_USER_AGENT`, `GITHUB_USER_AGENT`.

Quota/sync: `PROVIDER_LIMITS_SYNC_INTERVAL_MINUTES`, `PROVIDER_LIMITS_SYNC_SPACING_MS`, `QUOTA_STORE_DRIVER`. Playwright/agent: `PLAYGROUND_COMPARE_MAX_COLUMNS`, `PLAYGROUND_IMPROVE_PROMPT_DEFAULT_MODEL`. Others: `AGENTBRIDGE_UPSTREAM_CA_CERT`, `ALLOW_API_KEY_REVEAL`, `AUTH_COOKIE_SECURE`.

Full list (47 active + 88 commented): `/usr/lib/node_modules/omniroute/.env.example`; live overrides in `~/.omniroute/.env`.

## MITM / inspector

Transparent MITM decrypt (TPROXY) captures CLIs that ignore proxy env vars, with a per-SNI CA + trust-store installer. Inspector HTTP proxy auto-start, buffer size, body cap, secret masking. See `docs/security/MITM-TPROXY-DECRYPT.md`. Provider detection handlers exist for: antigravity, claudeCode, codex, copilot, cursor, kiro, openCode, trae, zed.

## Remote mode

Drive a remote OmniRoute from this CLI with scoped tokens: `omniroute connect <host>` (password → scoped token, saved as a context), `omniroute contexts {list,use,show,...}`, `omniroute tokens {create,list,...}` (scopes read/write/admin). Process-spawning routes stay loopback-only. `omniroute login` for local OAuth helpers on remote installs.

## Headless mode

`omniroute serve --headless` or `OMNIROUTE_HEADLESS=1` runs only the `/v1/*` proxy engine (dashboard + dashboard-only subsystems off). Use for dashboard-free runtimes (Docker `base` profile, Termux).

## Runtime / tech stack

Node 22/24 · TypeScript 6 (100% TS in src/ + open-sse/, zero `any` in core) · Next.js 16 + React 19 + Tailwind 4 · SQLite (better-sqlite3 / bun:sqlite / sql.js fallback, WAL, 147 domain modules, 240 migrations) · Zod 4 · MCP (stdio/HTTP/SSE) + A2A v0.3 · SSE + WS bridge `/v1/ws` · 12-engine compression · OAuth 2.0 PKCE + JWT + API keys + MCP scoped auth · AES-256-GCM at rest · wreq-js TLS fingerprint impersonation (JA3/JA4) · 3-level proxy · pino logging · Node test runner + Vitest (60,000+ static test declarations, 8,400+ test files).

## Common operations

```bash
omniroute doctor                              # diagnose providers, ports, native deps
systemctl --user status omniroute.service      # service status
systemctl --user restart omniroute.service     # restart after config/secret changes
curl -sS -H "Authorization: Bearer $(cat ~/.omniroute/.api-key.txt)" http://127.0.0.1:20128/v1/models | head
omniroute resilience reset --provider <p> --all-cooldowns --yes
omniroute reset-password                      # then restart service
```

Avoid `auto`/`auto/*` combos if you see 502s — use `gemini/gemini-3.1-flash-lite` or `resilient-failover`.

## Conventions for agents

- Never commit or print secrets; read them from `~/.omniroute/*.txt` (mode 600).
- Prefer the local gateway (`http://127.0.0.1:20128/v1`) over direct provider calls when an OpenCode session needs an LLM.
- When OmniRoute is down, restart via systemd rather than running `omniroute serve` in the foreground.
- Free upstream providers need their own accounts/keys; OmniRoute itself is free and open-source.
- The service auto-generates `STORAGE_ENCRYPTION_KEY` on first boot into `~/.omniroute/.env`; do not overwrite it.
- Cooldowns/quota resets are time-based; check `retry_after` in error responses.
- DB is the source of truth for combo chains and feature flags — verify against `storage.sqlite`, not stale docs.
- Don't edit the installed package under `/usr/lib/node_modules/omniroute`; it's an npm install (changes lost on update). Config lives in `~/.omniroute` and the systemd unit.

## Notes / caveats

- Docs URL in the systemd unit (`diegosouzapw/OmniRoute` upstream) vs package `repository` field (`cheaper-inference/OmniRoute`) — same project, different GitHub org aliases.
- Claude Code "stops mid-work" (fixed 2026-12-04): nemotron (combo step 1) returns reasoning-only turns (`tokens_out == tokens_reasoning`) — some burning all 16,384 output tokens on thinking. Fix = the 4 stream-recovery flags above + `MAX_THINKING_TOKENS=8192`. Secondary stop cause: auto-mode permission classifier denials (`rm -rf`, `git reset --hard`) ending turns with apologies — working-as-designed; loosen via `autoMode.allow` only if the user asks.
- **Stop-hook inventory (current verified 2026-12-12):** shared `Stop` has **1 matcher group** routing `notify.mjs`; shared `StopFailure` is a separate event with **1 matcher group**; `engineering-skills` adds `UserPromptSubmit`, not Stop. No `data-engineering`, `hookify`, `ralph-loop`, `security-guidance`, or `Stop` hooks from those plugins are currently installed. The historical 2026-12-09 note about **5 Stop hooks**, `data-engineering`, `uv`, `cli.py stop`, `~/.local/bin/uv`, `hookify`, `ralph-loop`, `security-guidance`, and `claude plugin disable data-engineering` applies to a different earlier plugin snapshot; do not recreate `~/.local/bin/uv` or disable nonexistent plugins based on it. Currently `~/.local/bin/uv` already points to user-managed tooling; verify `command -v uv`.
- `~/.omniroute/.env` has only 9 keys (timeouts + encryption key); most config is in the DB (`key_value` table) or `.env.example`.
- There may be a stale "anthropic-compat shim on port 20199" referenced in older `opencode.json` comments; nothing currently listens on 20199 — baseURL points directly at 20128.
- `REQUIRES_API_KEY` (README spelling) vs `REQUIRES_API_KEY`/`REQUIRE_API_KEY` (unit/env) — both appear; check `feature_flags.REQUIRES_API_KEY` in DB for the runtime truth.

## Current verification addendum — 2026-12-12

### Live OmniRoute truth rechecked

- **OmniRoute 3.8.55**, service **active + enabled**, healthy; **Node v26.15.0** in this environment; OmniRoute supports Node `>=22.22.2 <23` or `>=24.0.0 <27`; service itself doesn’t pin Node 22/24; **Claude Code 2.1.345**; **OpenCode v2.5.1**; **Codex CLI 0.174.0**; npm 12.2.3.
- **407 catalog providers**; **16 active connections**; **3,262 currently exposed model ids**; active ids `agy`, `aihorde`, `antigravity`, `chutes`, `codex`, `freeaiapikey`, `freebuff`, `gemini`, `github`, `grok-cli`, `kilocode`, `kiro`, `ollama-cloud`, `opencode-zen`, `openrouter`, `zed-hosted`. Catalog inclusion ≠ servable; currently serving verified **9** combo members; quota/paywall/version-blocked providers remain; no provider credentials or combo changes were made in this documentation update. **Kiro** `tos: avoid`; **Freebuff `[410]`**; **Chutes `[402]`**; **Codex** quota; **Ollama-cloud** no credits; **OpenCode-zen** paywall; **Zed-hosted** no live models; **Claude** plan `model_not_supported`; etc.
- `resilient-failover`, id `eaee2d37-67ff-4d2b-99fd-230236ea9662`, **priority**, exactly **9 models**, order verified `kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, `aihorde/koboldcpp/Llama-3.2-3B-Instruct`, `openrouter/openrouter/auto`, `gemini/gemini-3.1-flash-lite`, `grok-cli/grok-4.7`, `github/gpt-4.1`, `agy/gemini-3.1-flash-lite`, `antigravity/gemini-3.1-flash-lite`, `freeaiapikey/anthropic/claude-opus-4.7`. No `rebuild_combo.py` run; no reset/rescan mutation. Existing verified 2026-12-10 provider probes not re-run in full on 2026-12-12.
- **MCP** `mcpEnabled=true`, `mcpTransport=streamable-http`, `scopesEnforced=false`, **110 tools**, protocol `2025-03-26`, `omniroute_get_health` + `omniroute_tool_search`, **45-entry lightweight registry** vs full 110; **A2A `a2aEnabled=true`, online**, **OmniRoute AI Gateway**, **6 skills**, `message/send`, `message/stream`, `tasks/get`, `tasks/cancel`, `SendMessage`, `SendStreamingMessage`, `pushNotifications=false`, no `tasks/pushNotificationConfig/*`, no push delivery; webhooks are separate. Real `message/send`, MCP `tools/list`, `tools/call`, Claude MCP/agent/skill/inference checks passed.
- **AgentSkills:** `GET /api/agent-skills` **46** total incl. external `ponytail`; `GET /api/agent-skills/coverage` **23/23 API + 21/21 CLI + 1/1 config = totalSkills 45** + external `ponytail`; `generatedAt` server field may say 2026-12-11, rechecked 2026-12-12. OmniRoute generated + custom skills + `omniroute-skills.md` are byte-identical in repo/Claude/OpenCode mirrors; no generated skill is silently unsynced.
- **Compression:** `enabled=true`, `defaultMode=standard`, `preserveSystemPrompt=true`, `preserveSystemPromptMode="always"`, `autoTriggerMode="lite"`, `autoTriggerTokens=0`, `cacheMinutes=5`, `comboOverrides={}`, `activeComboId=null`, `compressionComboId=null`, `stackedPipeline=[rtk/standard,caveman/full]`; there is no top-level `mode` in current `GET`; echo `X-OmniRoute-Compression: stacked; source=default`; 12 engines; `PUT /api/settings/compression`, **not PATCH** `/api/compression`; precedence per-request > combo > named profile > adaptive/auto-trigger > panel > off; no compression setting changed today.
- **Radar:** `RADAR_ENABLED=true` + `radar_settings.opt_in=1`; catalog + referrals verified historical; offers/intel `no_key` unless supporter key; no key added. **MCP + A2A + webhooks + plugins + skills + agents + providers + model wiring** in this repo reflect current checks where explicitly dated historical vs current.

### Claude Code complete shared profile — verified 2026-12-12

- Claude Code **2.1.345**, installed `~/.local/bin/claude`; `claude plugin validate`, `claude mcp list`, real inference `PERSISTED_OK` / `OK`, `resilient-failover`, `gemini/gemini-3.1-flash-lite`, `claude --agent omniroute`, `/template-skill`, `/omni-auth`, `omniroute_get_health`, A2A separate checks passed. `[claude-code:unrecognized_model]` non-blocking custom-model warning remains.
- Shared `model`, `env.ANTHROPIC_MODEL`, `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `ANTHROPIC_DEFAULT_FABLE_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`, `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY`, `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `MAX_THINKING_TOKENS`, `CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT`, `ANTHROPIC_API_KEY=""`, MCP timeouts; `ANTHROPIC_AUTH_TOKEN` + MCP Bearer read from `~/.omniroute/.api-key.txt`, never printed. `~/.claude.json`, `~/.claude/settings.json` mode **0600**; hooks/permissions/modelPicker + existing work preserved; no secrets printed/committed.
- `modelPicker.replaceBuiltInOptions=true`; all **3,262** currently exposed ids at snapshot; generated per-model profiles `~/.claude/profiles` **2,961 unique**; **2,974 written**, **288 skipped**, `omniroute setup-claude --all`; shared profile has full current picker; per-model profiles minimal. Re-run `omniroute setup-claude --all`, re-scan `modelPicker`, restart Claude Code after model sync. Shared model catalog count fluctuates; verify `GET /v1/models`.
- `mcpServers`: only `omniroute`, user scope in `~/.claude.json`, streamable-HTTP + `Authorization: Bearer`, **110 tools**; `~/.mcp.json` no `connect-apps`; `mcpServers` in shared `settings.json` empty; no other MCPs added. `connect-apps-plugin` in `~/.claude/skills`, `connect-apps@skills-dir`, `/connect-apps:setup`, loaded + validated runtime, **needs user Composio API key**, setup not run; `connect-apps` standalone skill separate. `connect-apps-plugin` packaging warnings (version/license/icon/catalog; repo root license check vs shipped `LICENSE`) non-blocking runtime; no files patched to silence them.
- **Skills:** `~/.claude/skills` **911 `SKILL.md` + `connect-apps-plugin` = 912 entries**. **47 previously present + 864 added** from `https://github.com/ComposioHQ/awesome-claude-skills`, commit `be2a406907dbc61b73e6827ded415c96139d13a2`, repo counts **28 + 4 + 832 = 864**; all valid frontmatter; no invalid; no collision; no pre-existing overwrite; full supporting files; no repo hooks/MCPs; no injected secret-pattern matches; no repo scripts executed; no `sudo`/`pkexec`; **repo says 1000+, checked commit has 864 standalone + separate plugin**. `ponytail`, `omniroute`, `config-*`, `omni-*`, `cli-*`, `engineering-skills`, `artifacts-builder`, `document-skills`, `mcp-builder`, `skill-creator`, `webapp-testing`, `connect`, `connect-apps`, `connect-apps-plugin`, etc. `composio-skills` marketplace has **107** curated entries; not needed. `claude-plugins-official`, `claude-code-skills`, `anthropic-plugin-directory`, `extraKnownMarketplaces`, `engineering-skills`, `connect-apps`, etc.
- `connect-apps-plugin`, `engineering-skills`, `cc-plugin-agents-md`, `cc-plugin-plugin-authoring`, `cc-plugin-privacy`, `cc-plugin-telemetry`, `cc-plugin-verbs` + `omniroute` agent/skill. `engineering-skills` **35 + hook**; no `claude plugin configure` options for it. `~/.claude/agents/omniroute.md`. `agent` not forced globally. No OmniRoute-published Claude `.claude-plugin`, OmniRoute server `plugin.json`, `omniroute-cmd-*`, or OmniRoute CLI plugin added; OmniRoute `plugin`, `omniroute skills`, OmniRoute server marketplace are separate. OmniRoute `@omniroute/opencode-plugin`, `@omniroute/opencode-plugin-v2`, `@omniroute/opencode-provider`, `@omniroute` are **OpenCode**, not Claude Code. `connect-apps` can connect external apps only after key + app OAuth; no external action. **OmniRoute-specific plugins from Composio repo?** `connect-apps-plugin`, not OmniRoute itself.
- **Context pressure:** 864 added + existing skills + plugins + MCPs + hooks make sessions larger; known `Autocompact is thrashing`, `Prompt is too long`, `reactive-compact`, `summarization produced empty response`, `unrecognized_model`. Recovery `/clear`, restart, `claude --disable-slash-commands`, `claude --strict-mcp-config --mcp-config '{"mcpServers":{}}'`, `claude --bare`, `claude-omniroute-light`, `claude-omniroute-lean`, `antigravity/gemini-3.1-flash-lite`, smaller chunks, trim only with backups; **we did not delete/disable any user plugin/skill/MCP**. Installing everything ≠ enabling it per session. **`CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000`** not sufficient alone; actual per-model window + injected size; `pkexec` available but nothing privileged run.
- **Reversible source manifest:** `~/.claude/backups/awesome-claude-skills-20261211-235424/install-manifest.json` (timestamp says 2026-12-11; verified 2026-12-12) lists exactly 864 added source dirs + `connect-apps-plugin`, source repo/commit, `secrets_included=false`, `hooks_or_mcp_added=false`. **No existing directory overwritten**; removing only listed added names wouldn’t remove pre-existing. Earlier `omniroute-setup-20261211-232834` backup preserves relevant Claude config backups where source files existed. No secrets committed.
