# Replicate OmniRoute v3.8.55 + full config on another PC (driven by OpenCode)

**Goal:** on a *fresh* PC, reproduce **everything** that is installed and configured on the reference machine:
OmniRoute installed as a persistent local AI gateway; **all** provider connections; the rebuilt **`resilient-failover`**
combo; all feature flags incl. **MCP + A2A + compression**; the OmniRoute MCP server wired into **OpenCode**
(and Claude Code + Codex); **all 46 OmniRoute agent skills** in every harness + OmniRoute itself; the custom
**`omniroute`** skill + `omniroute` agents; safe rescan + re-verify. Snapshot date **2026-12-12**; version **3.8.55**.
The combo was rebuilt on **2026-12-10**; its current 9-model membership, order, strategy, version, combo backup,
MCP + A2A + compression settings, agent-skill sync, and service configuration were re-verified on **2026-12-12**.
**Current Claude Code reproduction:** Claude Code **2.1.345**; **864 additional standalone skills** from
`https://github.com/ComposioHQ/awesome-claude-skills` (commit `be2a406907dbc61b73e6827ded415c96139d13a2`) +
repo `connect-apps-plugin`; **47 previously present + 864 added = 911 `SKILL.md`** + `connect-apps-plugin` =
**912 directory entries**; `engineering-skills@claude-code-skills`, `connect-apps@skills-dir`, all currently loaded
Claude built-ins; shared `modelPicker` **3,262** ids; generated per-model profiles **2,961 unique**, **288 skipped**;
no extra OmniRoute Claude plugin was found; `connect-apps` requires user-provided Composio key + app authorization;
**context pressure increases materially**. See `AGENTS.md` current verification addendum 2026-12-12.

**Same folder:** `AGENTS.md` (full machine reference, auto-updated) · `omniroute-skills.md` (current `omniroute`
SKILL.md) · `sync_omniroute_agent_skills.py` · `rebuild_combo.py` · `omniroute.service`.
Nothing in this guide contains real secrets. **Never print, paste, or commit secrets**; read them in-shell
(`$(cat …)`, `$$VAR`); keys go only into app-generated encrypted stores / mode-600 files.

---

## 0. How to use this guide with OpenCode

Point your other PC's OpenCode at this file, e.g.:

> Read `REPLICATE-OMNIROUTE-ON-NEW-PC.md` in full. Install and configure OmniRoute completely on this machine,
> reproducing everything in it. Verify each claim by running the checks shown. Ask me before anything that needs
> my accounts, API keys, OAuth clicks, paid credits, or machine-specific confirmation. Never print secrets.

Track a checklist; at the end print a verification table (step / status / evidence / what needs me).

**Hard lines**
- Don't invent values; every secret you can't find must come from me.
- Don't print secrets (API keys, passwords, `STORAGE_ENCRYPTION_KEY`, provider tokens, cookies).
- **Migrate vs fresh start** (ask me which): see §2.

---

## 1. Prerequisites

- **Node.js 22.x or 24.x LTS recommended** + **npm** (`node -v`, `npm -v`); use 22/24 for clean reproduction.
  - **Verified OmniRoute 3.8.55 `engines`:** Node `>=22.22.2 <23` **or** `>=24.0.0 <27`.
    This reference machine currently runs **Node v26.15.0**, accepted by `<27`, and OmniRoute health checks are `healthy`.
    The `npm` version observed here is **12.2.3**; package manager version itself isn’t constrained by OmniRoute `engines`.
  - Node 26 can break *optional third-party plugins* even when OmniRoute core accepts it; verify any extra plugins separately.
  - Arch: `sudo pacman -S nodejs-lts nodejs npm`, or install Node 22/24 with nvm / the official installer;
    verify the resulting `node -v` satisfies `engines` above. `pkexec` may replace `sudo` for authorized privilege escalation.
- `git`, `curl`, `python3`, `sqlite3` (optional for inspection), `jq` (optional).
- **OS service manager**: systemd user (Linux reference) / launchd (macOS) / Windows Service. Shown for **systemd user**;
  adapt `systemctl --user` → `launchctl` / `sc.exe`. `pkexec` for privileged patches on Linux; `sudo` on Ubuntu/macOS.
- **Claude Code** (optional but reference) + **OpenCode** (target) + **Codex CLI** (optional); verify `claude --version`,
  `opencode --version`, `codex --version`.
- `gh auth login` if using GitHub Copilot plugin / GitHub MCP.
- **Optional extras used on reference for extra plugin MCPs** (not required for OmniRoute itself): `bun`, `uv`+`uvx`,
  Chrome, `php`+`composer`, `php-sqlite`, `php-pgsql`, `php-mysql`, `php-intl`, `php-mbstring`, `php-curl`, `php-redis`.
- Shell env persistence: `~/.bashrc`, `~/.bash_profile`, `~/.profile`, `~/.config/environment.d/*.conf`, or shell-specific.
- Network access to `registry.npmjs.org`, provider endpoints, OmniRoute's GitHub; loopback only is sufficient for serving.

---

## 2. Install OmniRoute

```bash
npm i -g omniroute@3.8.55          # pinned match; `omniroute update` works but re-apply patches (§9) afterwards
omniroute --version                # expect 3.8.55  (also package.json version + serverInfo.version)
omniroute doctor
```
Binary `/usr/bin/omniroute` (npm global; on Windows `%APPDATA%\npm\omniroute.cmd`; `where omniroute`). Find global root
`npm root -g`. Installed package `<npm-root>/omniroute`. **Do not edit it** except the explicitly-flagged reversible
patches in §9; changes are lost on `omniroute update`; back up first (`omniroute backup`).

### Data directory `~/.omniroute` (`DATA_DIR` override)
```
~/.omniroute/
  storage.sqlite (+ -wal/-shm)     DB source of truth: settings, key_value, combos, providers, webhooks, mcp flags…
  .env                             STORAGE_ENCRYPTION_KEY (auto-generated, mode 600) + timeouts; NEVER overwrite
  .api-key.txt                     Bearer key `sk-…` (mode 600); read $(cat ~/.omniroute/.api-key.txt)
  .admin-password.txt              dashboard password (mode 600); `omniroute reset-password` + restart to reset
  oauth/  cache/  call_logs/  db_backups/  backups/   (+ inspector etc.)
```
**Reference `.env`** contains `STORAGE_ENCRYPTION_KEY`, `OMNIROUTE_TIMEOUT_MS`, `OMNIROUTE_STREAM_START_TIMEOUT_MS`,
`OMNIROUTE_STREAM_IDLE_TIMEOUT_MS`, `OMNIROUTE_CONNECT_TIMEOUT_MS`, `OMNIROUTE_KEEPALIVE_TIMEOUT_MS`,
`OMNIROUTE_SOCKET_TIMEOUT_MS`, `OMNIROUTE_POOL_IDLE_TIMEOUT_MS`, `OMNIROUTE_MAX_POOL_CONNECTIONS`.
Auth: `/v1/*` requires `Authorization: Bearer <key>` **even when `REQUIRES_API_KEY=false`**; `REQUIRE_API_KEY=false`
unit flag doesn't remove key presence. Dashboard login `requireLogin=true`, `setupComplete=true`, `setupCompleteOnce`.

### Fresh start (new providers, new keys, new encryption key)
```bash
mkdir -p ~/.config/systemd/user
cp omniroute.service ~/.config/systemd/user/omniroute.service      # adjust paths; unit template in this folder
systemctl --user daemon-reload
systemctl --user enable --now omniroute.service
systemctl --user restart omniroute.service
loginctl enable-linger "$USER"                                     # auto-start with session / headless server
```
On non-systemd, run `nohup /usr/bin/omniroute --no-open &` *only* if no service exists; prefer service.
`omniroute autostart` / `omniroute tray` exist. `omniroute setup` interactive initial setup; `omniroute configure <cli>`.

### Full migration (copy reference machine's OmniRoute exactly)
Copy `~/.omniroute/` (esp. `storage.sqlite*`, `.env`, `.api-key.txt`, `.admin-password.txt`, `oauth/`, `backups/`)
to the new PC **while both are stopped**. **`STORAGE_ENCRYPTION_KEY` in `.env` MUST match** or encrypted fields
(at-rest AES-256-GCM: provider keys, OAuth tokens, webhook secrets, Radar supporter key) can't decrypt. Data is
machine-neutral; update any absolute `DATA_DIR` in the unit; restart; run §8 checks. **Copied API key stays the same.**
Because source patches (§9) live in `node_modules`, re-apply them after reinstall/update. Providers' OAuth tokens may
also require re-auth if the provider binds sessions to machine/IP.

### Ports / network / safety
- `PORT` (default **20128**); auxiliary listeners 20131/20132. Legacy 20199 not used.
- **Binds `127.0.0.1` only.** LAN exposure requires `OMNIROUTE_SERVER_HOST=0.0.0.0` **and** `REQUIRE_API_KEY=true`
  (or `REQUIRES_API_KEY=true`) + restart; set a strong admin password; consider reverse proxy + TLS + `AUTH_COOKIE_SECURE`.
- Dashboard `http://127.0.0.1:20128`; API `http://127.0.0.1:20128/v1`; OpenAI-compatible; `/vscode/<KEY>/...` tokenized alias.
- `NODE_ENV`, `BASE_URL`, `NEXT_PUBLIC_BASE_URL`, `APP_LOG_TO_FILE`, `JWT_SECRET`, `API_KEY_SECRET`, `MACHINE_ID_SALT`
  optional hardening; **don't regenerate `STORAGE_ENCRYPTION_KEY`** on an existing data dir. `OMNIROUTE_MEMORY_MB`
  for coding-agent workloads (8–12 GB heap suggested; ~1 GB RSS normal dashboard+chat).
- If dashboard returns 500 but `/api/*` works: `systemctl --user restart omniroute.service` (stale deleted cwd from
  `omniroute update`, e.g. `.omniroute-*`, `dist (deleted)`); don't start a second server on the same profile.

---

## 3. MCP-ready + first verification

```bash
curl -sS http://127.0.0.1:20128/api/monitoring/health                       # {"status":"healthy","setupComplete":true}
curl -sS -H "Authorization: Bearer $(cat ~/.omniroute/.api-key.txt)" \
  http://127.0.0.1:20128/v1/models | head -c 300                            # huge catalog incl. resilient-failover
```
**Key API surface** (Bearer key; `x-omniroute-cli-token` works on loopback management routes auto-injected by `omniroute` CLI
for some routes; *not* `x-omniroute-cli-token` for `/api/radar/*`, which needs Bearer key):
- `/v1/chat/completions`, `/v1/responses`, `/v1/completions`, `/v1/embeddings`, `/v1/images/*`, `/v1/audio/*`, `/v1/ocr`,
  `/v1/models`, `POST /v1/models/query`, `/v1/ws`, `/v1/auto-combo/{channel}/candidates`
- `/api/providers`, `/api/providers/<id>`, `/api/providers/<id>/models`, `PATCH /api/providers/<id>`, `/api/providers/test`,
  `/api/providers/<id>/test`, `POST /api/providers/sync-models`, `POST /api/providers/<id>/sync-models`, `/api/providers/<id>/validate`
