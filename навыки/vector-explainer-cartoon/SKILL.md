---
name: vector-explainer-cartoon
description: Use when making 2D explainer cartoons with synced captions.
---

# Vector explainer cartoon (frame-rendered, no video model)

## HOOK — обязательное условие для каждого ролика

Пользователь требует: «начало 1–2 сек должно цеплять». Это гейт: без хука ролик не готов.

- **Первые 1,5–2 секунды несут парадокс или цифру**, а не название темы. Работает: «1280 метров висят на двух тросах», «200 км/ч — и запас хода тает», «Экран не чувствует нажатие».
- **Никаких логотипов, заставок и «сегодня мы узнаем»** — первый кадр уже действие и крупный текст.
- **Хук = первая реплика озвучки и первая плашка субтитра.** Не дублировать его подзаголовком.
- **Обещание обязано закрыться** в финале той же цифрой/образом; иначе хук читается как кликбейт.
- Проверка перед рендером: выписать первую фразу и спросить — «это удивляет без контекста?». Если нет — переписать, а не надеяться на монтаж.

## MOTION — каждый кадр объясняет движением

Пользователь требует: «картинки должны делать больше объясняющих движений, не зацикливаться на одной картинке». Кадр без движения = брак.

- **Движение должно нести смысл, а не украшать:** трос натягивается, слой отделяется, домкрат выдвигается, ток течёт по электроду, волна расходится от точки касания.
- **Меняй ракурс внутри сцены** каждые 3–5 с: общий план → разрез → крупно на узел. Одна статичная картинка на всю сцену запрещена.
- **Появление объектов по смыслу:** элемент возникает на слове, а не висит с первого кадра сцены.
- **Медленный дрейф камеры (zoom/parallax) — минимум**, если сцена и так статична по содержанию.
- **Автопроверка:** `python tools/motion_qa.py out/<ep>/final.mp4 out/<ep>/storyboard.json`. Порог: **score ≥ 1.2** и **живых кадров ≥ 60%** по сцене. Для калибровки: референсный ролик даёт score ≈ 3.0, наши статичные сцены — 0.2–0.4, то есть в 10 раз меньше.
- **Плотность:** в каждом 10-секундном окне должно быть не меньше трёх разных визуальных событий (появление, трансформация, смена плана).

Working example: `C:\Users\Ali PC\MoneyPrinterTurbo\scripts\make_igloo_cartoon.py` → `storage/cartoon-igloo.mp4` (20 s, 720x1280, igloo insulation explainer). Whole render ≈ 5 min for 616 frames at SS=2.

## Pipeline

0. **Prefer the whiteboard engine first** (`AliShovk/whiteboard-animator`, see bottom section) — it renders a hand-drawn reveal far faster and livelier than hand-coded frames. Hand-code frames only when you need exact control of motion inside the scene.

1. **Narration with word timings** — Edge TTS, not MPT:
   ```python
   com = edge_tts.Communicate(TEXT, "ru-RU-SvetlanaNeural", boundary="WordBoundary")
   async for ch in com.stream():
       if ch["type"] == "audio": f.write(ch["data"])
       elif ch["type"] == "WordBoundary": marks.append((ch["offset"]/1e7, ch["duration"]/1e7, ch["text"]))
   ```
   Without `boundary="WordBoundary"` the stream yields **zero** word marks (default is none) — that silent failure wasted a run.
2. **Scene = pure function of time.** Every frame draws from `draw(t)`; no keyframe engine, no state. Guarantees deterministic re-renders and lets you sample any timestamp for QA.
3. **PIL at 2x supersample** (`SS=2`, draw at 1440x2560 → LANCZOS to 720x1280): flat shapes get antialiased edges for free. Fonts: `C:/Windows/Fonts/msyhbd.ttc` (Cyrillic OK).
4. **Captions from marks**: group 1–2 short words per cue, then hold each cue until the next starts — otherwise gaps appear between words and the picture looks broken.
5. **Encode**: `ffmpeg -framerate 30 -i frames/%04d.png -i voice.mp3 -c:v libx264 -crf 19 -pix_fmt yuv420p -c:a aac -shortest`.

## Scene-building rules that survived review

- **Dome/arch geometry**: build block courses from *linear elevation bands* (`y` from 0..RY, half-width `RX*sqrt(1-(y/RY)^2)`), each band split into n≈width/52 blocks with alternating half-block offset (running bond). Parametrising rows by angle instead produced scattered floating slabs — the angle step is not linear in y.
- **Cutaway = a vertical section plane**, not an angled wedge: fill the left half of the silhouette dark, draw a white block cross-section strip along the cut plane, and skip blocks whose centre is left of it. Reads instantly as “wall + interior”.
- **Anchor every floating label** with a leader line; free-floating temperature badges read as random UI.
- **Magnifier insets** need a connector line plus strong contrast, otherwise they look like smudges.
- **Show the object from frame 1.** Building it on screen during the opening line made viewers read the first second as a rendering bug.

