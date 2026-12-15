# Free path: Pollinations for frames + TTS, ffmpeg for motion

Verified end to end on this machine: a 16.5 s vertical ad (1080x1920, h264+aac) built from
AI frames and a Russian voice-over, with no paid key.

## 1. Pollinations as an OpenAI-compatible image provider

- Get a key at `https://enter.pollinations.ai/keys` (starts with `sk_`).
- Use base URL **`https://gen.pollinations.ai/v1`**. The legacy `https://image.pollinations.ai/prompt/...`
  endpoint now returns **402** for everyone — with a key, without a key, with `referrer`, on any model.
  Do not waste time on it.
- Register it in the app as protocol `openai`, capability `image`, e.g.
  `id: pollinations-image`, and list the models you want. `GET {base}/models` works with the key and
  returns **21 image models**, all `paid_only: false`, e.g. `black-forest-labs/flux.1-schnell` (0.002),
  `black-forest-labs/flux.1.1-pro` (0.03), `black-forest-labs/flux.2-klein-4b` (0.005),
  `tongyi-mai/z-image-turbo` (0.004), `openai/gpt-image-2`, `openai/gpt-image-1-mini`.
- Prices are in **pollen**; there is no public balance endpoint (`/v1/credits`, `/v1/me` → 404,
  `/account/balance` → 403), so the user checks the balance in the web console.

### Two app patches are required, not optional

1. **`providers/openai.ts` — b64 responses.** Pollinations returns `data[0].b64_json` and **never a `url`**,
   while the stock `generateImage` demanded `data[0].url` and threw `No image URL returned from OpenAI`.
   The patch falls back to `Buffer.from(b64,'base64')` + `saveArtifactAt(uploadDir/frames, <ulid>.png)`.
   Any OpenAI-compatible provider that answers with base64 needs this.
2. **`ratioToImageOpts` in `api/projects/[id]/generate/route.ts` — sizes.** The stock 2K sizes are
   rejected: `1440x2560` → `400 height should be ≤ 1440`, and FLUX 1.1 Pro additionally demands
   multiples of 32 (`810x1440` → `400`). Use `800x1440` (9:16), `1440x800` (16:9), `1440x1440` (1:1).
   Frames then come out 800x1440 and get scaled/cropped during editing.

### Model choice is not cosmetic

`flux.1-schnell` ignored the brief: it drew a fish-shaped pastry instead of a paw on a lever and
invented a girl who is not in the script. `flux.1.1-pro` produced the intended orange tabby barista,
cup, coffee grounds and sparrow. When a frame is off-model, change the model before changing the prompt.

### The storyboard fields are the real prompt — shorten them

The app feeds `shots.start_frame_desc` (here ~1.4 k characters of Russian plus a Chinese
`visualStyleTag`) directly to the image model. Replacing those fields with a **concrete English
paragraph of ~500 characters** (subject, framing, lighting, palette, then `9:16 vertical`) raised
adherence more than any model swap. Image models follow English better than Russian, and the picture
carries no text anyway — the wording goes in as ffmpeg subtitles.

Frames land in `uploads/projects/<projectId>/<versionDir>/frames/`; the app names them `.png` while
the bytes are JPEG. That matches the app's pre-existing behaviour on the URL path, so leave it.

### No video models

Pollinations carries text, image, 3d, audio, realtime and embedding models — **no video**. So
`single_video_generate` and `previz_generate` still need Kling/Seedance. The free route animates the
finished frames with ffmpeg.

## 2. Russian voice-over via Pollinations TTS

```
POST https://gen.pollinations.ai/v1/audio/speech
{"model":"openai/tts-1","input":"Сварено с любовью.","voice":"nova","response_format":"mp3"}
```

Returned a 42 KB MP3 for Russian text. `openai/tts-1-hd` and `microsoft/mai-voice-2.1` are also listed.

## 3. Assembly recipe (ffmpeg)

Per shot: loop the still, slow push-in, burn the overlay.

```
ffmpeg -y -loop 1 -i s1.jpg -t 9 -vf "scale=1536:2560,zoompan=z='min(1+0.0007*on,1.22)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,drawtext=…,format=yuv420p" -c:v libx264 -crf 20 s1.mp4
```

Then join with a soft cut:

```
ffmpeg -y -i c1.mp4 -i c2.mp4 -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=8.5[v]" -map "[v]" -c:v libx264 -crf 20 out.mp4
```

And mux the voice-over onto the finished video:

```
ffmpeg -y -i ad.mp4 -i vo1.mp3 -i vo2.mp3 -filter_complex "[1:a]adelay=3600|3600[a1];[2:a]adelay=12300|12300[a2];[a1][a2]amix=inputs=2:normalize=0:duration=longest[aout]" -map 0:v -map "[aout]" -c:v copy -c:a aac -b:a 160k final.mp4
```

### Three pitfalls that cost real time

1. **Run ffmpeg with `cwd` set to the working directory and reference fonts by bare filename**
   (`fontfile=arial.ttf`). A Windows path inside a filter value breaks on the drive colon:
   `fontfile='C:/Windows/Fonts/arial.ttf'` → `No option name near '/Windows/Fonts/…'`.
