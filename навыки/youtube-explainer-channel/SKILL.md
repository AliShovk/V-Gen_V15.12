---
name: youtube-explainer-channel
description: Use when making a Russian YouTube explainer video.
version: 1.0.0
metadata:
  hermes:
    tags: [YouTube, video, Manim, narration, research]
---

# Russian YouTube explainer channel — from topic to delivered file

Class of work: the user wants a finished, watchable explainer video (not a plan), in Russian, for a channel he is building. This skill covers the whole chain: what is worth making, how long, which engine, and how to render it so the voice and picture stay locked.

## 1. Validate the topic against real numbers, never on taste

Pull search results sorted by views, then compare **format ceilings** — the same topic can have a 10M ceiling long-form and a 1k ceiling as a short.

```bash
# sp=CAMSAhBM = sort by view count. Results page only; trending/API endpoints are dead ends.
uvx yt-dlp --proxy http://127.0.0.1:10809 -J --flat-playlist \
  "https://www.youtube.com/results?search_query=<urlencoded-query>&sp=CAMSAhBM" > out.json
```

Parse `entries[]` for `title`, `view_count`, `duration`; split into all-formats, long-form (>120 s) and shorts (≤90 s) and take the max of each. A topic qualifies when it has both a high long-form ceiling and an obvious misconception to overturn — the myth is the hook, the number is the market.

Measured ceilings for this niche and the method behind them: `references/ru-niche-ceilings.md`.

**Rules that came out of that data:**
- English-language hits distort the picture; filter to Cyrillic titles before judging the RU ceiling.
- `youtube.com/feed/trending` redirects to the home page when logged out and `youtubei/v1/search` returns HTTP 400 — do not spend calls on them, go straight to the results page with the `sp` filter.
- Anything over ~50M in these searches is usually a POV/meme clip, not an explainer: check the title before treating it as a target.

## 2. Pick length and format from the ceilings

- In RU science/explainer, short-form tops out around 25–200k while the same subjects reach 3–10M as 6–15 minute videos. **Default to a 4–8 min 16:9 explainer**, then cut a 30 s vertical teaser from the three strongest scenes for Shorts.
- Shorts still matter for channel growth, but treat them as trailers for the long video, not as the product.
- 4 minutes is the sweet spot our pipeline can actually fill with substance: 14–16 scenes, ~24 s of narration each, ~400–450 words.

## 3. Script shape that survives a swipe

Episodes already rendered and the vetted candidate list (so a series does not re-research the same topics): `references/fact-bank.md`.
- Hook in the first 1–2 seconds as a question that contradicts the textbook: «Эверест — самая высокая гора. Это правда, но только наполовину».
- One misconception per video, then 3 definitions/answers, then a closing line that reframes instead of summarising («линейка решает больше, чем гора»).
- One idea per scene; the on-screen claim is a short sentence plus a number, never a paragraph.
- Write narration first, scene visuals second — audio lengths drive the render, not the reverse.

## 4. Narration: Edge TTS, one file per scene

```python
com = edge_tts.Communicate(text, "ru-RU-SvetlanaNeural", rate="-4%")
```

- `ru-RU-SvetlanaNeural` at `rate="-4%"` is the approved voice; `ru-RU-DmitryNeural` for a male documentary read. piper medium voices were rejected as robotic — do not fall back to them.
- One utterance per scene → `vo_<topic>/vo{i}.mp3` → measure with ffprobe → `durations_<topic>.json`. Per-scene files are what make the timing lock possible.
- Keep the durations filename topic-specific; a re-voiced track then only needs a new json, not code edits.
- **Synthesize sentence by sentence with retries, then concat.** Edge TTS randomly answers `NoAudioReceived` for ordinary Russian sentences — the same sentence often succeeds on the next attempt, so a single long request can kill a whole render for no reason. Loop each sentence up to ~6 times with backoff, treat an output under ~2 KB as a failure, join the parts with `ffmpeg -f concat -c:a libmp3lame`, and offset each part's word marks by the accumulated duration. Per-sentence synthesis also gives natural pauses between sentences. Works for both Manim scenes and the PIL cartoon engine (`cartoon_engine.synthesize()` implements it — import rather than re-hand-roll).
- **The concat demuxer resolves paths relative to the list file**, so the list must hold bare basenames (`file 'part00.mp3'`). Writing full paths makes ffmpeg open `dir/dir/part00.mp3` and fail with exit code −2.

## 5. Engine choice

| Need | Engine | Note |
|---|---|---|
| Diagrams, geometry, scale, cross-sections, counters | Manim CE | the workhorse for this channel |
| Hand-drawn reveal of a finished illustration | whiteboard-animator | faster, livelier |
| Exact motion inside a scene | PIL frame renderer (`scripts/cartoon_engine.py` + episode script) | full control, slower |
| Real footage + burned captions | MoneyPrinterTurbo | needs footage; no Pexels key yet |
| Script/storyboard only | chalkboard (`--no-images`) | good writer, weak art |

