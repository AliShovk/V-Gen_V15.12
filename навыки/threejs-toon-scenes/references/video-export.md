# Video export: scene ↔ renderer contract

## Query parameters the scene must understand

| param | default | meaning |
|---|---|---|
| `frames` | off | enables deterministic render mode (no rAF, no HUD interaction needed) |
| `fps`   | 30 | output frame rate |
| `sec`   | 5  | duration; `total = fps*sec` |
| `port`  | 8766 | WebSocket sink port |
| `w`,`h` | 1280,720 | canvas backing size; also set `renderer.setPixelRatio(1)` |

`cine` (camera table without recording) is the same mode minus capture — useful for eyeballing the cut list.

## Scene side (three.js)

```js
async function renderFrames(fps, seconds){
  document.title = 'FR_START';
  const total = Math.round(fps * seconds);
  setAll(true);                       // lights/flames on
  mascotMode('walk');
  let t = 0; const dt = 1 / 120;
  for (let f = 0; f < total; f++){
    const target = f / fps;
    while (t < target - 1e-6){ time = t; stepFrame(dt); t += dt; }
    time = target;
    cineCam(target);                  // absolute camera per shot, no damping
    renderer.render(scene, camera);
    document.title = 'FR_' + f;       // progress channel for the driver
    WS.send('FRAME ' + f + ' ' + canvas.toDataURL('image/jpeg', .92));
    await new Promise(r => setTimeout(r, 8));   // backpressure
  }
  document.title = 'FRAMES_DONE';
}
```

- `stepFrame(dt)` must contain **everything** the animation mutates (lights lerp, flames, character pose,
  smoke) so a fixed `dt` reproduces a frame exactly.
- `preserveDrawingBuffer: true` on the renderer if you ever call `toDataURL()` outside the draw call.
- Keep the renderer size fixed in frames mode (`renderer.setSize(W,H,false)`), ignore window resize.

## Driver side (Python)

```python
class FrameSink:                       # websockets.serve on 127.0.0.1
    async def handle(self, ws):
        async for msg in ws:
            kind, idx, payload = msg.split(' ', 2)
            head, _, b64 = payload.partition(',')
            ext = '.jpg' if 'jpeg' in head else '.png'
            (out / f'f_{int(idx):03d}{ext}').write_bytes(base64.b64decode(b64))
```

Launch flags that matter:

```
--headless=new --remote-debugging-port=<free> --user-data-dir=<tmp profile>
--enable-unsafe-swiftshader            # WebGL still renders when no GPU is usable
--disable-background-timer-throttling --disable-renderer-backgrounding
--hide-scrollbars --window-size=<W>,<H>
```

Then CDP: `Page.enable` → `Runtime.enable` → `Emulation.setDeviceMetricsOverride` → `Page.navigate`
→ poll `Runtime.evaluate('document.title')` until `FRAMES_DONE` (also treat `FRAME_ERR`/`WS_FAIL` as fail).

Browser probing: try each installed Chromium binary in turn, wait ≤100 s for `/json/list` to answer, and
move on if it never does — a policy-managed Chrome answers nothing while Edge works fine.

## Encode

```bash
ffmpeg -y -f image2 -framerate 30 -i frames/f_%03d.jpg \
  -c:v libx264 -preset slow -crf 19 -pix_fmt yuv420p -movflags +faststart out.mp4
ffprobe -v error -show_entries format=duration,size \
  -show_entries stream=width,height,r_frame_rate,nb_frames -of default=nw=1 out.mp4
```

GIF variant: `-vf "fps=20,scale=640:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"`.

## Shot table that reads as "cinematic"

Six shots in 5 s works: wide push-in → frontal medium → side → high diagonal → low hero angle → pull-back.
Vary **azimuth, polar angle and radius together** — changing only azimuth produces six look-alikes.
Keep |azimuth| ≲ 1.1 rad in a kitchen/room interior, and put the character's face toward the camera at
least once in the first two shots.

## QA loop

1. Render 1 s (`--sec 1`) first: it proves the whole chain in ~15 s before spending time on 150 frames.
2. Build a contact sheet and inspect it once:
   `ffmpeg -i out.mp4 -vf "select='eq(n\,8)+eq(n\,35)+eq(n\,65)+eq(n\,95)+eq(n\,118)+eq(n\,145)',scale=640:360,tile=3x2" -frames:v 1 sheet.jpg`
3. Re-shoot only the offending shot; re-render all frames (cheap: 150 frames ≈ 10 s) rather than trying to
   patch individual frames.
