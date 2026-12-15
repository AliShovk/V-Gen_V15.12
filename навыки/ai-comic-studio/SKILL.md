---
name: ai-comic-studio
description: Install and drive AI Comic Studio for animated shorts.
version: 0.1.0
author: Ali Shov, Hermes Agent
license: MIT
platforms: [windows, linux, macos]
metadata:
  hermes:
    tags: [video, animation, comics, manju, advertising, nextjs]
    related_skills: [shorts-video-pipeline, claude-design, p5js]
---

# AI Comic Studio (AI漫剧工坊) Skill

Open-source manju (漫剧) pipeline: script → characters → 4-view reference sheets → storyboard → first/last frames → per-shot video (Seedance / Kling / Jimeng / Veo / MiniMax) → ffmpeg merge with burned subtitles. Next.js 16 + React 19 + SQLite/Drizzle monolith, runs as one local web app.

- Repo: `neilalexanderlee/ai-comic-studio` (fork of `twwch/AIComicBuilder`), Apache-2.0 + addendum (self-host and monetize freely; reselling it as a competing hosted service needs a license).
- Installed on this machine at `C:\Users\Ali PC\ai-comic-studio`, dev server `http://localhost:3007`, UI is **Chinese only** in this fork.

## When to Use

- Building an animated comic / motion-comic / short-drama clip from a script, including **advertising cartoons**.
- You need character consistency across shots (4-view sheets + fixed visual-ID strings) and frame-driven video generation.
- You want a professional storyboard standard for AI video models — see `references/s-grade-storyboard.md`, `references/shot-format.md`, `references/s-grade-rules.md` (usable standalone, without running the app).
- Don't use for: animating existing stills with cheap pan/zoom (use `shorts-video-pipeline`); diagram/deck artifacts (`claude-design`).

## Prerequisites

- Node 18+, pnpm 10.33, `ffmpeg` on PATH. Docker only for the production path (`make build`).
- **Image + video generation needs paid provider keys** — Seedance or Doubao/Seedream (Volcengine ARK), Jimeng, Kling, or Gemini/Veo. Text-only steps (script, character extraction, storyboard) accept any OpenAI-compatible `baseUrl`.
- Without any key the UI and DB work fine; generation fails at the first image/video action.

## Install (verified on Windows/MSYS)

```bash
npm i -g pnpm@10.33.0                       # corepack is broken here, see Pitfalls
git clone --depth 1 https://github.com/neilalexanderlee/ai-comic-studio.git "$HOME/ai-comic-studio"
cd "$HOME/ai-comic-studio"
printf 'DATABASE_URL=file:./data/aicomic.db\nUPLOAD_DIR=./uploads\nDB_SYNC_DISABLE=1\n' > .env
pnpm install                                # ~6 min, ignore the ignored-build-scripts warning
```

Done when `pnpm install` prints `Done in ...` and `node -e "require('better-sqlite3')"` exits 0.

## How to Run

```bash
cd "$HOME/ai-comic-studio" && pnpm dev:solo
```

Run it as a background process and verify, in a separate call, that `curl -s -o /dev/null -w '%{http_code}' http://localhost:3007/zh` returns `200` (`/` returns `307` → `/zh`). The first request triggers migrations; the DB lands in `data/aicomic.db` with **29 tables** — no separate migration command is needed.

## Quick Reference

| Task | Command / call |
|---|---|
| Dev server (port 3007) | `pnpm dev:solo` |
| Production (Docker) | `make build` / `make up` / `make down` / `make logs` |
| Create a user | `pnpm user:create <name> <password> [owner\|admin\|user]` |
| Tests | `pnpm test`, `npx tsc --noEmit` |
| DB / media | `data/aicomic.db`, `uploads/frames/`, `uploads/videos/` |
| Settings (provider keys) | `http://localhost:3007/zh/settings` |
| Project API | `POST /api/projects` `{title, script, idea, visualStyle, videoRatio}` |
| Generation API | `POST /api/projects/<id>/generate` `{action, payload, modelConfig, episodeId}` (SSE stream) |

In anonymous mode (default, no `REQUIRE_AUTH`) every API call is scoped by an `x-user-id: <any-string>` header — verified working for `POST`/`GET /api/projects`.

Driving the pipeline over HTTP (verified end to end):

