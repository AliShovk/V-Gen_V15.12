---
name: threejs-toon-scenes
description: "Use when asked for a cartoon 3D scene, model, or video."
version: 1.0.0
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [threejs, webgl, 3d, toon, cartoon, mascot, video, ffmpeg, cdp]
    category: creative
    related_skills: [p5js, claude-design, shorts-video-pipeline]
---

# Toon 3D scenes as one HTML file, and video out of them

Class of task: «сделай 3D модель / мультяшную сцену», «сделай видео с меняющимся ракурсом»,
an interactive product/promo 3D scene. The deliverable is a **single self-contained HTML**
(three.js inlined, opens offline) plus, when asked, a **frame-accurate MP4**.

Reuse the published toolchain instead of rebuilding it: **github.com/AliShovk/3DAngen**
(`tools/build.py`, `tools/still.py`, `tools/render.py`, `tools/encode.py`, demo scenes in `src/*`).
Local copy lives in `C:\Users\Ali PC\3DAngen`. Write a new `src/<name>/index.html` and run the tools.

> This is the short variant of `threejs-3d-scene` (same territory, same toolchain). The long one additionally
> carries camera-framing maths, the lighting/point-light discipline, the character rig + retrofit
> (`Object3D.attach` pivots on an already-built model), motion-verification numbers and the vision-critique
> rules — load it for any character/animation work. When the two disagree, `threejs-3d-scene` is canonical.

## Deliverable defaults (this user)

- One HTML file on the Desktop, named after the subject (`mascot-3d.html`, `cigar-3d.html`), delivered as `MEDIA:<path>`
  and also opened in his browser (`Start-Process <browser> <file>` — see browser pitfalls below).
- three.js **r158 UMD** inlined: `curl -sL -o three.min.js https://unpkg.com/three@0.158.0/build/three.min.js`
  (~650 KB, exposes global `THREE`). No CDN, no importmap, no addons — everything used must exist in core.
- Always render and attach a poster frame when the ask is visual; attach the MP4 when the ask is a video.
- Keep the sources in the 3DAngen repo (build scripts in `tools/`, frames/mp4 gitignored, `dist/*.html` committed).

## Build

Template keeps a `<script>/*__THREE__*/</script>` placeholder; `tools/build.py` replaces the first
occurrence and asserts no `<script src=` remains. Do not hand-inline a second copy of three.js into a
file that already has the placeholder — the marker check fails loudly and that is the point.

## Scene craft (the look that reads as "cartoon")

- **Toon ramp**: `MeshToonMaterial` + a 1-D `DataTexture` of 4 steps (≈58/132/205/255), `NearestFilter`,
  `generateMipmaps = false`. Everything (walls, appliances, character) shares it.
- **Outlines**: second mesh, same geometry, `side: THREE.BackSide`, vertex shader pushing
  `position + normal * thickness`. Thickness is in **object-local units**, so a mesh that is later scaled
  down loses its outline — give scaled hierarchies (a 0.2-scaled mascot) their own thicker material.
  Skip `PlaneGeometry` and sprites, and outline meshes below ~1.5 cm of radius look like noise.
- **Textures**: draw in canvas (`document.createElement('canvas')`) and wrap in `CanvasTexture` with
  `colorSpace = SRGBColorSpace`. Tile/stone/wood/checkers/flames/smoke/glow all come from there — no assets.
- **Grounding**: a radial-gradient plane decal under each object (and a separate small one per foot) does
  more for realism than raising shadow quality. `depthWrite:false`, `renderOrder > 0`, ~2 mm above the surface.
- **Light rig**: hemisphere + one shadow-casting key (spot or directional) + a cool fill + a rim light.
  Day/night = lerp of intensities, light colours and `toneMappingExposure`, never a hard switch.
- **Camera**: addons (`OrbitControls`) are unavailable in the UMD build — hand-roll damping over
  `az/pol/rad` spherical coordinates (~8 lines). Auto-rotation must rotate the **model**, not the camera,
  or the shot drifts away from the face.
- Keep the camera inside the room's front hemisphere: a wide azimuth sweep throws it through the back
  wall and one flat wall plane fills the frame.

## Measuring instead of guessing

The auxiliary vision model is useful for *what is in the frame*, unreliable for *exposure and composition*
— it calls any light surface "overexposed" and invents geometry errors. Gate fixes on pixels:

```python
from PIL import Image; import numpy as np
a = np.asarray(Image.open(shot).convert('RGB'), dtype=np.float32)
lum = 0.2126*a[:,:,0] + 0.7152*a[:,:,1] + 0.0722*a[:,:,2]
print(lum.mean(), (lum > 250).mean()*100, ((a.max(2)-a.min(2))/(a.max(2)+1e-6)).mean())
# 5×8 grid of block means pinpoints the hot region
```