- `/api/combos`, `GET/PUT/DELETE /api/combos/<id>`, `/api/combos/<id>/test`, `/api/combos/<id>/metrics`
- `/api/keys`, `/api/usage`, `/api/quota`, `/api/cache`, `/api/compression`, `PUT /api/settings/compression`
  *(configure compression at `PUT /api/settings/compression`, **not** `/api/compression`; PATCH→405)*
- `GET /api/settings`, `PATCH/PUT /api/settings`, key_value namespaces `settings`, `compression`, `feature_flags`, `modelAliases`,
  `mitmAlias`, `proxyConfig`, `databaseSettings`, `radar_settings`; `GET/PUT /api/settings/feature-flags`
- `/api/mcp/status`, `/api/mcp/tools`, `POST /api/mcp/stream`, `/api/mcp/sse`, `/api/mcp/audit`, `/api/mcp/audit/stats`,
  `/api/mcp/restart`, stdio `omniroute --mcp`, `omniroute mcp`, `GET /.well-known/agent.json`, `/api/a2a/*`, `omniroute a2a`
  - **Count check (verified 3.8.55):** `GET /api/mcp/tools` returns a **45-entry lightweight registry**
    (`total=45`, `mappedTotal=45`); authenticated `POST /api/mcp/stream` `tools/list` returns **110 tools**.
    Use streamable-HTTP `initialize` → `notifications/initialized` → `tools/list`, not `GET /api/mcp/tools`, for full inventory.
    `/api/mcp/status` reports transport/online/scope-enforcement, not the full per-tool list. Full `tools/list` namespaces here:
    `omniroute_*` 63, `obsidian_*` 22, `gamification_*` 8, `plugin_*` 8, `notion_*` 6, `local_*` 3.
    - **Installed CLI check:** `omniroute mcp scopes` in 3.8.55 prints `/api/mcp/tools`, and `--tool` produced identical output
      in verification; it is not a reliable scope-filter check. Use full `tools/list` + `/api/mcp/status`, not `GET /api/mcp/tools`.
- `GET /api/agent-skills`, `GET /api/agent-skills/<id>`, `GET /api/agent-skills/<id>/raw`, `POST /api/agent-skills/generate`,
  `GET /api/agent-skills/coverage`, `/api/skills`, `omniroute skills`, `omniroute cli-skill-collector` (separate registry)
- `/api/webhooks`, `GET /api/webhooks/<id>`, `PUT /api/webhooks/<id>`, `POST /api/webhooks/<id>/test`, `omniroute webhooks`
- `/api/logs`, `omniroute logs`, `/api/monitoring/*`, `omniroute resilience`, `omniroute quota`, `omniroute usage|cost`
- `omniroute backup|restore`, `omniroute sync`, `omniroute radar`, `omniroute packs`, `omniroute plugin`, `omniroute remote…`
  (`connect`, `contexts`, `tokens`, `login`; scoped read/write/admin; process-spawning routes stay loopback-only)

**Model ids:** `<provider>/<model>`; `resilient-failover`; `auto`, `auto/coding`, `auto/fast`, `auto/cheap`, `auto/subscription`,
`auto/thrifty`, `auto/offline`, `auto/smart`, `auto/lkgp`, `auto/chaos`, `auto/best-*`, `auto/pro-*`; provider aliases
(`kr`,`kc`,`gh`,`cx`,`faik`,`horde`,`ollamacloud`,`cfp`,`gc`,`mmcode`,`no-think`,…); `modelAliases`. **Prefer
`resilient-failover` over `auto`/`auto/*`** if 502s; `AUTO_COMBO_KEYLESS_TRANSPORT_GATE=true`.
**Avoid** `freebuff`, `kiro`, `codex`, `ollama-cloud`, `opencode-zen`, `chutes`, `zed-hosted` in combos unless re-scan shows
they serve (see §5; they are connected but currently quota/paywall/version-blocked).

**CLI** (reference full list `omniroute --help`; `--output table|json|jsonl|csv`, `--quiet`, `--no-color`, `--timeout`,
`--api-key`, `--base-url`, `--context`, `--lang`): `serve`, `stop`, `restart`, `doctor`, `status`, `health`, `models`,
`providers`, `combo(s)`, `keys`, `usage`, `cost`, `quota`, `cache`, `compression`, `context-eng`, `resilience`, `mcp`,
`a2a`, `memory`, `skills`, `eval`, `logs`, `audit`, `webhooks`, `policy`, `pricing`, `packs`, `plugin`, `radar`, `sync`,
`backup`, `restore`, `config`, `open`, `dashboard`, `chat`, `stream`, `simulate`, `repl`, `run`, `launch`, `launch-codex`,
`fcc-claude`, `setup`, `configure`, `connect`, `contexts`, `tokens`, `cloud`, `tunnel`, `translator`, `openapi`, `telemetry`,
`memory`, `nodes`, `sessions`, `tags`, `batches`, `files`, `remote`, `repair`, `runtime`, `version-manager`, `autostart`,
`tray`, `update`, `version`. `omniroute run {claude|codex|aider|goose|opencode|qwen|gemini}`; `omniroute setup opencode`.

---

## 4. Providers — connect everything you have

OmniRoute exposes ~407 providers in catalog; reference machine has **16 active connections**. **Re-enter keys per PC;
no key values are reproduced here.** Connect via dashboard `/dashboard` → Providers, `omniroute providers {add,edit,auth,
import,test,remove,sync-models}`, `omniroute keys`, `omniroute oauth`, `omniroute login`, `PATCH /api/providers/<id>`,
`POST /api/providers`; check `GET /api/providers`, `GET /api/providers/available`, `GET /api/providers/<id>/models`.
Provider keys are **encrypted at rest** with `STORAGE_ENCRYPTION_KEY`. Secrets are **never** printed by this guide.
**Don't ask OmniRoute to print secrets**; `ALLOW_API_KEY_REVEAL` exists but keep it unset.

