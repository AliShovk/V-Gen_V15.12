# Puppet animation: moving a character inside a still frame

Use when the ad needs characters that visibly move but there is no video model (no Kling/Seedance key)
and no GPU. This produces head movement, blinking and speech-synced mouths from a single generated
frame. Quality is roughly 7/10 — convincing at phone/social size, not for a hero shot.

## Why not free image-to-video

Checked and abandoned (do not repeat the search): the public HF **image-to-video Spaces are dead**.
Of a dozen candidates, `guardiancc/image-to-video-cog`, `mrcuddle/I2VGenXL-Text-Image-To-Video` and
`mrcuddle/SDXT-Image-To-Video` return `RUNTIME_ERROR`/`BUILD_ERROR`, `Lightricks/ltx-video-distilled`
times out on connect, `akhaliq/ltx-video-distilled` 401s, and the one live-looking Wan 2.2 space
(`Upsampler/wan-2-2-14b-image-to-video`) never answered. A run over four spaces produced nothing.
Treat free I2V as unavailable; real I2V needs a paid key.

## What actually works: smooth displacement fields

Do **not** cut a region out and paste it back offset — the seam and the hole behind it are visible.
Build a per-pixel displacement field from Gaussian blobs and resample the whole frame once:

```python
dy += gauss(cx, cy, sx, sy) * amp * np.sin(2*np.pi*freq*t + phase)
frame = warp(base, dx, dy)      # bilinear sampling of (x+dx, y+dy)
```

Blobs that earn their keep, all cheap:

- **head bob** — one blob per character, amplitude 3-3.5 px, ~0.3 Hz, different phase per character;
- **body sway / breathing** — a bigger, softer blob at the chest, ~2 px;
- **boil** — a whole-frame offset of ±0.6 px at ~0.9 Hz plus a little noise. This is the classic 2D
  trick that stops a still from looking frozen; it costs one line.

120 frames of 800x1440 take ~2.5 minutes in pure numpy — no scipy needed.

### A warp cannot open a mouth

This was the key mistake: warping the jaw does **not** read as speech, because the source frame has no
dark cavity to reveal — pixels just stretch and the mouth line slides. The lips must be **repainted**,
and painted on a separate RGBA layer that is Gaussian-blurred before compositing, otherwise the patch
reads as a sticker:

1. skin-coloured ellipse over the existing mouth line (sample the skin colour from the face, never guess it);
2. concentric ellipses in dark red/brown for the cavity, so it has a gradient instead of flat fill;
3. a light lower-lip and an optional teeth sliver only at the widest moment;
4. a soft dark ellipse *above* the lip to anchor it in the face;
5. blur the whole layer ~2.2 px, then `Image.alpha_composite`.

Openness comes from a speaking envelope, not a raw sine: `env = min(1, (t-t0)/0.12, (t1-t)/0.15)` times
`0.55 + 0.45*sin(2π*5.2*t)` — a ~5 Hz flutter inside the line, zero outside it. Read the dialogue windows
(and who speaks when) from the storyboard so mouths move on the right lines.

### Blinking

Sample the cheek colour under each eye, draw a filled ellipse of that colour over the eye plus a dark
lid arc, weight the alpha by `1 - |t-t0|/0.09` over ~5 frames, and offset the two characters' blinks
(they must not blink in unison).

## Getting the coordinates

Overlay a labelled grid (magenta every 100 px, thin every 50, yellow coordinate labels) on the frame and
ask a vision pass to read off head boxes, eye centres and mouth centres in original coordinates. It
returns usable numbers (±10-20 px). Two traps: a crop taken too high shows only foreheads, and vision
times out on images above ~900 px wide — downscale before asking.

## Reviewing the result

- Build a **contact sheet** (3 frames side by side, labelled) and vision-check once instead of three times;
- verify at the end with a numeric check on the *finished* video — `mean(|frame_a - frame_b|)` should be
  clearly non-zero (3-4 here), proving the shot animates rather than sitting still;
- words like "pasted", "sticker", "cutout" in the review mean the feathering/colour matching needs work,
  not that the approach is wrong.

## Animating a whole ad: what each kind of shot needs

The effect must be chosen per shot, not copied across all of them:

- **People facing camera, with a line** → head bob + breathing + a repainted speaking mouth.
- **People facing away** (the buyer seen from behind in a panic beat) → head shake (X amplitude 10-12 px at
  ~1.7 Hz reads as "no, no, no"), plus a whole-frame tremble `shake` of ~0.9 and a wobbling prop.
- **An object on camera** (a phone in hand) → the object's own blob with a slow sway plus a single
  "pulse" bump timed to the tap; no faces involved.
- **Empty interior** → nothing character-like is available, so animate the environment: a blob over the
  shower for drifting steam, a blob on the plant for a slow sway, and one very soft wide blob as a
  breathing camera. Mean frame-to-frame difference lands around 3 — enough to stop it looking frozen.
- **Finale with two people, narrator speaking** → bobs, body sway and a **single nod** per person, but
  **no mouth movement**: the narrator is off-screen, and animating their lips would be wrong.

A single smooth bump in time (a nod, a tap) is a `pulse` mover: `sin(π·(t−t0)/(t1−t0))` inside the
window, zero outside. Sine movers run forever; pulses punctuate.

## Blinks: three warnings

1. **Do not trust a vision estimate of eye coordinates on small faces.** On the finale shot the faces are
   half the size of the dialogue shot, and the returned eye positions were ~60 px too high, so the lids
   landed on the forehead — a second pair of eyes, the most jarring artifact in the whole ad. Verify by
   drawing the lid and *looking at the result* before rendering the full shot.
2. **Objective fallback:** cartoon irises are dark, so a row profile of dark pixels inside a tightly
   cropped face box finds them (`lum < 110`, print the runs per row). It worked for one face and was
   polluted by hair/eyebrows on the other — restrict the box hard, and print blob width/height as a
   sanity check (a 100 px tall "eye" blob is hair).
3. **A skin-coloured patch over the eye reads as a sticker** no matter how it is feathered. At this scale
   it is only acceptable as a *fast* blink: cap the window at ±0.05 s (3 frames) so it registers as a
   reflex rather than a still image of a decal, and keep the lid patch close to the eye's own size — a
   generous oversized ellipse looks worse, not safer. If the face is small in frame, ship no blink at all;
   three shots of head/body motion carry the scene fine.

## Iterating cheaply

Re-render only the frames you changed. `render_shot(..., frame_range=(a, b))` skips everything outside the
range while the untouched PNGs stay on disk, so a blink fix costs ~10 frames instead of 210 — then re-encode
and rebuild the ad. Treat each full render as ~1 s per frame at 800x1440.

Verify motion numerically in the **finished** video, per shot (`mean(|frame_a − frame_b|)` on two frames of
the same shot). Values around 3-6 confirm movement; a shot near zero means its movers are too subtle —
the first pass of the finale sat at 1.6 and had to be strengthened.



The build script loops shots as `(source, duration, zoom, texts)`. Pass an already-animated clip with
`zoom = None` and the loop skips `-loop 1` and `zoompan`, applying only the overlay and the scale:

```python
if zoom is None:  filters = ["scale=1080:1920", "fps=30"] + texts + ["format=yuv420p"]
cmd = ["ffmpeg", "-y"] + (["-i", src] if zoom is None else ["-loop", "1", "-i", src]) + ...
```

Any file referenced this way must already exist in the output directory: the script's copy loop only
pulls stills from the frames directory and raises otherwise.