## Whiteboard engine (hand-drawn format — usually the better choice)

Repo at `C:\Users\Ali PC\whiteboard-animator` (AliShovk/whiteboard-animator, upstream masihsultani), venv: `uv venv --python 3.11 && uv pip install -e .`. It does **not** draw: it animates a finished whiteboard-style PNG — CRAFT text detection writes text word-by-word, outlines get traced, fills swept. Needs `ffmpeg` **and** `ffprobe` on PATH (both live in `C:\Users\Ali PC\ffmpeg\ffmpeg-master-latest-win64-gpl\bin`).

```bash
.venv/Scripts/python.exe -m whiteboard_animator.cli scene.png --audio scene.mp3 -o out.mp4 --quality high --verbose
```

- 25.9 s / 465 frames at 720x1280: detection 3.5 s + encode 3.5 s — far faster than PIL frame rendering.
- Feed a 1080x1920 PNG; it downscales anything taller than 1280 px.
- The hand-drawn look comes from the *source PNG*: jittered polylines (±1.6 px, 2 passes), `comicbd.ttf` / `comic.ttf` for Cyrillic handwriting. **`inkfree.ttf` has no Cyrillic** and renders tofu — it cost a full rebuild.
- Generator: `MoneyPrinterTurbo/scripts/make_whiteboard_scene.py` (PNG + Edge TTS mp3 in one call).
- Drawing order is heuristic over the first ~70–75 % of the audio; pass `--regions plan.json` (boxes normalised 0–1000) for narration-locked pacing.
- Verify with `ffmpeg -sseof -0.3` vs the source PNG: at thumbnail scale a partial reveal reads as a typo («ТЕПЛО» looked like «ТЕТЛО»); it was downscaling, not a bug.

## Not in the toolkit: 3D

**No 3D, no Blender, no low-poly.** Tried it (Blender 4.2 headless, procedural low-poly igloo short) and the user rejected the direction: procedural-primitive 3D reads as a blockout, and getting production quality means modelling + rigging, which is a different pipeline. Do not propose 3D scenes, 3D titles or 3D camera fly-throughs for video work; stay with 2D (whiteboard / vector) and real footage.

## chalkboard (prompt → mp4 pipeline) — usable, but not for art

Repo at `C:\Users\Ali PC\chalkboard` (Atharva-Kanherkar/chalkboard, TS monorepo, node 24 + pnpm 9). Installed: `pnpm install`, `pnpm --filter @chalkboard/renderer exec playwright install chromium`.

Works end to end with zero paid keys:

```bash
export OPENAI_API_KEY=$HERMES_CUSTOM_OPENCODE_AI_API_KEY      # any OpenAI-compatible gateway
export OPENAI_BASE_URL=https://opencode.ai/zen/v1            # SDK honours this env
export PIPER_BIN="C:/Users/Ali PC/.local/bin/piper.exe"        # uv tool install piper-tts
export PIPER_MODEL="C:/Users/Ali PC/chalkboard/piper-models/ru_RU-dmitri-medium.onnx"
pnpm --filter chalkboard start generate "..." -l ru --short --draw --llm openai \
  --llm-model deepseek-v4.1-flash --tts piper --no-images -o out.mp4 --keep
```

- Voices: `ru/ru_RU/{dmitri,irina}/medium` from `huggingface.co/rhasspy/piper-voices` (~63 MB each).
- **Windows bug you must patch:** `piper 1.8` cannot write WAV to stdout — `--output_file -` crashes inside piper's own tempfile handling (`PermissionError`). `packages/narration/src/piper.ts` → `runPiper` must synthesise into a real temp file and read it back.
- `generate` has no `--base-url` flag (only `research` does); the LLM goes through `OPENAI_BASE_URL`.
- `--no-images` is mandatory unless the key can call `gpt-image-2`.
- Output: 17 s, 1080x1920, 25 fps, 1.5 min wall clock, bundled CC0 music ducked under VO.
- Verdict: excellent **script/storyboard + timing** generator (SceneScript JSON, hook-first `--short`, parallel browser scene rendering). Weak **art**: flat pastel shapes, abstract unlabelled diagrams, small bottom captions, occasional truncated Russian words. Best used as the writer/planner, with the visuals rendered by whiteboard-animator or our own 2D renderer.

## Reusable engine: `scripts/cartoon_engine.py` (+ episode scripts)

`MoneyPrinterTurbo/scripts/cartoon_engine.py` holds the shared library (Edge TTS with word marks, `caption`, `label`, `leader`, `character`, three scene modes: `heat`, `depth`, `permafrost`). Do **not** edit it per episode — import it and write a scene file:

```python
sys.path.insert(0, "scripts")
from cartoon_engine import FFMPEG, S, SS, W, H, FPS, character, label, leader, lerp, ease, synthesize, audio_duration
```