### Active on reference (+ baseline status verified 2026-12-10; version/catalog/count rechecked 2026-12-12; your accounts may differ — re-scan!)
| provider | auth | in `resilient-failover`? | status on reference |
|---|---|---|---|
| `kilocode` | oauth | ✅ step 1 | **serving**; model `kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`; ~52 s; reasoning-heavy; empty-turn recovery; 543 live models |
| `aihorde` | apikey | ✅ step 2 | **serving**; `aihorde/koboldcpp/Llama-3.2-3B-Instruct` ~7 s; **AI Horde workers come/go; rescan per session.** `koboldcpp/Angelic_Eclipse-12B`, `koboldcpp/gemma-4-12B-it`, `koboldcpp/Cydonia-24B-v4zg-Q4_K_M`, `koboldcpp/Qwen3-0.6B`, … fluctuate. Also verified working on live workers: `koboldcpp/L3-8B-Stheno-v3.2`, `koboldcpp/L3-8B-Stheno-v3.2-Q4_K_S`, `koboldcpp/Llama-3.2-1B-Instruct`, `koboldcpp/Llama-3.2-3B-Instruct`, `koboldcpp/L3-8B-Lunaris-v1.i1-Q4_K_M`, `koboldcpp/L3-8B-Stheno-v3.2-Q4_K_S`, `koboldcpp/Qwen3-1.7B`, `koboldcpp/gemma-4-E4B-it`, `koboldcpp/Cydonia-24B-v4.3-heretic-*`, `koboldcpp/Cydonia-24B…(slow/varies)`, `koboldcpp/Qwen4-35B…`, `horde/*` alias; shared-worker availability varies. |
| `openrouter` | apikey | ✅ step 3 | **serving**; `openrouter/openrouter/auto`; ~4 s; 1,100+ live models incl. `*:free`; `openrouter` key required |
| `gemini` | apikey | ✅ step 4 | **serving**; `gemini/gemini-3.1-flash-lite`; reasoning-heavy needs `max_tokens` headroom; `gemini-3-flash-preview` verified; `gemini-3.1-flash-lite`, `gemini-3.1-flash-lite-preview?`; `gemini-2.5-flash*` **404 not available to new users**; `gemini-3.1-flash-image`, `gemini-nano-banana-3`, `lyria-*`, `transcribe`, embeddings, `*-tts`, `google/*-tts` not chat; `GEMINI_API_KEY` |
| `grok-cli` | oauth | ✅ step 5 | **serving**; `grok-cli/grok-4.7`; `grok-4.7-low/-medium/-high/-xhigh`; `grok-tts`, `grok-imagine-video`, `grok-voice-transcribe-2.0`, `grok-imagine*`; `gc/grok-4.7*` alias; safety can refuse "exact output" phrasing but provider works |
| `github` (Copilot) | oauth | ✅ step 6 | **serving**; `github/gpt-4.1`, `github/gpt-4.1-2025-04-14`, `github/gpt-4o*`, `github/claude-haiku-4.5`(**plan `model_not_supported` on free Copilot**), `github/gpt-5.6-luna*`, `github/claude-sonnet-4-6`(plan), `github/*` (28/32 live); connection `isActive=true`, `defaultModel=github/gpt-4.1`, pricing $0; `gh/*` alias; **model_picker patch §9**; `GITHUB_PERSONAL_ACCESS_TOKEN` for GitHub MCP; `gh auth login` |
| `agy` (Antigravity CLI) | oauth | ✅ step 7 | **serving**; `agy/gemini-3.1-flash-lite`; `agy/gemini-3-flash`, `gemini-3.5-flash-lite`, `gemini-3.8-flash-tiered`, `gemini-4-hydrogen-*`, `agy/claude-sonnet-4-6`, `agy/claude-opus-4-6-thinking`(+variants, `no-think/agy/*`, **but claude ids didn't route**); **`agy/claude-sonnet-4.6` (dot) invalid**; image ids not chat |
| `antigravity` | oauth | ✅ step 8 | **serving**; `antigravity/gemini-3.1-flash-lite`; `antigravity/gemini-3-flash`, `gemini-3.5-flash-lite`, `gemini-3.8-flash-tiered`, `gemini-4-hydrogen-sonar`, `gemini-4-hydrogen-*`; **no claude**; `antigravity/gemini-nano-banana-3`, `*-image`, `gemini-3.1-flash-image` image; **not** `antigravity/claude-opus-4.6-thinking` |
| `freeaiapikey` | apikey | ✅ step 9 | **serving**; `freeaiapikey/anthropic/claude-opus-4.7`; ~18 s; 42 live: `claude-opus-4.8`, `claude-opus-5`, `claude-opus-5.5`, `claude-sonnet-5`, `claude-sonnet-5.5`, `claude-fable-5.1`, `MoonshotAI/kimi-k3*`, `openai/gpt-5.6-sol`, `openai/gpt-6-sol`, `openai/gpt-6-Astra`, `openai/gpt-6.1-sol`, `openai/gpt-6.2-sol`, `openai/gpt-6-Sol`, `faik/*` alias; not on cooldown reference day |
| `kiro` (Amazon Q / CodeWhisperer) | oauth (Google import) | ❌ quota | `kiro/auto`, `kiro/claude-sonnet-4.5`, `kiro/claude-haiku-4.5`, `kiro/deepseek-3.2`, `kiro/minimax-m2.1`, `kiro/minimax-m2.5`, `kiro/glm-5`, `kiro/qwen3-coder-next`, `*-low/-medium/-high`, `no-think/kiro/*`, `kr/*`; `kiro/auto` verified working when quota available; **quota exhausted today, reset ~23 m**; `tos: avoid` (excluded from `auto/*`; explicitly add); `KIRO_CREDIT_PRICE_USD`, `KIRO_OAUTH_CLIENT_ID`, `KIRO_USER_AGENT`, `KIRO_VERIFY_FULL_CRC`, `KIRO_REQUIRE_CREDITS`; profile ARN / connection id; `operatorDisabledAt` check + `PATCH isActive=true` |
| `codex` | oauth | ❌ quota | `codex/gpt-5.6-terra`, `gpt-5.6-luna`, `gpt-6-luna`, `gpt-reserve`, `codex-auto-review`, `*-image`, `gpt-image-*`, `transcribe`, `gpt-6.1-sol-image`, …; **all codex accounts quota exhausted ~21 h**; `cx/*`,`cxa/*` aliases; ChatGPT account; `CODEX_OAUTH_CLIENT_ID`; `features.apps=false` for CLI |
| `ollama-cloud` | apikey | ❌ no credits | **connected; full 38-id live catalog** (`gpt-oss:20b`, `gpt-oss:120b`, `kimi-k2.6`, `kimi-k3`, `glm-5.1`, `glm-5.2`, `glm-5.3`, `deepseek-v4-flash`, `deepseek-v4-pro`, `deepseek-v4.1-flash`, `mistral-large-4`, `minimax-m3`, `gemma4:31b`, `nemotron-3-*`, `muse-spark-open`, `hy4`, `beam`, `ergo`, `inkling-2-small`, `mimo-v2.6-*`, `kimi-k2.7-code`, `clef`, `kimi-k3*`); **every tested id returns `Add usage credits or subscribe`**; `clef:27b` decision-model; connection test passes; `importFreeModelsOnly=true` restored; `ollamacloud/*` alias; add credits then rescan |
| `opencode-zen` | apikey | ❌ paywall | **connected; ~100+ live ids** incl. `qwen3.5-plus`, `qwen3.6-plus`, `gpt-5.4`, `gpt-5.1-codex`, `claude-sonnet-4-6`, `claude-*`, `kimi-k2.7-code`, `glm-5.3`, `deepseek-v4.1-flash`, `mimo-v2.6-*`, `big-pickle`, `*-free`, `mimo-v2.6-flash-free`, `deepseek-v4.1-flash-free`, `gpt-5.6-sol`, `gpt-5.5`, `gpt-5.3-codex`, `kimi-k3`, `minimax-m3`, `mimo-v2.6-pro`, …; paid ids `[403] Model access is disabled. Change model`, `[402] billed from your balance`; free `*-free` + `big-pickle` cooling down; `importFreeModelsOnly=true` restored; rescan if balance/access changes |
| `freebuff` | oauth | ❌ `[410] version check not fixed` | connected + `/freebuff/session` + provider test `valid`, but **every `freebuff/*` chat `[410]`.** **Full provider message:** `This version of Freebuff is out of date. Update to the latest version to keep coding: restart the CLI (or run npm install -g freebuff@latest), or restart Freebuff Desktop to update it (or download it again from https://freebuff.com/desktop). (reset after 24h)`. Cooldown = **connection `rate_limited_until`**, `retry_after`, `reset_at = lastErrorAt + 24h`, `model_cooldown`, `model_not_found`; `model-cooldowns` empty; `POST /api/resilience/reset`; `omniroute resilience reset`. **14 `/v1/models`** incl. `anthropic/claude-fable-5-*`, `*-low/-medium/-high/-xhigh/-max`; original `syncedAvailableModels` **9** `freebuff/*`: `deepseek/deepseek-v4-flash`, `deepseek/deepseek-v4-pro`, `openai/gpt-5.6-luna`, `minimax/minimax-m3`, `mimo/mimo-v2.5`, `z-ai/glm-5.2`, `crof/kimi-k3-eco`, `anthropic/claude-fable-5`, `meta/muse-spark-1.2-contributor`. **Real Freebuff `0.2.38`** (`npm i -g freebuff@latest`, `freebuff doctor`, restart session, `Say OK→OK`); **OmniRoute re-login** `GET /api/oauth/freebuff/device-code` + `POST /api/oauth/freebuff/poll` succeeded; still `[410]`. **All OmniRoute Freebuff patches tested + reverted** (`x-freebuff-client-version`, `CODEBUFF_CLI_VERSION`, `x-freebuff-*`, `User-Agent`, `MODEL_TO_AGENT`, model registry/sync, `validation`, `44860`, `64847`, `5761`, `65718`, `34386`); baseline restored. **Remaining server check:** private `CodebuffAI/freebuff-private`; which version field/header/body + minimum; `reset_at`. Workaround: Freebuff CLI / Freebuff Desktop; no `freebuff` in `resilient-failover`. Full detail in `AGENTS.md`. |
| `chutes` | apikey | ❌ no credits | connected; ~25+ chat ids incl. `chutes/google/gemma-4-26B-A4B-it-TEE`, `chutes/Qwen/*`, `chutes/Qwen4-*`, `chutes/Qwen3*`, `chutes/deepseek-ai/*`, `chutes/dealignai/*`, `chutes/zai-org/*`, `chutes/moonshotai/*`, `chutes/thinkingmachines/*`, `chutes/Amazon-FMR/*`, `chutes/meta*`, `chutes/moonshotai/Kimi-K3-TEE`, `chutes/Ergo-TEE`, `chutes/Inkling-2-Mini-TEE`, `chutes/…TEE`; `[402]` no usage credits; reset ~1 m observed; fund then rescan |
| `zed-hosted` | ? | ❌ none | active connection; **no live models**; verify auth + `sync-models` + plan |

**Other always-supported providers** (connect if you have keys): `cfp`, `ddgw`, `dva`, `google`, `gc`, `mmcode`, `superlogical`,
`tday`, `scalekit`, `searchapi`, `sicex`, `stalkchain-data`, `worktable`, `looot`, `pathista`, `pageree`, `marcora`, `levea`,
`mintlify`, `cloudflare`, `firecrawl`, `supabase`, `slack`, `atlassian`, `stripe`, `linear`, `gitlab`, `expo`, `postman`, `figma`,
`context7`, `sentry`, `huggingface`, `vercel`, etc. — OmniRoute catalog ~407; don't enable hundreds into combo; test first.

**Retired triggers in DB**: `felo-web`, `qwen-web`, `chatgpt-web`/`cgpt-web`, `microsoft-designer-web`. **Catalog excludes** unusable `auto`… keep `AUTO_COMBO_KEYLESS_TRANSPORT_GATE=true`.
**Copilot history**: `model_picker_enabled===false` filter in `open-sse/services/githubCopilotModels.ts` returned empty live
catalog + static fallbacks (`gpt-5.6-terra` etc. `model_not_supported`); **fixed** (§9); `operatorDisabledAt`/`autoDisabledAt`/
`banDisabledAt` cleared with `PATCH isActive=true`. `github/claude-haiku-4.5` `model_not_supported` = **plan entitlement**,
not the picker filter.

---

## 5. `resilient-failover` combo — exact reproduction (rebuilt 2026-12-10; current membership/order re-verified 2026-12-11)

- Combo `name=resilient-failover`, `strategy=priority`, id reference `eaee2d37-67ff-4d2b-99fd-230236ea9662`
  (**find id on new PC via `GET /api/combos`** matching name; pass as `COMBO_ID`). 9 models; original 14-step note superseded;
  old invalid ids removed. Verify `GET /api/combos`, `GET /api/combos/<id>`, `storage.sqlite`, **not** docs.

**Payload** (`PUT /api/combos/<id>`; `models` list of `"provider/model"` **strings**; name+strategy; OmniRoute rewrites
entries to `{id,kind,model,providerId,weight}`; auto-generated `resilient-failover-model-N-…` ids):
```json
{
  "name": "resilient-failover",
  "strategy": "priority",
  "models": [
    "kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "aihorde/koboldcpp/Llama-3.2-3B-Instruct",
    "openrouter/openrouter/auto",
    "gemini/gemini-3.1-flash-lite",
    "grok-cli/grok-4.7",
    "github/gpt-4.1",
    "agy/gemini-3.1-flash-lite",
    "antigravity/gemini-3.1-flash-lite",
    "freeaiapikey/anthropic/claude-opus-4.7"
  ]
}
```
**Verified on reference:** `resilient-failover` → 200 `OK`, served model shown (step-1 kilocode served when healthy),
`X-OmniRoute-Compression: stacked; source=default`, `X-OmniRoute-Combo-Trace`, `X-OmniRoute-Cache`, `X-OmniRoute-Context-Window`.
**Re-scan on THIS PC first** (provider accounts/quota differ): run rescan script below; replace `CHAIN`; keep only
`ok==true`. **Fallback order** preserves original but any working verified provider order is acceptable; put cheap/fast
(`openrouter`, `antigravity`, `agy`, `gemini`, `github`) first only after verifying. `order preserved`. Reset breakers:
`omniroute resilience reset --provider <p> --all-cooldowns --yes`.

### Rescan script (also in `rebuild_combo.py`, `scan` mode + `test_candidates` pattern)
```python
import json, time, urllib.request, urllib.error, os
KEY = open(os.path.expanduser('~/.omniroute/.api-key.txt')).read().strip()
BASE = 'http://127.0.0.1:20128'

def req(path, method='GET', payload=None, timeout=90, v1=False):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + ('/v1' if v1 else '') + path, data=data, method=method,
        headers={'Authorization':'Bearer '+KEY,'Content-Type':'application/json'})
    return urllib.request.urlopen(r, timeout=timeout).read().decode()

def test(model, timeout=90, attempts=2):
    payload={'model':model,'messages':[{'role':'user','content':'Reply with the single word OK.'}],
             'max_tokens':256,'stream':False,'temperature':0}
    last=None
    for _ in range(attempts):
        t0=time.time()
        try:
            b=json.loads(req('/chat/completions','POST',payload,timeout=timeout,v1=True))
            msg=(b['choices'][0].get('message') or {})
            c=msg.get('content') or ''
            if isinstance(c,list): c=''.join(p.get('text','') for p in c if isinstance(p,dict))
            if c.strip(): return {'model':model,'ok':True,'ms':int((time.time()-t0)*1000),'reply':c.strip()[:50]}
            last={'model':model,'ok':False,'err':'empty content (check max_tokens vs reasoning)'}
        except urllib.error.HTTPError as e:
            last={'model':model,'ok':False,'code':e.code,'err':(e.read().decode() if e.fp else '')[:180]}
        except Exception as e: last={'model':model,'ok':False,'err':str(e)[:180]}
        time.sleep(1.5)
    return last

# enumerate active providers + a candidate model per provider
providers=json.loads(req('/api/providers')); ps=providers.get('providers') or providers.get('connections') or providers
ps=ps if isinstance(ps,list) else list(ps.values())
catalog=json.loads(req('/v1/models',timeout=60,v1=True)).get('data') or []
by={}
for m in catalog:
    mid=m.get('id','')
    if '/' in mid: by.setdefault(mid.split('/',1)[0], mid)

results=[]
for p in ps:
    if not isinstance(p,dict) or not (p.get('isActive') or p.get('is_active')): continue
    name=str(p.get('provider') or p.get('name') or p.get('type') or p.get('id'))
    cand=by.get(name)
    if not cand:
        cand=next((i for i in by for _ in [0] if i.startswith(name+'/')), None)
        cand=next((m['id'] for m in catalog if m.get('id','').startswith(name+'/')), None)
    if not cand: results.append({'provider':name,'ok':False,'err':'no model'}); print('SKIP',name); continue
    print('TEST',name,cand); r=test(cand); r['provider']=name; results.append(r)
    print('OK  ' if r.get('ok') else 'FAIL', name, str(r.get('reply') or r.get('err') or r.get('code'))[:90])

working=[r for r in results if r.get('ok')]
print('WORKING',len(working),'/',len(results))
for r in working: print(' ',r['model'] if 'model' in r else r.get('cand'),'-> OK')
for r in results:
    if not r.get('ok'): print('FAIL',r['provider'],str(r.get('err') or r.get('code'))[:100])
with open('/tmp/provider_scan.json','w') as f:
    json.dump(results,f,indent=1)
```
Test individual ids first: `test('provider/model')`. **Empty `content`** on reasoning models (nemotron, gemini-3.1-flash-lite,
kilocode) can mean output tokens went to reasoning; retest with `max_tokens=256`, simple prompt before calling a provider dead.

---

## 6. Feature flags + settings — exact live configuration on reference

Persistent in DB. `PATCH /api/settings` with Bearer key; `PUT /api/settings/compression`; `GET/PUT /api/settings/feature-flags`.
`omniroute policy`, `omniroute resilience`, `omniroute config`. **Restart not usually needed** — most flags read live;
some require `systemctl --user restart omniroute.service`; check `requiresRestart` from the flag API.

### Core feature flags `key_value.feature_flags` (reference=true)
- `FLUSH_EMPTY_RETRY_ENABLED`=true — retry reasoning-only/empty turns up to `STREAM_RECOVERY.EMPTY_TURN_RETRY_MAX=4`.
- `EMPTY_STREAM_SIBLING_RECOVERY_ENABLED`=true, `STREAM_RECOVERY_ENABLED`=true, `STREAM_READINESS_STALL_RETRY`=true
  (stop Claude Code deaths on nemotron empty turns; `FLUSH_EMPTY_RETRY_*`, `EMPTY_TURN_RETRY_MAX`; `stream-recovery`).
- `AUTO_COMBO_KEYLESS_TRANSPORT_GATE`=true (keep browser-backed noauth providers out of auto combos; prevent 502s)
- `REQUIRE_API_KEY`=false (unit) / `REQUIRES_API_KEY` also checked; **`/v1` still rejects no key**. LAN needs true.
- `mcpEnabled`=true (settings; `mcpTransport`="streamable-http"; **single transport**; `GET /api/mcp/status.scopesEnforced=false` reference)
- `a2aEnabled`=true
- `RADAR_ENABLED`=true **+** `radar_settings.opt_in=1` (both gates; `RADAR_*`; feeds `https://radar.omniroute.online`;
  `radar_feed_cache`, referrals; offers/intel need encrypted `supporter_key_encrypted`; `omniroute radar`; dashboard `/dashboard/radar`)
- `CLAUDE_CODE_SYNC_PLUGINS_MCP_TIMEOUT_MS`, `MCP_*` are Claude Code env, not OmniRoute; see §7.
- Other `databaseSettings` (30+): callLogs, detailedLogsEnabled, granularity, semanticCache*, quotaSnapshots, …
- `setupComplete`, `requireLogin`, `password`(bcrypt), `setupCompleteOnce`, `model_sync_last_run`, `modelAliases`, `mitmAlias`, `proxyConfig`.
- **Not implemented**: `A2A pushNotifications=false` hardcoded; `tasks/pushNotificationConfig/*` absent. Use `/api/webhooks`.

### Compression `key_value.compression` — ENABLED `defaultMode="standard"`, `preserveSystemPrompt=true`(always)
```json
PUT /api/settings/compression
{ "enabled": true, "defaultMode": "standard" }
```
- `enabled=true`, `defaultMode="standard"`, `preserveSystemPrompt=true`, `preserveSystemPromptMode="always"`, `autoTriggerMode="lite"`, `autoTriggerTokens=0`, `cacheMinutes=5`, `comboOverrides={}`, `activeComboId=null`, `stackedPipeline=[rtk/standard,caveman/full]`.
- `defaultMode`: `off|lite|standard|aggressive|ultra|rtk|codex-responses|omniglyph|stacked`; applied plan echoes
  **`X-OmniRoute-Compression`**; standard runs stacked RTK→Caveman (`stacked; source=default`).
- **12 engines**: Session-Dedup, CCR, Lite, RTK, Responses Tool Output, Headroom(GCF), Relevance, Caveman, Aggressive,
  LLMLingua-2 (MobileBERT ONNX), Ultra, OmniGlyph. Presets Lite ~15% / Standard ~30% / Aggressive ~50% / Ultra ~75% /
  RTK 60–90% / Stacked 78–95%; Caveman+RTK ~30%; token reduction often 60–90% on verbose tool output.
- **Precedence**: per-request `x-omniroute-compression` header > combo `comboOverrides` + `activeComboId` > named profile >
  adaptive/auto-trigger `autoTriggerTokens` + `cacheMinutes` > panel default `enabled`+`defaultMode` > off.
- `cavemanConfig`: `enabled`, `compressRoles`, `skipRules`, `minMessageLength`, `preservePatterns`.
- `mcpAccessibility`: `enabled`, `maxTextChars`, `collapseThreshold`, `collapseKeepHead`, `collapseKeepTail`, `minLengthToProcess`.
- CLI `omniroute compression`, `omniroute context-eng`. Verify `curl …/v1/chat/completions -i` header + `claude --print`.
- Configure **`PUT`** not PATCH; root `/api/compression` has no root route; `GET/PUT` `/api/settings/compression`.

### Webhooks (replaces unimplemented A2A push)
```bash
# POST /api/webhooks   {"name":"...","url":"https://receiver/...","events":["*"],"secret":...}   → id + secret
# POST /api/webhooks/<id>/test   → delivered:true ; verify X-Webhook-Signature: sha256=<hmac(secret,rawBody)>
```
Events: `request.completed`, `request.failed`, `quota.exceeded`, `provider.exhausted`, `proxy.*`, `token.refresh_failed`,
`test.ping`, `*`. **SSRF guard**: loopback/private `blocked_private` unless `OMNIROUTE_ALLOW_PRIVATE_PROVIDER_URLS=true` + restart.
Secrets shown unmasked only in `GET /api/webhooks/<id>` (list masks); **don't print them**. HMAC `sha256=<hex HMAC-SHA256(secret, rawBody)>`.
Reference has a temporary `https://webhook.site/<uuid>` placeholder webhook id `c79cf474-…`, events `["*","token.refresh_failed"]`;
**replace with your receiver**. Webhook dispatcher `POST /api/webhooks`, `omniroute webhooks`; verified on reference.

---

## 7. Wire your **OpenCode** (+ Claude Code + Codex) to OmniRoute

### 7a. OpenCode — `~/.config/opencode/opencode.json` (JSONC! comments allowed; don't `json.load` raw; back up first)
**Official path:** `omniroute setup opencode --auth` (installs bundled `@omniroute/opencode-plugin`, registers provider,
runs `opencode auth login --provider omniroute` interactively; `--non-interactive`, `--base-url`, `--remote`,
`--provider-id`, `--display-name`, `--allow-container-write`; supersedes `@omniroute/opencode-provider`). If editing
by hand, merge only the keys needed, preserving existing config.

**Provider + model + MCP merge** (key read from file; `mcp add` CLI shown below safer):
```jsonc
{
  // provider
  "provider": {
    "omniroute": {
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "http://127.0.0.1:20128/v1",
        "apiKey": "sk-…from ~/.omniroute/.api-key.txt…"   // or run `opencode auth login`
      },
      "models": { /* model list; live catalog injected by @omniroute/opencode-plugin */ }
    }
  },
  // default models — note `omniroute/` prefix in OpenCode
  "model": "omniroute/resilient-failover",
  "small_model": "omniroute/resilient-failover",
  // skills
  "skills": { "paths": ["./skills"] },                       // global ~/.config/opencode/skills always loaded
  "plugins": ["github:vercel/vercel-plugin"],                // optional; reference uses it (supplies `vercel` MCP + skills)
  // MCP
  "mcp": {
    "servers": {
      "omniroute": {
        "type": "remote",
        "url": "http://127.0.0.1:20128/api/mcp/stream",
        "headers": { "Authorization": "Bearer sk-…from ~/.omniroute/.api-key.txt…" }
      }
      // optional reference servers (not OmniRoute): github, microsoft-learn, playwright, chrome-devtools, vercel,
      //   laravel-boost-sandbox …  (see appendix)
    }
  }
}
```
**CLI registration** (reads key in-shell; `--global` **before** `--`; no `--shell=bun`…):
```bash
KEY=$(cat ~/.omniroute/.api-key.txt)
opencode mcp add omniroute --global --url http://127.0.0.1:20128/api/mcp/stream --header "Authorization=Bearer $KEY"
opencode mcp list                       # expect omniroute connected (+ any others)
opencode run "call omniroute_get_health; print only its status"    # verify real tool call
```
**OpenCode MCP facts**: `mcp list`, `mcp add`, `mcp auth`, `mcp logout`; config `mcp.servers`; `type remote|local`; local
`command` array; `--env`, `--header name=value`; `--global`. Beware stray project `opencode.json` shadowing global;
`TAB=`/order issues are shell, not config. `json.load` fails on JSONC — use CLI or strip comments.

### 7b. Claude Code — `~/.claude/settings.json` (back up; don't clobber harness hooks or `settings.local.json`)
**Register MCP:** `claude mcp add --scope user --transport http omniroute http://127.0.0.1:20128/api/mcp/stream
--header "Authorization: Bearer $(cat ~/.omniroute/.api-key.txt)"`; verify `claude mcp list`; call `omniroute_get_health`.
(Claude Code **2.1.345** has **`claude mcp login`**, not `claude mcp auth`; OAuth MCPs are driven via SDK `mcp_authenticate`, see appendix.)
**Required env** (set in `env`, key read from `~/.omniroute/.api-key.txt`; `model` top-level **must equal** `env.ANTHROPIC_MODEL`
or Claude Code tries unsupported models and 400s):
```jsonc
{
  "env": {
    "ANTHROPIC_BASE_URL": "http://127.0.0.1:20128",
    "ANTHROPIC_AUTH_TOKEN": "sk-…",                    // $(cat ~/.omniroute/.api-key.txt)
    "ANTHROPIC_MODEL": "resilient-failover",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "resilient-failover",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "resilient-failover",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "resilient-failover",
    "ANTHROPIC_SMALL_FAST_MODEL": "resilient-failover",
    "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY": "1",
    "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "16384",
    "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "1000000",
    "CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT": "1",
    "MAX_THINKING_TOKENS": "8192",
    // recommended additions on slow MCPs
    "MCP_TIMEOUT": "120000", "MCP_TOOL_TIMEOUT": "120000", "MCP_CONNECT_TIMEOUT_MS": "60000",
    // `CLAUDE_CODE_SYNC_PLUGINS_MCP_TIMEOUT_MS`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `DISABLE_TELEMETRY`
  },
  "model": "resilient-failover",
  "autoCompactWindow": 1000000,
  "modelPicker": {
    "replaceBuiltInOptions": true,
    "options": [/* populated from every current GET /v1/models id; snapshot count 3262 */]
  }
  // `permissions.defaultMode` is optional and NOT currently set on reference; only `permissions.allow` exists.
  // For explicitly authorized headless calls, use `claude --print --permission-mode bypassPermissions …`.
}
```
**Skill + agents mirrors:** `~/.claude/skills/omniroute/SKILL.md` (contents = `omniroute-skills.md`), `~/.claude/agents/omniroute.md`
(operator agent); `~/.claude/skills/omni-*`, `cli-*`, `config-*`, `ponytail`, `config-gc`, `config-health`, `omniroute`…
**Hooks** on reference are managed by external harness `~/.local/share/harness/` + enabled plugins — **don't
overwrite**; `settings.local.json`, if present, is harness-managed (currently **not present**). **Currently verified
12 event types** in shared `hooks`; **`Stop` = 1 matcher group**, `StopFailure` = 1, `UserPromptSubmit` includes
harness + `engineering-skills`, `PostToolUse` includes agent-messages; not “12 Stop/SessionStart hooks.”
`~/.claude/mcp-needs-auth-cache.json`, `~/.claude/.credentials.json` (`mcpOAuth`, plus `ANTHROPIC_*`?) hold OAuth;
permissions `allow` currently verified, `deny`/`defaultMode` not asserted. `GITHUB_PERSONAL_ACCESS_TOKEN` and app keys
are not currently added. **No secrets in printed output.**
**Diagnostic**: `claude --debug-file …`; **context pressure** — on heavily loaded machines baseline session injection can
approach/exceed the model window; `claude` prints `Prompt is too long` + `reactive-compact` failure / `Autocompact is
thrashing`; `summarization produced empty response`. **Measured `A_full~529k`, `--disable-slash-commands~118k`
(~411k skills listing; ~387 user skills + ~62 plugins; my 46 added), no-MCP~65k (~56k tool schemas; ~28 servers),
minimal~1.4k; remaining~60k hooks/system/AGENTS/memory.** `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1000000` **in `settings.json.env` only on reference**;
top-level `autoCompactWindow`, current process env, shell rc/profile additions are **not currently set**; **not sufficient alone**;
actual per-model context clamps (`github/gpt-4.1` 128k; `resilient-failover`
~256k; OmniRoute `stacked` helps server-side, not local injection); `github/gpt-4.1` `~348k > 128k`; process env overrides;
`CLAUDE_CODE_DISABLE_UNKNOWN_MODEL_WINDOW_ENFORCEMENT=1`; `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, `MAX_THINKING_TOKENS` don't
help. **Recovery:** `/clear`, `claude --disable-slash-commands`, `--strict-mcp-config --mcp-config
'{"mcpServers":{}}'`, `--bare`, `claude-omniroute-light`, `claude-omniroute-light --model antigravity/gemini-3.1-flash-lite`,
trim skills/plugins/MCP with approval, read/chunk smaller, shorter session, no huge outputs. **`claude-omniroute-light`**
= `~/.local/bin`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1M`, `--disable-slash-commands`, `--strict-mcp-config`, `omniroute`
only (`~/.claude/omniroute-only-mcp.json`, mode 600; secret not printed); verified `omniroute_get_health`, version
`3.8.55`, combo step2. **`antigravity/gemini-3.1-flash-lite`** verified full session. Trivial `say ok` alone insufficient.
**`claude-omniroute-lean`** = recommended middle path; `~/.local/bin`; snapshot `enabledPlugins`, restore byte-identical
on `EXIT`, disable measured `trim_big` contributors **only**: `data-engineering`, `huggingface-skills`, `vercel`, `expo`,
`postman`, `figma`, `cloudflare`, `stripe`, `slack`, `atlassian`, `sentry`, `superpowers`, `mattpocock-skills`,
`plugin-dev`, `atomic-agents`; **keep skills + OmniRoute + MCP + slash**; `CLAUDE_CODE_AUTO_COMPACT_WINDOW=1M`. Verified
my check + `omniroute`, `omni-auth`, `cli-mcp`, `ponytail`. Measured `baseline_full in=519683`, `trim_big in=84743`,
`trim_small in=309007`, restored **62**. `astronomer-data` (provided by `data-engineering`); `superpowers` 30 +
`mattpocock-skills` 38 + `data-engineering` 35 etc. **Concurrent sessions would see trimmed settings while running;
nothing permanently deleted; re-enable easily.**

### 7c. Codex CLI — `~/.codex/config.toml` (back up; verify TOML)
```toml
model = "resilient-failover"
model_provider = "omniroute"

[model_providers.omniroute]
name = "OmniRoute"
base_url = "http://127.0.0.1:20128/v1"          # was stale 20199 shim; not OpenAI auth
env_key = "OMNIROUTE_API_KEY"
requires_openai_auth = false

[features]
apps = false                                    # skip ChatGPT-login MCP apps; avoid 401 refresh errors

[mcp_servers.omniroute]
url = "http://127.0.0.1:20128/api/mcp/stream"
bearer_token_env_var = "OMNIROUTE_API_KEY"
# startup_timeout = "60s"  (if supported by installed Codex; verify `codex mcp add --help` / version)
```
Register CLI: `codex mcp add omniroute --url http://127.0.0.1:20128/api/mcp/stream --bearer-token-env-var OMNIROUTE_API_KEY`
(`codex mcp list|get|remove|login|logout`; `-c key=value` overrides). Set `OMNIROUTE_API_KEY` persistently reading from
`$(cat ~/.omniroute/.api-key.txt)` in bashrc/profile + `~/.config/environment.d/omniroute.conf`, then re-login/new shell.
Codex has built-in `mcp_servers` for other servers; `features.apps=false`. Verified reference `codex exec` **needs**
`--dangerously-bypass-approvals-and-sandbox --skip-git-repo-check` for tool calls or Codex's own read-only sandbox cancels
MCP; `codex exec` returns `CODEX_OK`-style output. Skills `~/.codex/skills`. Model `resilient-failover`, not stale `unc/…`.
**ChatGPT Desktop app** ≠ OmniRoute; it's OpenAI's Electron wrapper; use `codex` CLI.
**MCP tool printing**: `codex` prints tools; real call verify `omniroute get_health`.

### Other CLI clients (optional reference)
`omniroute run claude|codex|aider|goose|opencode|qwen|gemini`; `omniroute launch claude`; `omniroute launch-codex`;
`omniroute fcc-claude`; `omniroute configure <cli>`; `omniroute setup <cli>` (claude, codex, zcode, droid, openclaw, agent,
cline, kilocode, cursor, antigravity, kiro, hermes, kiro, qwen, opencode, aider, forge, grok, roo, … 30+); Cline, Cursor,
Zed, Continue, Roo, Copilot, Kilocode… all point `baseURL`/`base_url`/`apiKey` at OmniRoute `/v1` + key + `resilient-failover`.
**Tokenized alias** `/vscode/<KEY>/...` for clients that can't send headers. **Gateway mode** Claude Code
`CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY`. **Never** print key in `claude mcp add` output logs; it shows `[REDACTED]`.

---

## 8. OmniRoute **agent skills — ALL 46**, correctly + completely

Source of truth on live server: **`GET /api/agent-skills`** (46; `rawUrl`→GitHub `cheaper-inference/OmniRoute`
`skills/<id>/SKILL.md`, `githubUrl`; `category`/`area`; `isEntry`; `isNew`; `endpoints`); per-skill `GET
/api/agent-skills/<id>`, `GET /api/agent-skills/<id>/raw`; **GitHub fallback**
`https://raw.githubusercontent.com/cheaper-inference/OmniRoute/refs/heads/main/skills/<id>/SKILL.md`. Content header
`<!-- generated by src/lib/agentSkills/generator.ts; manual edits will be overwritten -->`. Skills have `name` + `description`
frontmatter; `name`==id; descriptions auto-truncated to 2048 in some hosts.

### The 46 ids (copy all; canonical 45 + external 1)
**API `omni-*` (23, canonical):** omni-auth, omni-providers, omni-models, omni-combos-routing, omni-api-keys, omni-usage-logs,
omni-budget, omni-settings, omni-proxies, omni-cache, omni-compression, omni-context-rtk, omni-resilience, omni-cli-tools,
omni-tunnels, omni-sync-cloud, omni-db-backups, omni-webhooks, omni-mcp, omni-agents-a2a, omni-version-manager, omni-inference,
omni-github-skills.
**CLI `cli-*` (21, canonical):** cli-serve, cli-health, cli-providers, cli-keys, cli-models, cli-chat, cli-routing,
cli-resilience, cli-compression, cli-contexts, cli-cost-usage, cli-mcp, cli-a2a, cli-tunnel, cli-backup-sync, cli-policy-audit,
cli-batches, cli-eval, cli-plugins-skills, cli-setup, cli-skill-collector.
**Config (1, canonical):** config-codex-cli (Codex→OmniRoute `config.toml`, **7 named profiles**, env vars, verify; OS Linux/
macOS/Windows; set `OMNIROUTE_API_KEY`, `base_url`, `env_key`, `requires_openai_auth=false`, `model`, `features.apps=false`).
**External (1):** ponytail (MIT, `github.com/DietrichGebert/ponytail`; YAGNI/minimal-solution; `lite|full|ultra`; not counted
in OmniRoute coverage). **OmniRoute `omni-*` skills reference API/CLI; `cli-*` reference CLI; `omniroute skills` runtime
registry separate.**

### Install to EVERY agent-skills root
- `~/.claude/skills/` — Claude Code (+ `~/.claude/agents/omniroute.md`; `~/.claude/skills/omniroute/SKILL.md`)
- `~/.config/opencode/skills/` — OpenCode (+ `~/.config/opencode/prompts/agents/omniroute.txt`; `skills.paths` `./skills`;
  `~/.agents/skills`, `~/.config/agents/skills`, project `.opencode/skills`, `.agents/skills`, `.claude/skills` compatibility per version)
- `~/.codex/skills/` — Codex
- `~/.agents/skills/` — AgentSkills shared convention
- **OmniRoute server coverage**: `<omniroute-package>/dist/skills/<id>/SKILL.md`; `computeCoverage()` reads `<cwd>/skills`
  relative to server process cwd (`~/.config/systemd`? verify `/proc/<pid>/cwd`; reference `…/omniroute/dist`); created
  additive (root); harmless but **lost on `omniroute update`**.
- Reference `scripts/skills/generate-agent-skills.mjs` (`check:agent-skills-sync`) **not shipped** in installed npm package;
  no bundled `skills/` in npm; content fetched from live `/raw` + GitHub fallback.

### Sync (portable script `sync_omniroute_agent_skills.py` in this folder)
```bash
python3 sync_omniroute_agent_skills.py      # reads ~/.omniroute/.api-key.txt; writes all 46 into 4 harnesses + staged export
# server-side coverage (optional, needs root):
OMNIROOT=$(npm root -g)/omniroute          # find actual path
# cp -a ~/.omniroute/skills-export/. "$OMNIROOT/dist/skills/"   (with sudo/pkexec; mkdir -p first; verify pwd of server)
curl -sS -H "Authorization: Bearer $(cat ~/.omniroute/.api-key.txt)" \
  http://127.0.0.1:20128/api/agent-skills/coverage
```
**Expected `GET /api/agent-skills/coverage`:** `api 23/23 · cli 21/21 · config 1/1 · totalSkills=45` (+`ponytail` external);
`generatedAt`. **Nothing pre-existing is overwritten** — custom `omniroute`, `config-gc`, `config-health`, `ponytail`… safe;
re-runnable. **Discovery verify:** `claude --print "is skill omni-auth available?"`, `opencode run …`, `codex exec …`;
fresh session startup; no session restart inside an already-running one; check `name`/`description`, no secrets.
**Real `omniroute` skill** content = `omniroute-skills.md` in this folder; mirrors Claude + OpenCode byte-identical;
**don't** shadow custom skill; don't strip secrets from printed keys; keep AGENTS + skill in sync with DB.

### Separate runtime registry `omniroute skills` (don't confuse)
`list`, `get <id>`, `install <file|url>`, `enable`, `disable`, `delete`, `execute`, `executions`, `skillssh`, `marketplace`;
type `sandbox|builtin|custom|hybrid|skillssh`; `hybrid`; `SKILL.md` sandbox vs builtin vs custom; `cli-skill-collector`
(scan installed CLI coding tools, search GitHub skills, scan for malware/hardcoded secrets, heuristic score, install to
Hermes/Claude/Gemini/OpenCode; **ask before installing**; `omni-github-skills`); `omniroute packs`, `omniroute plugin`.
Reference registry **empty**; nothing installed from marketplace/skillssh without approval.

---

## 9. Patches to the installed package + re-apply after update

**Rule:** don't edit `/usr/lib/node_modules/omniroute` (npm; changes lost on `omniroute update`); only explicitly requested,
reversible patches. **Re-apply after `omniroute update`.** Backup `omniroute backup` + copy patched files.

### GitHub Copilot `model_picker_enabled` live-discovery fix (reference applied; version 3.8.55; `pkexec`/`sudo`)
```bash
OMNI="$(npm root -g)/omniroute"; echo "$OMNI"
# 1) source
grep -n "model_picker_enabled === false" "$OMNI/open-sse/services/githubCopilotModels.ts" || echo source-ok
pkexec sed -i '/if (item\.model_picker_enabled === false) return false;/d' \
  "$OMNI/open-sse/services/githubCopilotModels.ts"
# 2) compiled chunk (name can vary per build; verify! find grep target first)
C="$OMNI/dist/.build/next/server/chunks/1438.js"
grep -o 'model_picker_enabled' "$C" | head -3 || echo check-other-chunks
pkexec sed -i 's/||!1===a\.model_picker_enabled//g' "$C"
#   (grep across dist/.build/next/server/chunks to find `model_picker_enabled` filter; do NOT patch chunks/57705.js —
#    it has a legitimate `!0===…model_picker_enabled` check in selection-mode heuristics. Older notes naming chunks
#    `_01-d_kutmai-n._.js` / `src_lib_oauth_1s28c-sys4ki0._.js` are STALE.)
```
Then restart service. **Re-enable connection + default:**
```bash
KEY=$(cat ~/.omniroute/.api-key.txt); PID=<provider-id-for-github>
curl -sS -m 30 -X PATCH -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  "http://127.0.0.1:20128/api/providers/$PID" \
  -d '{"isActive":true,"defaultModel":"github/gpt-4.1"}'
```
`PATCH isActive=true` clears `operatorDisabledAt`, `autoDisabledAt`, `banDisabledAt` (`applyOperatorActivationIntent`).
**Verify:** `GET /api/providers/$PID/models` >0, `GET /v1/models` `github/*`, `POST /api/providers/$PID/test` `valid:true`,
`github/gpt-4.1` + `github/gpt-4.1-2025-04-14` → 200; `github/claude-haiku-4.5` `model_not_supported`=plan; set pricing 0.
Root cause: Copilot API returned `model_picker_enabled=false` for **all** models; unfiltered list → proper catalog;
fallback list `gpt-5.6-terra` etc. would `model_not_supported`.
### Additive `dist/skills` (OmniRoute agent skills coverage) + patches lost on update; re-run sync.

---

## 10. `omniroute` custom skill + agents (machine-readable guidance)

- **Skill** `~/.claude/skills/omniroute/SKILL.md` (this folder's `omniroute-skills.md`), mirror
  `~/.config/opencode/skills/omniroute/SKILL.md`, name `omniroute`, description `Use OmniRoute v3.8.55 …`; verify + corrected.
- **Agent** `~/.claude/agents/omniroute.md`, `~/.config/opencode/prompts/agents/omniroute.txt`; name `omniroute`; role
  operator for lifecycle, providers, combos, keys, quotas, routing, compression, MCP/A2A, remote, headless, CLI wiring,
  diagnostics; safety (never print secrets; don't touch `STORAGE_ENCRYPTION_KEY`; don't overwrite hooks; don't edit npm
  package; backup; rescan; restart; `retry_after`); corrected version + combo + compression + Copilot facts.
- Full machine notes **`AGENTS.md`** (this folder copy + live `~/AGENTS.md`); sections: identity, project, endpoint map,
  auth (secrets list, never print), model ids + auto combos + `resilient-failover`, providers (Copilot, Kiro, Codex,
  OmniRoute-cloud…), **Resilient combo (accurate 9-step + removals + rescan)**, feature flags, compression, **OmniRoute
  agent skills (46)**, **MCP clients + runtimes**, **MCP + A2A + webhook + Radar**, Laravel Boost, browser automation,
  integrations Claude/OpenCode/Codex, env vars, common operations, conventions, dashboard-500, radar, runtime.
- Tell OpenCode: **"read `AGENTS.md`, `omniroute-skills.md`, `REPLICATE-OMNIROUTE-ON-NEW-PC.md`; treat `AGENTS.md` in home
  as source of truth; sync it"**; register `omniroute` agent in OpenCode `prompts/agents` + `skills`.

---

## 11. What needs **me** (accounts / secrets / clicks) vs what you can do yourself

### Blocked without me (don't invent; ask; leave a credential checklist; rest must be complete)
- **Provider credentials** for every provider I want active: API keys / OAuth logins; which of `kiro`, `codex`, `github`,
  `agy`, `antigravity`, `grok-cli`, `kilocode`, `openrouter`, `gemini`, `freeaiapikey`, `aihorde`, `ollama-cloud`,
  `opencode-zen`, `chutes`, `freebuff`, `zed-hosted`, `firecrawl`, `cloudflare`, `supabase`, `slack`, `atlassian`,
  `stripe`, `linear`, `gitlab`, `expo`, `postman`, `figma`, `context7`, `sentry`, `huggingface`, `vercel`, `microsoft-learn`, …
  which keys I have; paid-credit checks (`ollama-cloud`, `chutes`, `opencode-zen`, `freeaiapikey`…); OAuth browser
  approvals (can't click for me); OAuth redirect URI registered with provider if required.
- **Provider-side quota**: `kiro` quota reset ~23 m; `codex` ~21 h; `ollama-cloud`/`opencode-zen`/`chutes` need balance;
  `freebuff` `[410]` server version check (local Freebuff `0.2.38` + restart + re-login don't help); Freebuff account; `aihorde` key validity / kudos; `zed-hosted` plan;
  which currently-blocked providers to leave out of combo. `github` Copilot plan (free vs paid) `model_not_supported` items.
- **Datadog** `DD_MCP_DOMAIN`, `DD_API_KEY`, `DD_APPLICATION_KEY`; **Telegram** `TELEGRAM_BOT_TOKEN` (@BotFather); **Discord**
  `DISCORD_BOT_TOKEN`; **Datadog/Telegram/Discord accounts**; **Laravel Boost** real Laravel 12+ project path (scratch
  `~/laravel-boost-sandbox` recipe in appendix); `GITHUB_PERSONAL_ACCESS_TOKEN`; `OMNIROUTE_API_KEY` (auto); **webhook**
  receiver URL + secret rotation; **Radar** supporter key; LAN exposure choice + strong admin/API passwords.
- **Full migration**: original `~/.omniroute`, esp. `.env` `STORAGE_ENCRYPTION_KEY`, `storage.sqlite`, `.api-key.txt`,
  `.admin-password.txt`, `oauth/`, backups; permission 600 checks.

### You can complete autonomously
Install runtimes + npm package; systemd/launchd service; first boot; `.env` scaffolding; `setupComplete`; provider
*wiring* once I paste keys; OmniRoute MCP registration in OpenCode + Claude Code + Codex; all **non-secret settings**;
**feature flags** (MCP/A2A/streamable/compression/empty-turn/…); combo rescan + rebuild + verify; corrected combo ids;
Copilot patch + re-enable; **all 46 agent skills** + custom `omniroute` + agents; patches + re-apply list; Laravel Boost
sandbox; verification + secret scans; AGENTS + skill docs.

---

## 12. Final verification checklist (print PASS/FAIL + evidence; don't print secrets)

```bash
set -e
K=$(cat ~/.omniroute/.api-key.txt)

# 1. install + version + service
omniroute --version                                   # 3.8.55
systemctl --user status omniroute.service             # active (running); enabled
curl -fsS http://127.0.0.1:20128/api/monitoring/health

# 2. combo contents + order + strategy
curl -fsS -H "Authorization: Bearer $K" http://127.0.0.1:20128/api/combos -o /tmp/combos.json
python3 - <<'PY'
import json
cs=json.load(open('/tmp/combos.json')); items=cs.get('combos') or cs.get('data') or cs
items=items if isinstance(items,list) else list(items.values())
c=next(x for x in items if isinstance(x,dict) and x.get('name')=='resilient-failover')
ms=[m.get('model') if isinstance(m,dict) else m for m in c.get('models',[])]
expected=["kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free","aihorde/koboldcpp/Llama-3.2-3B-Instruct",
"openrouter/openrouter/auto","gemini/gemini-3.1-flash-lite","grok-cli/grok-4.7","github/gpt-4.1",
"agy/gemini-3.1-flash-lite","antigravity/gemini-3.1-flash-lite","freeaiapikey/anthropic/claude-opus-4.7"]
print('models==expected:', ms==expected); print('strategy:', c.get('strategy')); print('\n'.join(ms))
PY

# 3. per-model probes + combo + header checks (simple prompt, adequate max_tokens; retest empty reasoning w/ 256)
for M in kilocode/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free aihorde/koboldcpp/Llama-3.2-3B-Instruct \
         openrouter/openrouter/auto gemini/gemini-3.1-flash-lite grok-cli/grok-4.7 github/gpt-4.1 \
         agy/gemini-3.1-flash-lite antigravity/gemini-3.1-flash-lite freeaiapikey/anthropic/claude-opus-4.7; do
  printf '%-58s ' "$M"
  curl -fsS -m 90 -X POST http://127.0.0.1:20128/v1/chat/completions \
    -H "Authorization: Bearer $K" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$M\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with the single word OK.\"}],\"max_tokens\":256}" \
    -o /tmp/r.json && python3 -c "import json;print((json.load(open('/tmp/r.json'))['choices'][0]['message'].get('content') or '')[:30])" || echo FAIL
done
curl -fsS -m 300 -D /tmp/h -X POST http://127.0.0.1:20128/v1/chat/completions -H "Authorization: Bearer $K" \
  -H 'Content-Type: application/json' -d '{"model":"resilient-failover","messages":[{"role":"user","content":"Say OK"}],"max_tokens":256}' -o /tmp/rf.json
grep -iE 'x-omniroute-compression|x-omniroute-combo-trace|x-omniroute-cache' /tmp/h | head -5

# 4. settings + flags
curl -fsS -H "Authorization: Bearer $K" http://127.0.0.1:20128/api/settings | python3 -m json.tool | head -30
curl -fsS -H "Authorization: Bearer $K" http://127.0.0.1:20128/api/settings/compression || true
# key_value flags inspect (SQLite): sqlite3 ~/.omniroute/storage.sqlite "select key,value from key_value where key in (...);"

# 5. MCP streamable + A2A + webhooks
KEY=$K python3 - <<'PY'
import json,os,urllib.request
KEY=os.environ['KEY']; B='http://127.0.0.1:20128'
def req(p,m='GET',d=None,h=None,t=30):
    hdrs={'Authorization':'Bearer '+KEY,'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
    if h: hdrs.update(h)
    r=urllib.request.Request(B+p,data=(json.dumps(d).encode() if d else None),headers=hdrs,method=m)
    raw=urllib.request.urlopen(r,timeout=t).read().decode(); return raw
print('mcp status:', req('/api/mcp/status')[:300])
print('a2a status:', req('/api/a2a/status')[:300])
print('agent card:', req('/.well-known/agent.json')[:300])
# initialize + tools/list (session)
import io
class R(urllib.request.Request): pass
r=urllib.request.Request(B+'/api/mcp/stream',data=json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"verify","version":"1"}}}).encode(),headers={'Authorization':'Bearer '+KEY,'Content-Type':'application/json','Accept':'application/json, text/event-stream'},method='POST')
resp=urllib.request.urlopen(r,timeout=30); sid=resp.headers.get('mcp-session-id'); print('mcp-session-id set:', bool(sid)); print(resp.read().decode()[:250])
PY
# client-side checks
opencode mcp list                                   # omniroute connected
claude mcp list | grep omniroute                    # ✔ Connected  (slow full list)
claude --print "call omniroute_get_health; print only status"
codex mcp list | grep omniroute
OMNIROUTE_API_KEY=$K codex exec --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check \
  "call omniroute get_health; print only its status"

# 6. skills
find ~/.claude/skills ~/.config/opencode/skills ~/.codex/skills ~/.agents/skills -name SKILL.md | grep -E '/(omni-|omniroute|cli-|config-|ponytail)' | head -50
curl -fsS -H "Authorization: Bearer $K" http://127.0.0.1:20128/api/agent-skills/coverage
python3 sync_omniroute_agent_skills.py              # re-runnable; prints failed: 0

# 7. secret hygiene scan (must print nothing; then print SCAN-CLEAN)
! grep -RE 'sk-[A-Za-z0-9-]{10,}|gho_[A-Za-z0-9]{20,}' ~/.claude/skills/omni* ~/.config/opencode/skills/omni* ~/AGENTS.md \
   ~/Documents/OmniMds 2>/dev/null && echo SCAN-CLEAN
```
**Expected outputs:** version `3.8.55`; service `active (running)` + `enabled`; `models==expected true`; `strategy priority`;
all 9 per-model `OK`; combo `OK`; `X-OmniRoute-Compression: stacked; source=default`; `mcpEnabled=true`, `a2aEnabled=true`,
`mcpTransport=streamable-http`, `compression.enabled=true`, `compression.defaultMode=standard`, `preserveSystemPrompt=true`;
`mcp status online` + `110 tools`; `A2A online` + 6 skills; `mcp-session-id`; 3 CLI MCP checks `connected` + `healthy`;
`46 SKILL.md` in each harness; `failed: 0`; coverage `23/23 · 21/21 · 1/1 · totalSkills=45`; `SCAN-CLEAN`.

**Flag-level verification** (no secrets printed): `GET /api/settings/feature-flags`, `key_value` `feature_flags` +
`compression` + `settings`, `GET /api/combos`, `GET /api/webhooks`, `GET /api/mcp/audit`, `omniroute doctor`, logs
`APP_LOG_TO_FILE`, `call_logs`, `X-OmniRoute-*` response headers, `x-omniroute-compression` request override test,
`POST /api/mcp/stream tools/call` for `omniroute_get_health`, `message/send` A2A test, webhook test + HMAC verification.

---

## 13. Caveats + gotchas (learned on reference)

1. **Don't print secrets.** Secrets mode 600; `$(cat …)`; shell env `OMNIROUTE_API_KEY`, `OMNIROUTE_BASE_URL`;
   `.api-key.txt`, `.admin-password.txt`, `.env`, `oauth/`, provider keys, webhook `secret`, cookies, tokens; no commits;
   **`~/.claude/settings.json` on reference accidentally got screenshots printed once** — sanitize; keep printed logs scrubbed.
2. **Don't regenerate `STORAGE_ENCRYPTION_KEY`.** Migration needs matching key + data. Fresh PC starts with new key + re-add keys.
3. **Don't edit `/usr/lib/node_modules/omniroute`** except §9 patches; lost on `omniroute update`; re-apply; `pkexec`/`sudo`;
   npm cache `~/.npm/_npx`, `~/.npm`, stale staging `.omniroute-*`, `dist (deleted)`; **`chunks/1438.js`, not 57705**.
4. **Don't run a second OmniRoute on same profile**; don't run `omniroute serve` when service exists; restart via systemd;
   OmniRoute's `ExecStart=/usr/bin/omniroute --no-open`, not `node …`; `omniroute serve --headless` separate instance + `DATA_DIR`.
5. **JSONC OpenCode** config; backup; stray `opencode.json` shadowing; `mcp add` `--global` placement; don't `json.load` raw.
6. **Claude Code `model`==`env.ANTHROPIC_MODEL`==`resilient-failover`**; `settings.local.json` can shadow with `model` —
   harness-managed, print + leave inert; `modelPicker`; `MAX_THINKING_TOKENS`; `CLAUDE_CODE_*`; hooks; permissions.
7. **Reasoning-heavy models**: empty `content`, `reasoning_tokens`, `FLUSH_EMPTY_RETRY_ENABLED`, `EMPTY_TURN_RETRY_MAX=4`,
   `MAX_THINKING_TOKENS`, `max_tokens`; don't immediately declare provider dead; retest with simple prompt + 256; Gemini +
   nemotron + kilocode; nemotron slow. **Compression + `preserveSystemPrompt`.** **`X-OmniRoute-Compression`.**
8. **Model id accuracy**: `agy/claude-sonnet-4-6`≠routable (dot `4.6` wrong; combo `agy/claude-sonnet-4.6` stale);
   `antigravity/claude-*` absent; `kilocode/nvidia/…`, `kilocode/nemotron…`(wrong); `Angelic_Eclipse-12B` gone;
   `kiro/` vs `kr/`, `no-think/`, `openrouter/openrouter/auto`, `github/gpt-4.1` vs `github/claude-haiku-4.5`, etc.
   Check **`GET /v1/models`, `GET /api/providers/<id>/models`, live test, error type** — don't trust old docs.
9. **Provider-specific `importFreeModelsOnly`** filters paid models; toggling off reveals `[402]/[403]`, not guaranteed serving;
   restore. Ollama-cloud + opencode-zen reference restored. **Catalog listing ≠ routable live.**
10. **Cooldowns + quota**: `retry_after`, `model_cooldown`, `reset_seconds`, `reset_at`, `backoffLevel`,
    `operatorDisabledAt`, `autoDisabledAt`, `banDisabledAt`, `testStatus`, `lastTested`; `omniroute resilience reset …`;
    `cached quota` requires provider reset; rescan later; don't spam retries (the model itself says a third identical try fails).
11. **Freebuff** `[410] version check not fixed`, `rate_limited_until`, `reset_at`; **Kiro** `tos: avoid`, quota; **Chutes** `[402]`; **Codex** quota; **Claude** plan
    `model_not_supported`; **Datadog/Telegram/Discord** not configured on reference (skipped); **Laravel Boost** needs
    Laravel 12/13 + boost; **zed-hosted** empty.
12. **Combo editing** backup + restore; `PUT` correct id; `models` strings; `strategy priority`; `GET` verify; `X-OmniRoute-*`;
    `omniroute combo`; `modelPicker` update; keep AGENTS/skill in sync; rescan after update.
13. **Skills**: don't shadow `omniroute`, `config-*`, `ponytail`, ECC; `SKILL.md` frontmatter; 46 generated skills;
    don't paste printed secrets; `dist/skills` + source patches lost on update; `omniroute skills` runtime separate + empty.
14. **Version**: reference **3.8.55**, not 3.8.54; `omniroute update` changes chunks; server `serverInfo.version`; Node 22/24;
    Codex version; Claude Code version; OpenCode version; don't assume Linux-only `pkexec`, systemd, Arch `pacman`.
15. **This machine reference**: `/home/arch`, `/usr/lib/node_modules/omniroute`, `~/.omniroute`, `~/.config/opencode`,
    `~/.claude`, `~/.codex`, `~/.agents`, `~/.kimi-code`, `~/.local/share/harness`, `~/Documents/OmniMds`, `~/AGENTS.md`,
    OmniRoute ports 20128/20131/20132, key paths; replace `$HOME`/`$USER` on new PC; don't copy my session's accidental
    temporary files (`/tmp/opencode`, CDP profile, webhook.site placeholder, Laravel sandbox).

---

## Appendix A. Complete inventory snapshot (reference 2026-12-10; current version/MCP/catalog/combo checks rechecked 2026-12-12; historical inventory not reasserted)

### MCP — Claude Code (28 servers; 23 ok + 1 slow + 4 credential-blocked)
1 manual `omniroute`; 26 plugin (`context7`, `vercel`, `figma`, `supabase`, `slack`, `atlassian`, `stripe`, `linear`,
`gitlab`, `firecrawl`, `sentry`, `huggingface-skills`, `cloudflare`, `postman`, `expo`, `github`, `playwright`,
`chrome-devtools`, `serena`, `firebase`, `discord`, `telegram`, `datadog`, `laravel-boost`, `freebuff`? no, …); **15 OAuth
servers authorized**; `mcpOAuth`; `claude mcp list` cosmetic `tools fetch failed` for slow `firebase`/`github`;
`GITHUB_PERSONAL_ACCESS_TOKEN`; `OMNIROUTE_API_KEY`; **blocked `telegram`, `discord`, `datadog`, `plugin:laravel-boost`
(not failed-to-connect because wrong cwd; sandbox covers it)**; telegram `~/.claude/channels/telegram/.env`
`TELEGRAM_BOT_TOKEN`; discord `~/.claude/channels/discord/.env` `DISCORD_BOT_TOKEN`; datadog `DD_MCP_DOMAIN` `DD_API_KEY`
`DD_APPLICATION_KEY` (`mcp.datadoghq.com`, `mcp.us3.datadoghq.com`, `mcp.datadoghq.eu`); Claude Code **OAuth driving**
(Claude Code 2.1.345 CLI `claude mcp login`; no `claude mcp auth`; `mcp_authenticate`, `mcp_oauth_callback_url`, `mcp_reconnect`, `mcp_clear_auth`,
`serverName`, `redirectUri`, `authUrl`, `callbackPort`, `redirectScheme`, `state`, `issuer`, `clientId`, `redirectUri`,
`refreshToken`, `expiresAt`, `scope`, `discoveryState`; browser click; `mcpNeedsAuthNoticed`; helper `mcpauth.sh`).
### OpenCode (reference 6/6 + sandbox; not required for OmniRoute-only reproduce)
`omniroute`, `github`, `microsoft-learn`, `playwright`, `chrome-devtools`, `vercel`, `laravel-boost-sandbox`, …;
`mcp-configs/mcp-servers.json` template (placeholders; not wired); ECC hooks `~/.config/opencode/plugins/ecc-hooks.ts`,
`index.ts`, `launcher-register`, `prompts`, `skills`, `instructions`; `@omniroute/opencode-plugin`.
### Codex (reference; not required for OmniRoute-only reproduce)
`omniroute`, `codex_app`, `cua_repl`, `node_repl`, `laravel-boost`? no; `mcp_servers`; `features.apps=false`;
OMNIROUTE_API_KEY; `codex mcp`; sandbox escalation; `codex_app` built-ins; `~/.codex/config.toml`, `~/.codex/skills`.
### Laravel Boost (sandbox `~/laravel-boost-sandbox`, NOT required for OmniRoute)
Real project `~/Documents/projects/api_epc_portal` is Laravel **10.48**; boost v2 needs **Laravel 12/13**; fresh
`composer create-project laravel/laravel:^12.0`, `composer require laravel/boost --dev`, `php artisan boost:install`,
`php artisan boost:mcp`; **9 tools**; `database-connections` verified; register `laravel-boost-sandbox`. **Enable
`pdo_sqlite`,`sqlite3`** `/etc/php/php.ini`; `php-sqlite`. `.claude/.agents/.factory/.grok/.pi` mirrored dirs `boost:install`
may create; Laravel Boost plugin remains registered; don't install into Laravel 10 project.
### Browser automation tooling created on reference (not part of OmniRoute reproduction; nothing pre-existing broken)
CDP `cdp.mjs`, `console_probe.mjs`, cloned Chrome `~/.config/google-chrome/Profile 8`, `/tmp/chrome-cdp*` trimmed clones,
`x-www-browser`, `google-chrome-stable`, debug logs. No Discord/Datadog/Telegram sessions existed; Telegram Web unreachable;
Discord/Datadog/Telegram token creation requires **me**. Kill temporary CDP browser; don't kill user's Chrome; don't remove
user profile; `pkill` patterns can kill own shell. **Don't copy accidental credentials printed in scratch logs.**
### Other infrastructure changed on reference
`php`, `composer`, `php-sqlite`, `php-sqlite` `pkexec`, `bun`, `uv`, `uvx`, `firebase-tools`, `@playwright/mcp`,
`chrome-devtools-mcp`, `firebase`, `serena`, `firecrawl`, `mcp-server`, `hookify`, `superpowers`, … installed for plugins;
`~/.npm`, `~/.serena`, `~/.cache`, `/etc/php/php.ini`, `~/.local/bin`, `~/.bashrc`, `~/.profile`, `~/.bash_profile`,
`~/.config/environment.d`, system `PATH`. **None required for OmniRoute-only reproduction.**

---

## Appendix B. Source references (this repo + installed package)
- Machine notes: `~/AGENTS.md`, this folder's `AGENTS.md`, `omniroute-skills.md`, `omniroute-skills` + `omniroute` agent.
- OmniRoute package `<npm-root>/omniroute`; `src/`, `open-sse/`, `dist/`, `dist/.build/next/server`, `@omniroute/opencode-plugin`,
  `@omniroute/opencode-plugin-v2`, `@omniroute/opencode-provider`, `bin`, `config`, `scripts`, `docs`, `README`, `LICENSE`;
  `src/lib/agentSkills/{catalog,generator,schemas,types,…}.ts`; `GET /api/agent-skills`; `getCatalog`, `filterCatalog`,
  `getSkillById`, `computeCoverage`, `API_SKILL_IDS`, `CLI_SKILL_IDS`, `CONFIG_SKILL_IDS`, `buildSkillMarkdown`;
  `process.cwd()/skills`.
- Combo CLI/HTTP shapes verified. Config paths above verified on reference. **Print real installed source before patching.**

---

## 14. Current verification addendum — 2026-12-12

### Repository synchronization + verified facts

- **OmniMds repo clean before update; targeted changes only; no secrets.** All **3 Markdown** files in `~/Documents/OmniMds` checked/updated:
  `AGENTS.md`, `REPLICATE-OMNIROUTE-ON-NEW-PC.md` changed; `omniroute-skills.md` verified + byte-synced from current
  `omniroute` SKILL.md and remains byte-identical (content itself needs no change).
  Related **`combo_backup_resilient-failover.json`, `rebuild_combo.py`, `sync_omniroute_agent_skills.py`, `omniroute.service`**
  checked; `combo_backup` refreshed + verification metadata added; `rebuild_combo` rescan-date corrected; `sync` re-runnable;
  service template verified against actual unit; no combo/flag/provider/secret changes. Backups in `/tmp/opencode`, not repo.
- **Source truth:** live OmniRoute DB + `GET` APIs + Claude Code actual `~/.claude` + `~/.claude.json` + `claude` CLI +
  live `systemd` + current repo source where noted; stale docs corrected, history labeled. `AGENTS.md` repo + `~/AGENTS.md`
  checked + synchronized if unchanged. `omniroute-skills.md` + `~/.claude/skills/omniroute/SKILL.md` +
  `~/.config/opencode/skills/omniroute/SKILL.md` checked. Claude Code **2.1.345**; OmniRoute **3.8.55**;
  OpenCode **v2.5.1**; Codex **0.174.0**; Node **v26.15.0**; npm **12.2.3**; Linux `pkexec`, `sudo` available; `systemd` active + enabled.
- **Providers + models:** **407** catalog; **16** active; **3,262** currently exposed ids at recheck; active list + `modelPicker` counts
  + generated profile counts above. **`resilient-failover`** 9-step order + priority + id verified; no `rebuild_combo` mutation;
  no provider rescan/test-all run in this doc update; which listed models serve remains dynamic + quota/plan/version/provider
  credit + model type + context; no invented keys; no secrets. **Catalog counts are snapshots, not promises.**
- **OmniRoute generated `agentSkills`:** **46 total** incl. `ponytail`; **23/23 + 21/21 + 1/1** generated coverage;
  **totalSkills=45** + external; all **46** synced + custom `omniroute`; OmniRoute server `dist/skills` historical verified;
  no runtime `omniroute skills` marketplace/skillssh additions; generated source `GET /api/agent-skills/<id>/raw`.
- **Claude Code plugins + skills:** `~/.claude/skills` **911 `SKILL.md` + plugin dir = 912**; **47 + 864**;
  repo `ComposioHQ/awesome-claude-skills`, commit `be2a406907dbc61b73e6827ded415c96139d13a2`, **28 + 4 + 832**;
  **no invalid, no duplicates, no name collisions, no pre-existing overwrites**; supporting files retained; no repo hooks/MCPs;
  `connect-apps-plugin`, `connect-apps@skills-dir`, `/connect-apps:setup`, `engineering-skills`, `cc-plugin-*`; **Composio key not supplied**;
  `connect-apps` separate; **no OmniRoute Claude plugin**; **no OmniRoute server/CLI plugin**; OpenCode plugins not Claude Code.
- **MCP + agents:** `omniroute`, `omniroute_get_health`, `omniroute_tool_search`, **110**, `mcpServers` only `omniroute`;
  `~/.mcp.json` no `connect-apps`; **110 full `tools/list` vs 45 registry**; MCP protocol `2025-03-26`; streamable-http;
  `GET /api/mcp/status.scopesEnforced=false` currently; `~/.claude/agents/omniroute.md`, `claude --agent omniroute`, `omniroute` skill + mirrors;
  no `mcpServers` in shared `settings.json`; no other app keys; no `settings.local.json`. **MCP + A2A + webhooks** accurate;
  `connect-apps` not extra MCP.
- **A2A:** `a2aEnabled`, online, **OmniRoute AI Gateway**, **6**, `smart-routing`, `quota-management`, `provider-discovery`,
  `cost-analysis`, `health-report`, `list-capabilities`, `message/send`, `message/stream`, `tasks/get`, `tasks/cancel`,
  `SendMessage`, `SendStreamingMessage`, **`pushNotifications=false`**; no push config; real `message/send`; webhooks separate + no new receiver.
- **Compression:** `enabled`, `standard`, `preserveSystemPrompt`, stacked RTK→Caveman, `X-OmniRoute-Compression`,
  `X-OmniRoute-Combo-Trace`, `X-OmniRoute-Cache`, `x-omniroute-compression`, `x-omniroute-context-window`, 12, `PUT`, `PATCH`→405;
  no config change. **Radar** no key added. **Claude wiring** corrections: `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `autoCompactWindow`,
  `permissions.defaultMode`, shell persistence, `GITHUB_PERSONAL_ACCESS_TOKEN`, `unrecognized_model`, `mcpServers`, `modelPicker`,
  `mcp login`, `Stop` hooks, `Fable`, `SUBAGENT`, `ANTHROPIC_API_KEY`, `MCP_*`, `mcpServers` locations, generated profiles.
- **Validation commands to run after syncing on a new PC:** `omniroute doctor`, `claude plugin validate`, `claude mcp list`,
  `claude plugin list`, `claude mcp get`, `claude --print …`, `opencode mcp list`, `codex mcp list`, `omniroute mcp`, `omniroute a2a`,
  `python3 sync_omniroute_agent_skills.py`, `GET /api/agent-skills/coverage`, `GET /api/mcp/tools`, MCP `tools/list`,
  `POST /api/mcp/stream tools/call`, `GET /api/combos`, `PUT /api/combos/<id>` **only when intentionally rebuilding**, combo backup +
  restore, `git diff`, `git diff --check`, JSON parse, Python `py_compile`, Markdown relative-link check, secret scan.
- **Do not** print keys/tokens/cookies/`STORAGE_ENCRYPTION_KEY`; read secrets in-shell; don't regenerate `STORAGE_ENCRYPTION_KEY`;
  full migration requires matching key + `storage.sqlite` + `oauth/` + `.api-key.txt` + `.admin-password.txt` + backups;
  don't overwrite hooks; don't touch `/usr/lib/node_modules/omniroute` without explicit reversible approval; re-apply patches after update;
  don't run `rebuild_combo.py` just to update docs; don't disable user plugins/skills/MCPs; no marketplace/skillssh without approval;
  `connect-apps`, paid credits, OAuth, Datadog, Telegram, Discord, Laravel, Freebuff server version, provider quota need user input.
