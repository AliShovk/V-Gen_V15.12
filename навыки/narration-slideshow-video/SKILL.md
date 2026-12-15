---
name: narration-slideshow-video
description: "Build a narrated 1080p slideshow video from screenshots."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux, macos]
metadata:
  hermes:
    tags: [video, slideshow, tts, ffmpeg, presentation, voiceover]
---

# Narrated slideshow video (screenshots → mp4 with voiceover)

## When to Use

Use when the user asks for a «слайд-шоу с озвучкой», a client presentation video, a product demo clip built from screenshots, or any narrated slideshow where the visuals are stills, not footage.

## Pipeline that works

1. **Capture stills** at 1440×900 (desktop) and 390×844 (mobile) with the browser tool; strip text selection and blur focus before every shot (`getSelection().removeAllRanges()`), or vision review will flag phantom “broken” UI.
2. **Write the script per scene** in a Python list: `(id, image, kicker, title, subtitle, narration, section, chips)`. Keep narration 1–2 sentences (~8–12 s of speech); long copy forces 20 s slides.
3. **Voice**: prefer a local neural model — `uvx --from piper-tts piper --model ru_RU-irina-medium.onnx --length_scale 0.96 --output_file N.wav` fed by stdin text. Models: `https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx` (+ `.json`). Offline, repeatable, no rate limits.
4. **Slides**: PIL 1920×1080 — dark brand gradient, brand lock-up top-left, section chip top-right, kicker + serif title + subtitle + chips on the left, screenshot card on the right with a soft shadow and 1 px light border, progress bar + `NN / MM` at the bottom. Title/outro slides: full-bleed photo with a left-to-right gradient and a facts panel. Full-bleed means **cover**: scale by `max(w/iw, h/ih)` and center-crop — a contain fit letterboxes the photo and frame review reads the side band as a rendering bug.
5. **Encode per scene**, then concat — never one giant filter graph:
   `ffmpeg -i slide.png -i voice.wav -filter_complex "[0:v]zoompan=z='min(zoom+0.00035,1.055)':d=<frames>:s=1920x1080:fps=30,setsar=1,format=yuv420p[v];[1:a]adelay=350|350,apad=whole_dur=<D>[a]" -map [v] -map [a] -t <D> -c:v libx264 -crf 19 -c:a aac -b:a 160k clip.mp4`, then `-f concat -safe 0 -c copy`. Identical codec params keep `-c copy` valid.
6. **Fades**: first clip `fade=t=in:st=0:d=0.7`, last `fade=t=out` + `afade`, both inside the per-scene filter.
7. **Normalize audio last**, copying the video stream: piper peaks near 0 dB with a mean around −20 dB, so the raw mix is quiet and clips. `ffmpeg -i out.mp4 -c:v copy -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k final.mp4`, then re-probe with `volumedetect` (target mean ≈ −18 dB, max ≈ −1.5 dB).

## Share budgeting ("65% on the admin panel")

Compute the *screen* share, not the word count: every scene adds ~1.2 s of padding, so title/outro dilute the emphasis. Formula: `admin = 0.65 × total` → with N_admin and N_other scenes, `voice_admin ≈ (0.65 × (voice_other + 1.2·N_total)) / 0.35 − 1.2·N_admin`. Practically: trim site scenes to ~8 s and let admin scenes run 9–13 s; print the resulting percentage from real durations before encoding.

## Pitfalls

- **edge-tts is rate-limited**: it returns `NoAudioReceived` after a successful call or two and writes 0-byte mp3s. Don't build a retry ladder around it — switch to piper.
- **ImageDraw ignores alpha on RGB canvases** — a “30% gold” chip renders as solid gold. Composite an RGBA overlay with `canvas.paste(panel, (0,0), panel)`.
- **Global `img{display:block}`** kills the `hidden` attribute in sliders — see the hotel skill; capture the slider's *second* frame deliberately.
- **Shadow**: blur 40, alpha ≤ 90, 8 px Y offset; heavier looks like dirt on a dark background.
- **Text over photos**: left-to-right gradient veil (alpha 225 → 95), not a flat 80% black — keeps the architecture visible while the headline stays legible.
- **Fonts**: on Windows use `C:\Windows\Fonts\georgia.ttf` + `segoeui.ttf`; both carry Cyrillic. Check with `f.getbbox("Шахристан")` before rendering 13 slides.
- **Verify**: extract 3–4 frames (`ffmpeg -ss T -i out.mp4 -frames:v 1 frame.png`) and run `vision_analyze` on them; then open the file in the user's player.
- **Re-encoding all scenes after one slide fix burns ten minutes**: keep per-scene clips on disk and skip any clip whose mtime is newer than both its slide PNG and its voice WAV. Delete only the changed clip(s), re-concat, then re-run the loudness pass — one slide fix becomes two encodes instead of thirteen.
- **Empty tables look unfinished on camera**: seed 2–3 demo bookings through the app's own API before capturing admin screenshots, and say afterwards that they are still in the DB and how to delete them. Realistic rows carry the story (“новые заявки”, load bars, revenue) better than an empty state.

## Delivery

MP4 1080p30, H.264 + AAC, `+faststart`, ~15–30 MB for 2–2.5 min. Name it plainly (`Проект_презентация.mp4`), attach it in chat, and state the real duration and admin/site share from the build log.