- **`modelConfig` is mandatory on every generate call.** `resolveModelConfigWithSource` returns nothing when the client omits it — you get `{"error":"No text model configured"}` even though the provider sits in the user's prefs. Shape: `{"text":{"providerId":"…","protocol":"openai","baseUrl":"…","modelId":"…"}}`; the server injects the key by `providerId`, so a secret row must exist for **exactly that id**.
- `POST /api/provider-secrets` `{providerId, apiKey}` to save a key, `DELETE /api/provider-secrets/<providerId>` to drop a stale one.
- `POST /api/projects` ignores `videoRatio` — create the project, then `PATCH /api/projects/<id>` `{videoRatio:"9:16"}`.
- `PUT /api/user-prefs/model-store` stores the provider list + default models (never the keys); the generate route's SSE stream is plain `text/plain`, not `text/event-stream`.

## Text Provider: opencode zen (this machine)

The text stages run on `https://opencode.ai/zen/go/v1` with the key already present in the environment (`GORDON_LOCAL_MODEL_API_KEY`). Two facts about that endpoint:

- **`go/v1` requires an `x-opencode-session` header on every request** — without it every call fails `401 MissingSessionID`; any non-empty value routes fine. The plain `/zen/v1` endpoint needs no header but exposes a much smaller model list.
- The SDKs only send `Authorization`, so the repo is patched: new `src/lib/ai/opencode-session.ts` exports `extraHeadersFor(baseUrl)`, and `ai-sdk.ts` (`createOpenAI({headers})`) plus `providers/openai.ts` (`new OpenAI({defaultHeaders})`) call it. The header is added **only** when the baseUrl host ends with `opencode.ai`, so real OpenAI endpoints are untouched. Session id = `OPENCODE_ZEN_SESSION`, default `ai-comic-studio`.
- Provider record on this machine: id `zen-go-text`, protocol `openai`, baseUrl `https://opencode.ai/zen/go/v1`, models restricted to `deepseek-v4-flash-vision-exp`, `minimax-m3`, `qwen3.8-flash`, `deepseek-v4.1-flash` (default). `nemotron-3-ultra-free` does not exist on `go/v1`; the nearest name is `nemotron-3.5-lightning-free` and it lives only on `/zen/v1` (would need a second provider record).
- Verified: `script_generate` returned 10 181 chars in 21 s on `deepseek-v4.1-flash` and 4 023 chars in 18.7 s on `qwen3.8-flash`, both persisted to `projects.script`. The model writes in the language of the idea — a Russian idea yields a Russian ad script, no prompt-template surgery needed.

## Non-English Ads (Russian)

The whole text pipeline works for Russian once one bug is fixed. Verified chain: RU idea → 7 287-char Russian script (5 734 Cyrillic chars, Russian section headers) → RU character sheet → 7-shot storyboard with every structured field filled.

- **`detectLanguage` in `src/lib/ai/prompts/script-generate.ts` had no Cyrillic branch**, so a Russian idea fell through to the `return "English"` default and the user prompt demanded `OUTPUT LANGUAGE: English`. The model obeyed and wrote a whole English screenplay. Patched: `if (/[\u0400-\u04ff]/.test(text)) return "Russian (Русский)";` before the English fallback. Without this patch, no amount of prompt-template editing helps.
- The `language_rules` slot is declared `editable: false` in the registry, but `resolve()` honours any override present in the DB — so it is editable in practice: `PUT /api/prompt-templates/script_generate` `{"mode":"slots","slots":{"language_rules":"…"}}` (saved with `scope: "global"`, versions kept). Editing it is still worth doing: the stock rule only enumerates Chinese and English.
- `character_extract` returns Russian descriptions but prefixes them with the project's `visualStyleTag`, which is Chinese (`日本现代2D动漫风格…`) for `anime_2d`. Cosmetic, but it means frame prompts go out as Russian + a Chinese style tag — set the style deliberately if that bothers you.
- `shot_split` fills the shot row correctly, mixing languages per spec: `start_frame_desc` / `end_frame_desc` / `motion_script` / `sound_effect_note` in Russian, `camera_direction` in English (the format requires English camera commands). It also runs the built-in supervisor, which returns a grade and per-shot issues in Chinese — a C grade here came from `motionScript` being ~1 000 chars against the ≤120 recommendation.
- `shots` columns are **snake_case**: `start_frame_desc`, `end_frame_desc`, `motion_script`, `camera_direction`, `anchor_first`, `anchor_last_ai`, `video_url`, `video_prompt`, `bgm_note`, `sound_effect_note`, `cut_point`. Querying `startFrameDesc` silently returns nothing — do not conclude the row is empty.
- Shot durations come out at 8–10 s for a 15 s brief; check the total against the brief before generating video, since per-second video cost is the dominant expense.

## Trimming a Storyboard to a Target Length (ad work)