Working example: `scripts/cartoon_mariana.py` → `storage/cartoon-mariana.mp4` (29.8 s, 720x1280, depth/pressure explainer; 894 frames ≈ 90 s). Pattern that works: **one continuous scene whose state is derived from `depth_at(t/duration)`** (piecewise easing through the narration beats) instead of cutting between shots — the camera never blinks and captions carry the story.

Rules learned the hard way on that episode:

- **Surroundings in Russian, not English.** Test frames shipped `depth` / `heat` / `permafr` — untranslated placeholders read as a bug.
- **Reserve the bottom ~170 px for captions** and keep scene labels above it; otherwise the «дно» label, the depth callout and the caption stack into one blob.
- **Clamp any moving label** (`y = max(TOP, min(BASE - h, y))`) so the depth read-out never slides into the ruler end or the frame edge.
- **Subtitles must be phrases, not words**: build cues from the narration text with a max of 2–3 words, breaking only at sentence/comma boundaries, and strip trailing `,.!?—`. Word-by-word cues from raw marks produce single words («поставили») and mid-phrase splits that read as broken Russian.
- **Tie numbers to physics in code** (`atm = depth / 10`), so the badge is always consistent with the ruler position.
- **Anchor actions to words, not to fractions of the timeline.** Proportional phases (`p < 0.4`) drift out of sync as soon as the TTS pace changes. Keep the Edge word marks, look up the start time of a keyword (`word_time(marks, "солнца")`) and drive each event from that timestamp — bolt appears on «молния», badge on «тридцати», sun on «Солнца», shockwave on «гром». Example: `scripts/cartoon_lightning.py` prints its event map, so you can verify against the render. Verify sync by extracting frames a frame before and after each event clock.
- **PIL `d.text()` takes a single (x, y) tuple — never a list of points.** Episode scripts that scale a 1x coordinate system with a helper `P((x1,y1),(x2,y2))` for polygons/lines must NOT reuse it for `d.text`/`d.textbbox`: a list passed as xy crashes inside `ImageText._split` with a cryptic `IndexError: list index out of range`, or silently renders at the wrong place. Make a separate `XY(x, y) -> (X(x), X(y))` helper for text.
- **Keep the left ruler column (≈90 px) reserved**: depth-scale tick labels collide with big counters placed at x=36. Place large text blocks after the ruler, or move the ruler.
- **Organic networks** (mycelium, veins, roots): generate a seeded parent/child node graph, draw each edge as a **wavy polyline** (`hypha()`) with width shrinking by depth, reveal edges by a per-edge `birth` value so growth animates outward, then add contact detail (arcs wrapped around root tips + bright dots) where the network meets the host. A plain straight-line graph reads as an abstract constellation; the wiggle + contact points sell it.
- Verify before delivering: sample 4–5 timestamps with `ffmpeg -ss`, `hstack` them into one contact sheet and check with vision.

## Detailed art via Inkscape (SVG -> PNG -> animated in PIL)

When PIL primitives look too cheap, draw the art as **SVG** and let Inkscape rasterise it, then animate the resulting PNG layers in PIL. Inkscape is installed at `C:\Program Files\Inkscape\bin\inkscape.exe` (1.2.2) and exports from CLI:

```bash
"/c/Program Files/Inkscape/bin/inkscape.exe" --export-type=png \
  --export-filename=art/bg.png --export-width=1440 art/bg.svg
```

- Export at **2x** of the final inline size (720x1280 video -> 1440 width) and downscale with LANCZOS in PIL: sharp edges, no jaggies.
- Cost: ~3 s per simple SVG, **~12 s** for a scene with blur filters (`feGaussianBlur` is the slow part) — export each layer once and cache the PNGs, never per frame.
- Recommended layer split: `bg.svg` (environment, exported once), `ant.svg`/subject (once, then move/rotate in PIL), `stalk.svg` (scaled per frame to animate growth), `wound.svg` (fixed overlay where the parasite breaks out).
- **Z-order tells the story**: paste a growing stalk *before* the subject so it reads as emerging from inside the body, then paste the wound overlay on top of the subject at the emergence point. Drawn the other way round it looks like a mushroom stuck onto the animal.
- Art that survives review: layered depth (blurred background leaves + sharp foreground leaf), grain/crumble texture in soil (hundreds of 2-4 px ellipses), contact shadows under every object, rim light along the top edge of bodies, and wound + hyphae threads spreading over the host's shell.
- Keep art files in `MoneyPrinterTurbo/art/*.svg` with the episode script in `scripts/cartoon_<topic>.py`; example: `art/cordyceps_bg.svg` + `scripts/cartoon_cordyceps.py`.

## Honest limits

Character is a primitive rig (ellipse head, rounded body, stick limbs, walk/shiver/point). For art on the level of a real After Effects explainer, draw assets as **SVG** (paths from Illustrator/Figma) and render with resvg or headless Chrome instead of PIL primitives — the timing/caption layer above stays the same.