Targets for a bright cartoon look: mean ≈150–175, clipped(>250) < 0.5 %, saturation ≥0.35. A "пересвет"
complaint is real only where the block mean is >220 **and** clipping is >1 %. Zoom with `vision_analyze`
`region=` crops for detail questions (face, laces, ash), one crop per question.

## Video export (5 s with changing angles = 150 frames at 30 fps)

Never screen-record and never rely on `requestAnimationFrame` timing. Drive the timeline yourself:

1. Scene exposes `?frames=1&fps=..&sec=..&port=..&w=..&h=..` and a `renderFrames()` that, per frame,
   advances the sim in fixed `dt = 1/120` steps, calls `cineCam(t)`, renders, then
   `WS.send('FRAME ' + i + ' ' + canvas.toDataURL('image/jpeg', .92))`.
2. Camera shots are a table `{t0, t1, a0, a1, p0, p1, r0, r1, y0, y1}` (az/polar/radius/target-Y) with
   smoothstep inside a shot and hard cuts between shots.
3. `tools/render.py` starts a WebSocket sink on a free port, launches headless Chromium with
   `--remote-debugging-port`, sets `Emulation.setDeviceMetricsOverride`, navigates, polls `document.title`
   (`WS_INIT → FR_<i> → FRAMES_DONE`) and writes `frames/f_<i>.jpg`.
4. `tools/encode.py`: `ffmpeg -f image2 -framerate 30 -i frames/f_%03d.jpg -c:v libx264 -pix_fmt yuv420p -movflags +faststart out.mp4`.

Transport, browser and code details that cost time are in `references/video-export.md` — read it before
writing a renderer from scratch.

## Pitfalls

1. **`const` declared after an init-time call** reads as `Cannot access 'X' before initialization` and
   silently kills the whole scene (blank canvas, counters stuck at their HTML default). Declare mode flags
   (`REC`/`FRAMES`/`CINE`) with `var` before any function that uses them, or move the block above the call.
2. **A page whose `requestAnimationFrame` never stops makes `--headless --screenshot` hang forever.**
   Use CDP `Page.captureScreenshot`, or give the scene a bounded frames mode.
3. **Frame files named `.png` while containing JPEG** → ffmpeg: `Invalid PNG signature 0xFFD8…`.
   Write the extension from the data-URL mime, and pass `-f image2` explicitly.
4. **Fetch from a `file://` page to `http://127.0.0.1` is blocked** (origin `null`, CORS/PNA). Use a
   WebSocket sink; it has no CORS preflight and carries the frame in one message.
5. **A browser started with `--headless` swallows later `Start-Process <browser> <url>` launches** — every
   new URL opens as a tab in the invisible instance and no window appears. Kill headless instances
   (`Get-CimInstance Win32_Process | ? {$_.CommandLine -like '*--headless*'}`) before opening a visible one.
6. **Chrome may not expose a DevTools port at all** (managed policy). Probe `/json/list` and fall back to
   Edge → Brave; do not conclude the pipeline is broken.
7. **The desktop preview pane cannot take a `?query` URL** (`ERR_FILE_NOT_FOUND`). Bake the flag into a
   separate build variant (`mascot-frames.html`) instead of appending parameters.
8. **WebSocket sink** needs `max_size` raised (frames are 200–400 KB base64) and a small `await` per frame
   for backpressure.
9. Windows shell: `taskkill //F //PID` and `cmd //c "…"` get mangled by MSYS and silently do nothing —
   kill via `powershell -NoProfile -ExecutionPolicy Bypass -File script.ps1` or `Stop-Process`.
10. Scene text/labels: the user reads the Russian HUD; keep «3D-СЦЕНА / Ходит / Танцует / Горит» wording
    consistent between scenes so the artefacts look like one product line.

## Verification before reporting done

- Cheapest way to *see* a local scene: `desktop_preview open` (Hermes pane). It cannot take query strings
  (pitfall 7) **and pages inside it cannot reach localhost** — no fetch/WS to the frame sink. For pixels use
  `computer_use capture(app='Hermes', mode='vision')` → `screenshot_path` → crop the pane with PIL →
  `vision_analyze` (only valid while that window is frontmost).
- `build.py` output exists and is ~650–750 KB; open it or capture a still — a built file that never
  rendered is not a deliverable.
- `render.py` reports `получено кадров: N / N`; `ffprobe` shows the expected `width/height/r_frame_rate/nb_frames/duration`.
- When a repo is involved, list the remote tree with sizes (a "[new branch]" push is not proof the big files landed).