No 3D: low-poly Blender was tried and rejected — do not propose it again.

## 6a. 2D cartoon shorts (`scripts/cartoon_engine.py` + episode script)

For «факт за 30 секунд» vertical shorts: import the shared engine from `MoneyPrinterTurbo/scripts/cartoon_engine.py` (Edge TTS with marks, `character`, `label`, `leader`, `lerp`, `ease`, `synthesize`, `audio_duration`) and write one episode file per topic — never fork the engine. Working episodes: `cartoon_mariana.py` (depth/pressure), `cartoon_inner_ocean.py` (drill through strata), `cartoon_mycelium.py` (organic network), `cartoon_vostok.py` (ice + drill + subglacial lake).

- **One continuous scene, state derived from narration progress.** `depth_at(p)` (piecewise easing through story beats) drives camera position, badges and reveal; no cuts, so nothing can desynchronise.
- **Tie display numbers to the same formula as the drawing** (`atm = depth / 10`) — a badge that drifts from the ruler position is the defect reviewers catch first.
- All on-screen words Russian; unresolved English placeholders (`depth`, `heat`, `permafr`) read as a bug.
- Reserve the bottom ~170 px for captions, clamp moving labels into the frame (`max(top, min(base - h, y))`), and keep insets off the central subject — an inset over the network/organ it explains kills the diagram.
- Captions: 2–3 word phrases cut from the narration text at sentence/comma boundaries, trailing punctuation stripped, font stepped down (50 → 34 px at 720 wide) until the phrase fits — there is no automatic wrapping.
- Organic networks need a wavy polyline per edge (`hypha()`), width shrinking with depth, per-edge birth time for outward growth, and contact arcs where they meet the host; straight lines read as an abstract constellation.
- **Kill the art problems before the render**: draw 3–4 frames at target timestamps, `hstack` them and review, fix, then render. A 30 s episode is ~90 s of rendering as a rule, so a full render is cheap but iterating on 900 frames is not.

## 6b. Manim long-form, narration-locked

Setup: `uv venv manim-env --python 3.11 && uv pip install --python manim-env/Scripts/python.exe manim`. Cyrillic: `Text(..., font="Consolas")`. White background + colourful flat shapes + a pictorial element in every scene — dark 3B1B-style frames were rejected as primitive.

- In `construct()`, end with `self.wait(max(0, DUR[IDX] - self.renderer.time))` where `DUR` is loaded from the topic's json with an env-var override. Each scene clip then ends exactly on its phrase.
- Render draft with `-ql` scene by scene, final with `-qm` (16 landscape scenes ≈ 3–5 min).
- Concat with the concat demuxer `-c copy`, then build the audio track per segment with `[i:a]apad=whole_dur=<scene_len>[ai]` + `concat=n=N:v=0:a=1`, then `-c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart`.
- **Build ffmpeg argv in Python and call `subprocess.run([...])`.** Assembling the filtergraph through `eval "$FF -filter_complex ..."` in bash breaks on quoting and silently leaves a zero-byte wav.

Authoring pitfalls that each cost a re-render:

- Every point must be 3D: `Polygon((-4, -3), ...)` of 2-tuples raises `could not broadcast input array from shape (1,2) into shape (1,3)`. Use a `P(*pts)` helper returning `np.array([x, y, 0])`.
- Never pass a mobject to `Line()`: `Line(dot, dot + RIGHT*3)` raises `NotImplementedError` — use `dot.get_center()`.
- Anchor labels by fixed coordinates, not `next_to` on a full-width dashed line: that pushes the text off-frame and you ship a bare «у» instead of «уровень моря». Place inside the margins with `move_to`.
- A measurement arrow must touch what it measures; add a short dashed shelf from the arrow top to the apex.
- Build silhouettes apex-first in one pass (base → shoulder → peak → shoulder → base); reusing the peak x for both shoulders self-intersects the polygon and renders as folded paper.
- QA stills at **scene mid-points** (`start + 0.5*duration`), never at nominal boundaries — boundaries land in the pad tail and report false "empty frame".

## 6c. Vgen pipeline — engineering episodes with a fact gate (45–60 s, 1080x1920)

This section is for the external Vgen_041126/Skia repository only.
For the local V-Gen_V15.12 engine follow [AGENTS.md](../../AGENTS.md).

Repo `C:\Users\Ali PC\Vgen_041126`, run with the MoneyPrinterTurbo venv python:

```bash
python -m vgen.pipeline episodes/<slug>/project.json --out out
python -m vgen.pipeline episodes/<slug>/project.json --factcheck-only   # gate only
```