Shot duration is driven by **`episodes.targetDurationSeconds`**, and `shot_split` reads it **only when you pass `episodeId`** — without an episode it has no total target and will happily emit 7 shots / 64 s for a 15 s brief. Verified recipe:

1. `POST /api/projects/<pid>/episodes` `{title, description}` — the POST does not accept a script.
2. `PATCH /api/projects/<pid>/episodes/<epId>` `{script, targetDurationSeconds: 15}`.
3. `POST /api/projects/<pid>/generate` `{action:"shot_split", payload:{}, modelConfig, episodeId}`.

Result: 2 shots of 8–9 s (17 s total) and grade **A / 0 warnings**. The 8 s floor is not a bug: `buildFullPrompt` uses `maxDuration = params.maxDuration ?? 15` and `minDuration = Math.min(8, maxDuration)`, where `maxDuration` comes from `getModelMaxDuration(modelConfig?.video?.modelId)`. With no video model configured you get the 15 s default and 8 s minimum shots — so **configuring the video provider is what lets shots get shorter**, i.e. it also decides your total runtime and therefore your per-second video bill.

### Two prompt slots must be overridden for a clean Russian storyboard

`PUT /api/prompt-templates/shot_split` `{"mode":"slots","slots":{…}}` (verified: grade C → A):

- **`language_rules`** — the stock text says only "Chinese screenplay → ALL fields in Chinese", so a Russian screenplay still came back with Chinese prose. Override it to name Russian explicitly ("Russian screenplay → ALL prose fields in Russian; ONLY cameraDirection is English").
- **`motion_script_rules`** — the stock slot demands 50–80 words *per segment*, which is flatly incompatible with the built-in quality gate: rule **R5 in `src/lib/storyboard/shot-supervision.ts` warns when `motionScript.length > 200`**. The model overshoots any limit you state, so state **≤120 characters** (it then lands at ~190) and tell it to drop detail rather than exceed. This is what turns the grade from C to A. Keep the rest of the contract intact: ≤3 s segments summing to the shot duration, character + action + camera move per segment, `｜朝向：` marker (write the facing direction in the target language), no BGM.

### Remaining cosmetic impurity

`start_frame_desc` / `end_frame_desc` still open with the Chinese `visualStyleTag` (`日本现代2D动漫风格…` for `anime_2d`, from `VISUAL_STYLE_PRESETS`), and character visual IDs keep fullwidth parentheses. Harmless for Chinese image providers, but it is where the last Chinese text lives in a Russian project.

## Free Path (no paid key): Pollinations frames + TTS + ffmpeg

A complete vertical ad *can* be produced with no paid provider: Pollinations supplies frames
(OpenAI-compatible, `https://gen.pollinations.ai/v1`) and Russian TTS, and ffmpeg supplies the motion
and the edit. Two app patches are required, model choice matters, and the storyboard fields must be
shortened first — the full verified recipe, with the exact ffmpeg commands and the four pitfalls, is
in `references/free-image-and-assembly.md`. Summary of what breaks without reading it:

- Pollinations returns **base64, never a URL**, and the stock image path demands a URL.
- Its sizes are capped (height ≤ 1440, multiples of 32 for FLUX).
- `flux.1-schnell` draws off-model art; `flux.1.1-pro` follows the brief.
- Long Russian `start_frame_desc` values underperform a ~500-char concrete English paragraph.
- There are **no video models**, so video still needs Kling/Seedance — the free route animates stills.

## What Cannot Be Done Without a Paid Image/Video Key

Do not promise a rendered cartoon on this machine — verify before offering. Checked facts:

- **`opencode.ai/zen/go/v1` carries text models only.** 39 entries; the sole "vision" name, `deepseek-v4-flash-vision-exp`, *accepts* an image as input and generates none. There is no image or video model on the endpoint, so it can never serve the frame/video stages.
- Other credentials on this box are dead ends: the MiniMax key lives only inside the Hermes MCP server config (`${MINIMAX_API_KEY}`, not in the shell env, so it cannot be handed to the app), Pollinations returns 402 without a valid key and 401 with the env one, and there are no ARK/Kling/Gemini/Jimeng keys.
- No local fallback: no `torch`, no `diffusers`, no ComfyUI, and the GPU is an NVIDIA **GTS 450** (2010, 1 GB) — unusable for diffusion.
- `previz_generate` (the app's cheap white-model preview) is **not** free either: it requires `modelConfig.video` and a capability that supports `multimodal` mode (Seedance 2.x family), so it fails with `No video model configured` before doing anything.

So: with only the zen key, the pipeline can be driven through **script → characters → storyboard → video prompts**, and that is where it stops. Frames and video require a paid provider (Seedance/Doubao-ARK, Kling, Jimeng, Gemini/Veo, or MiniMax if its key is made available).

`batch_video_prompt` (action, pass `episodeId`) runs with **zero LLM calls** — it is pure string assembly, so it costs nothing even with no video provider configured. Verified: it filled `video_prompt` for every shot (~1.2 k chars each: a `Duration: Ns.` header, then the frame description + motion), ready for whichever video model you wire up later.

## Kling as the Image + Video Provider (checked)

Kling is the best single-key fit: the app has both `KlingImageProvider` and `KlingVideoProvider`, so one account covers character sheets, frames **and** video.

- Auth is a **JWT signed with the Secret Key** (`HS256`, `iss = Access Key`, `exp = now+1800`) sent as `Bearer`; the app implements this in `providers/kling-video.ts::generateKlingToken`. So the provider record needs **both** `apiKey` (Access Key) and `secretKey` (Secret Key) — one without the other yields a 401.
- Endpoints used: `POST {baseUrl}/v1/videos/image2video` and `/v1/videos/text2video`, baseUrl `https://api.klingai.com`.
- **Reachable from this PC with no proxy** (verified: `api.klingai.com` returns HTTP 200 in ~0.7 s, and an unauthenticated POST answers `{"code":1001,"message":"Authorization is empty"}` — i.e. the endpoint is live and expects a Bearer token). The Windows system proxy is off, so no `HTTPS_PROXY` is needed in `.env`.
- **The app's built-in Kling model list is stale** — `/api/models/list` returns a hardcoded `kling-v1 … kling-v2-5-turbo` and does not mention the current 3.0/4.0 generations. `video-capabilities.ts` does know `kling-v3` (3–15 s, `initialImage` + `keyframe` modes, 16:9/9:16/1:1, audio on), which pairs with the app's first+last-frame flow. If the live API rejects `kling-v3`, fall back to `kling-v2-5-turbo` (5–10 s, same modes). Models can also be added by hand in the settings store.
- Keys are entered **in the app's Settings UI**, never through chat — the user pastes Access Key + Secret Key themselves; the row then lands in `provider_secrets` under *their* browser id (see the anonymous-identity note below).
- **Cost discipline:** one 15 s vertical ad = 2 shots × 8–9 s of video plus the frames. Test with a single shot (or a 5 s clip) before batch-rendering, and remember `getModelMaxDuration(videoModelId)` also sets the 8 s minimum shot length.

### Anonymous identity — why UI and API work do not see each other

In the default no-login mode the user id comes from `x-user-id` (injected by the client from localStorage) or the `ai_comic_uid` cookie set by `src/proxy.ts` — and the browser's `FingerprintProvider` overwrites the cookie with a browser fingerprint. **Any project, prompt override or provider record created over the API under a made-up `x-user-id` is invisible in the browser UI**, and vice versa. To hand API-built work over to the user: have them perform one write in the UI (add the provider, or create a project), then read their id back from `provider_secrets.user_id` / `projects.user_id` and re-point the rows you built (`projects`, `episodes`, `characters`, `shots`, `prompt_templates`, `user_client_prefs`).

## Procedure

1. **Configure providers** — Settings → add provider (`name`, `baseUrl`, `apiKey`; Kling also needs `secretKey`; Doubao/Seedance use the Volcengine ARK key), fetch the model list, set default text/image/video models. Keys are stored server-side in the `provider_secrets` table. Completion: the settings page lists the models you selected.
2. **Create the project** — set `visualStyle` (anime_2d / realistic / guofeng / 3d ...) and `videoRatio` (`16:9`, `9:16`, `1:1`) at creation time; the style tag is baked into every later frame prompt.
3. **Script** — paste/import the script (TXT/DOCX/PDF) or use `script_generate` from an idea.
4. **Characters** — `character_extract`, then `batch_character_image` to build 4-view reference sheets. Completion: every named character has assets and a fixed visual-ID string you reuse everywhere.
5. **Storyboard** — `shot_split` (one LLM pass that cuts shots and fills all fields), optionally `batch_storyboard_rewrite` for whole-episode continuity supervision. Use the S-grade format in `references/shot-format.md`.
6. **Frames** — `single_frame_generate` per shot. The three-layer strategy picks first-frame-only vs first+last (deterministic rules → LLM judge → conservative fallback); chaining the previous shot's last frame is `projects.link_shots_via_cut_point`.
7. **Video prompts + video** — `batch_video_prompt` (zero-LLM, built from startFrameDesc/motionScript/cameraDirection), then `single_video_generate`.
8. **Assemble** — `video_assemble` concatenates shots and burns subtitles into the episode's final video.

Every stage is independently triggerable; the UI also exposes list/kanban storyboard views and multi-version storyboards for iteration.

## Advertising-Cartoon Recipe

- Set `videoRatio` to `9:16` for Reels/Shorts/TikTok; 15–30 s total = 4–8 shots of 3–5 s.
- One mascot, one product: freeze a visual-ID string (e.g. `[hair/outfit] + [product/prop]`) and repeat it verbatim in every `【画面】` and `【motionScript】`; that is what keeps the mascot identical across shots.
- Hook in the first 3 s; product name + CTA as burned-in subtitles (`【字幕】` field, or the ffmpeg subtitle step).
- There is **no brand kit** — inject brand words (palette, logo, tone) through the slot-editable prompt templates (Settings → prompt templates, `/api/prompt-templates/*`) or via `visualStyle`.
- The built-in prompts are Chinese. For a Russian-language ad, edit the prompt templates for dialogue/VO language, or write script + storyboard in Russian while keeping the `【…】` field tags intact — the parser matches those tags literally.

## Pitfalls

- **`corepack enable` is broken under MSYS bash** (mangles the path: `Cannot find module 'C:\c\Program Files\nodejs\node_modules\corepack\...'`). Install pnpm with `npm i -g pnpm@10.33.0`.
- **`pnpm dev` runs `deploy/db-dev-sync.sh`**, which fingerprints a remote server DB; use `pnpm dev:solo` (or `DB_SYNC_DISABLE=1`) for a clean local start.
- **No `pnpm drizzle-kit push` needed** (the README says otherwise) — `bootstrap()` runs the migrations on the first request.
- pnpm 10 reports `Ignored build scripts: @swc/core, esbuild, protobufjs...`. The dev server and better-sqlite3 work regardless; if the `drizzle-kit`/`tsx` CLIs ever fail, run `pnpm approve-builds`.
- **Do not expose it publicly without `REQUIRE_AUTH=1`** — in the default anonymous mode any client that sends someone's `x-user-id` reads their projects (verified). `APP_BIND` defaults to `127.0.0.1:3007`; a public host also needs `REGISTRATION_MODE=closed` or `invite`.
- UI language: this fork has `locales: ["zh"]` in `src/i18n/routing.ts` — `/en` redirects to `/zh/en`. The README's 4-language claim does not hold here.
- Port 3007 is hardcoded in the npm scripts; check it is free before starting.
- Patching the code: read `AGENTS.md` / `CLAUDE.md` in the repo first — they list hardline conventions (migrations need `drizzle/NNNN_*.sql` **plus** a `_journal.json` entry; `visualStyleTag` must flow through every generation path; `filterShotCharacters` must never fall back to all characters).
- `better-sqlite3` errors after a Node upgrade → `pnpm rebuild better-sqlite3`.
- **Without `AI_COMIC_SECRETS_VAULT_KEY` (≥8 chars) in `.env` the app warns on every key write and stores provider keys in plaintext** in `provider_secrets.api_key` (a real key starts with `oc_s`, an encrypted one with `enc:`). Set the variable first, then re-save each key; existing plaintext rows keep working.
- A killed `pnpm dev` can leave `next dev` holding port 3007 → the next start dies with `EADDRINUSE`. Find the holder with `netstat -ano | grep LISTENING | grep :3007` and kill it — under MSYS bash the flag must be escaped: `MSYS_NO_PATHCONV=1 taskkill /F /PID <pid>`.

## Verification

- `curl -s -o /dev/null -w '%{http_code}' http://localhost:3007/zh` → `200`.
- `node -e` against `data/aicomic.db` lists 29 tables.
- `POST /api/projects` with `x-user-id` returns a ULID project and `GET /api/projects` lists it.
- After keys are configured: `single_frame_generate` writes an image under `uploads/frames/` and `single_video_generate` a clip under `uploads/videos/` — check the files on disk, the UI toast is not proof.

## References

- `references/s-grade-storyboard.md` — the repo's own storyboard-authoring skill (interview → visual-ID system → volume/episode plan → shot writing → self-check).
- `references/shot-format.md` — every shot field, with allowed vocabulary and forbidden patterns.
- `references/s-grade-rules.md` — S-grade quality standard: banned template sentences, micro-expression vocabulary, camera-language table, dialogue rules, consistency checklists.