2. **Cyrillic overlay text goes in a UTF-8 file** and is referenced with `textfile=`; never inline `text=`.
   Fade-in alpha: `alpha='if(lt(t,3.5),0,min(1,(t-3.5)/0.9))'`.
3. **Never pass `-shortest` when muxing the voice-over.** The audio ended at 14.0 s, so it silently
   truncated a 16.5 s video to 14.0 s. Let the video define the duration and pad the audio instead.

## Brief-driven ads: exact timings, overlay layout, QA loop

When the client hands you a finished shooting script with per-shot timings (e.g. 4/4/5/7/7 = 27 s),
do **not** run `shot_split`: its `minDuration = Math.min(8, maxDuration)` floor cannot produce 4- and
5-second shots. Insert the shots directly instead — `storyboard_versions` needs only
`id, project_id, label, version_num, created_at, episode_id`, and `shots` needs
`id, project_id, sequence, duration, camera_direction, status` plus the prompt fields. Give each shot
the English prompt in **both** `prompt` and `start_frame_desc` (the frame route reads the latter).
Then `single_frame_generate` per shot works normally.

### Hard cuts keep the timeline honest

Use hard cuts, not `xfade`. Each crossfade of duration d shortens the total by d, so a 4-transition
timeline loses 1.2 s and every absolutely-positioned voice line drifts out of place. With hard cuts,
absolute time simply equals the running sum of shot durations and a single `adelay` per line is exact.
Fast comedy editing wants hard cuts anyway.

### Overlay layout rules (both of these bit me)

1. **`drawtext` does not wrap.** A long caption is drawn straight past the frame edge and clipped —
the viewer sees `патель не может представить резул`. Break the line by hand with `\n` in the textfile
and keep each line to ~24 characters at 54 px on a 1080-wide frame.
2. **Stacked lines need explicit vertical spacing.** `y` is the top of the whole text block, so a 2-line
block at `y=0.78` grows ~5 % of the height; a second caption at `y=0.85` then collides with it and the
two render on top of each other. Budget the block heights (`fontsize × lines + line_spacing`) and leave
clear gaps: on the final card 0.60 / 0.70 / 0.80 / 0.87 worked.

### QA every generated frame before assembling

Check each frame with `vision_analyze` while it is still cheap to redo. Real misses from one 5-shot ad:

- A shot briefed as "customer imagines a bad bathroom" came back as a child in a **kitchen** with a
  clean bathroom in the bubble. The model treats "a bathroom" as a fine bathroom — you must enumerate
  the flaw: "crooked wavy walls tiled unevenly, mismatched clashing patterns, huge extra offcuts,
  thick uneven grout, cracked mirror, dripping pipe". It then also baked the literal word NIGHTMARE
  into the art.
- A showroom two-shot drifted into a different room with different characters; naming both people,
  their clothes and their exact action in the same sentence fixed it.
- Also verify the **assembled** video at each text timestamp, not just the source stills: both layout
  bugs above were invisible in the stills and obvious in the rendered frames.



## Putting a real-looking product UI on a screen inside the frame

When the ad needs a phone showing the product, generate the still with the screen as a plain glowing
area (ask for "screen facing the viewer") and composite the UI over it afterwards.

1. **Build the UI as HTML/CSS and render it with Chrome's own screenshot.** The browser harness's
   `capture_screenshot` timed out at an 880x1800 viewport; the CLI does not:
   `chrome.exe --headless=new --disable-gpu --hide-scrollbars --window-size=880,1800 --user-data-dir=<tmp> --screenshot=out.png file:///C:/path/mock.html`
   Give it its own `--user-data-dir` or it conflicts with an already-running Chrome.
2. **Find the display quad, then converge by scaling.** Automatic edge detection failed: the blurred
   background is dark too, so a "first dark run" scan latches onto the wrong edge. A visual corner read
   was close but ~12 % too small on every side. The loop that works: composite → zoom-crop → ask a
   vision pass which edges are off → scale the quad about its centroid (`p' = c + k(p−c)`); k = 1.14
   landed it exactly. Do not expect to nail the quad first try.
3. **Warp with a homography.** Solve the 8-unknown DLT for the **destination → source** map — PIL's
   `Image.transform(..., Image.PERSPECTIVE, coeffs)` expects that direction, and solving it the other
   way produces a nonsense warp. Paste through a rounded-corner mask with a small Gaussian blur.

### Three more traps

- **CSS:** two opaque `repeating-linear-gradient`s in one `background` do not stack into a grid — the top
  one hides the bottom, so the first mock rendered as bare stripes with no vertical grout. Draw grout
  lines with transparent gaps over a solid base colour.
- **Keep the mock's numbers self-consistent.** A first pass showed a 2400×1800 mm floor labelled
  "12,4 м²" — any tiler spots that instantly. 2.4 × 1.8 = 4.32 m², so the screen now reads 4,8 м² with a
  10 % allowance and a 19 700 ₽ total matching the 4 100 ₽/м² unit price on the other screen.
- **Vision calls time out on large images.** A 920×1520 review crop timed out twice; the same content at
  ~570 px wide went through. Send crops, not full renders.

## Delivering the work to the user

The finished mp4 goes to the chat as `MEDIA:<absolute path>`; copying it somewhere without spaces
(e.g. `C:/acs_out/`) also keeps later ffmpeg passes free of path-escaping problems.