Eight stages: research → engineering → script → **fact check (hard gate)** → voice → storyboard → animation → sfx/encode. Artifacts land in `out/<slug>/`: `research.md`, `engineering.md`, `script.md`, `storyboard.json`, `factcheck.json`, `voice.wav`, `subtitles.srt`, `words.json`, `assets/frames/`, `final.mp4`. Full episode JSON template: `references/vgen-episode-schema.md`.

- **Fill every project field before the first run.** Stages read keys one at a time, so each missing key costs a separate full run (`title` → `sources` → `engineering.details` → `scenes[].objects` → `timeline`). One pass over the schema replaces five failed runs.
- **Voice is cached per episode** (`voice.mp3` + `marks.json`). Changing anchors, captions or a renderer reuses the audio — re-renders cost frames only, never new TTS.
- **Render in a background process and poll.** 45 s at 30 fps is ~1370 frames ≈ 9–10 min; a foreground `terminal` call hits its timeout and leaves a truncated log. Use `background=true, notify_on_complete=true`, then poll the log.
- **A topic = one renderer file + one episode JSON.** `renderer` selects `vgen/renderers/<name>.py`, which must expose `render(scene_name, t, ctx)` returning a PIL image; `ctx` carries `scene_t`, `scene_dur`, `total`, `caption_text`, `caption_hl`. Do not touch `animation.py` to add a topic — keep it generic (`project.get("timeline") or {}`, and guard optional anchors).
- **Never rewrite a shared module by index slicing.** Replacing `s[start:end]` in `vgen/stages.py` silently deleted the stage writers and every later run died with `AttributeError: module has no attribute 'write_research'`. Patch exact strings (the `patch` tool), then confirm the module still exports what the pipeline calls: `python -c "import vgen.stages as s; print([n for n in dir(s) if not n.startswith('_')])"`.
- **Russian numerals in the fact gate.** Compounds must resolve to one number («восемьсот двадцать восемь» → 828). Two traps: hyphenated ranges («шести-восьми», «десять-двадцать») get summed into 14/30 unless the parser flushes on `-`; and decimals must normalise identically on both sides (`1,5` vs `1.5`), or a fully sourced number is reported as unsupported. Read `factcheck.json` → `unsupported` before rendering; the gate stops the pipeline otherwise.
- **`caption_style: "highlight"`** builds captions from the Edge marks in chunks of ≤4 narration words, painting `keywords` lime. Break chunks only at `. , ! ?` — breaking on an em dash leaves captions ending in «—», which reads as truncated.

### Making a machine cutaway readable

Flat engineering diagrams fail for two reasons only: no contrast, no anchored meaning.

- **Never paint a dark machine into a dark tunnel.** A saturated body (orange reads as «machine» instantly) plus a soft halo behind it and a bright rim on the working end; charcoal-on-black collapses into a blob at phone size.
- **Place parts by geometry, not by a fraction of the sprite.** The cutting face must sit exactly at the tunnel's leading edge: `x = head_x - w`. An offset like `head_x - 0.86*w` looks plausible in code and buries the cutterhead inside the body.
- **Zoom by centring on the subject**, not the scene midpoint — a crop centred on the frame slices the machine out and leaves only rock and rams.
- **Label the anatomy with leader lines** («ротор», «щит», «домкраты», «обделка»); a labelled schematic survives simplification far better than an unlabelled one.
- **Draw lining rings closed**: two arcs with gaps at the springline read as brackets; a full ellipse outline plus joint ticks reads as a tube.
- **Judge frames one at a time, at delivery size.** Five-thumbnail contact sheets make the eye invent overlaps that are not there; render one full frame, crop the interesting band, re-check only after a real change.

## 7. Verify before delivering

```bash
ffmpeg -hide_banner -i final.mp4 2>&1 | grep -E "Duration|Stream #"   # duration + both streams present
ffmpeg -hide_banner -i final.mp4 -af volumedetect -f null - 2>&1 | grep mean_volume
# 5 frames at scene mid-points → hstack → vision check for clipping/overlap
```

Check specifically: audio track exists (a concat of silent scene clips is the classic defect), labels inside frame, arrows aligned, narration ends with the picture.

## 8. Deliver

`MEDIA:<absolute path>` plus a short scene-by-scene outline, what was fixed during the build, and 2–3 concrete next steps (teaser cut, thumbnail, next episode). The user judges by watching — never describe the video instead of shipping it, and open the file in a player (`cmd //c start "" "<path>"`) as part of delivery.

**«делай» / «продолжай» / «импровизируй» mean ship now.** Do not answer those with a menu: take the strongest candidate from your own shortlist, add one sentence on why, and render it. When he gives creative latitude (цвета, рисунки), spend it on art — palette, extra characters, decorative detail — not on asking which style he wants.
