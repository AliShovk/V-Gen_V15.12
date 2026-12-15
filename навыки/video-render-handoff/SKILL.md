---
name: video-render-handoff
description: Use when a rendered video must be verified or shown.
---

# Verifying a rendered video and handing it to the user

Applies to any pipeline that produced a file (MoneyPrinterTurbo, a hand-rolled ffmpeg build, a hosted video API): the last mile before you say "готово" and before you open it for the user.

## Gate before claiming done

1. **Audio exists.** `ffmpeg -hide_banner -i out.mp4` must show a `Video:` and an `Audio:` stream. `grep -c "Audio:"` = 0 means silent output.
2. **No dead frames.** Sample every 2–3 s with `-ss N -frames:v 1` into PNGs and read `PIL.ImageStat.Stat(im.convert("L")).mean`. A run of ~0 is black padding / an over-long transition, not a real cut.
3. **Look at it.** Stack the samples into one sheet (`hstack`) and read it with `vision_analyze`: frame 1 must carry the hook, the crop must not cut the subject, subtitles must survive the busiest background.
4. **Audio end to end.** `ffmpeg -ss S -t 20 -i out.mp4 -af volumedetect -f null -` at the start of each block should report comparable `mean_volume`; one block far quieter means that segment lost its narration.
5. **Probe the file you actually hand over**, not the temp/`.final-*` you assume was renamed.

Cheap still-frame probes miss loud failures: a silent video passes every visual check, and a picture-perfect one can be 6 s of black in the middle.

## The silent-file trap

Video-only intermediates are the usual cause. Subtitle burn over a video-only file with `-vf subtitles=...` and no audio mapping produces a file that plays silently and looks finished. When the source was video-only, mix the narration explicitly:

```bash
ffmpeg -i video_only.mp4 -i narration.mp3 \
  -filter_complex "[0:v]subtitles=sub.srt:force_style='FontName=Microsoft YaHei Bold,FontSize=20,Outline=3.0,Alignment=2,MarginV=120'[v]" \
  -map "[v]" -map 1:a -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest out.mp4
```

MPT's `combined-1.mp4` is exactly such an input: video only, narration is added at the final step.

## Showing the result (Windows desktop)

- Open with PowerShell, not a backgrounded bash job:
  `Start-Process -FilePath 'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe' -ArgumentList '"<abs path>"'`
  then confirm `Get-Process vlc | Select-Object MainWindowTitle` — the title names the file being played. Accept `.mp4` in VLC by path; the default `.mp4` handler here is a Store app that can open behind the browser and look like nothing happened.
- Launching VLC with `--no-one-instance` or with several file arguments does not give sequential playback: the instance exits and only the first item ever appears "opened". Do not debug the playlist.

## Playing several clips in order

Build one reel and hand over a single file:

```bash
ffmpeg -i a.mp4 -i b.mp4 -i c.mp4 -i d.mp4 -filter_complex \
 "[0:v]scale=1080:1920,setsar=1,fps=30[v0];[1:v]scale=1080:1920,setsar=1,fps=30[v1];[2:v]scale=1080:1920,setsar=1,fps=30[v2];[3:v]scale=1080:1920,setsar=1,fps=30[v3];[v0][0:a][v1][1:a][v2][2:a][v3][3:a]concat=n=4:v=1:a=1[v][a]" \
 -map "[v]" -map "[a]" -c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart reel.mp4
```

- `Stream specifier ':a' in filtergraph description ... matches no streams` does not mean the concat is wrong — it names the input that has no audio track. Fix that clip first, then re-run.
- Verify the reel by duration (sum of the parts ± 1 s) and by `volumedetect` near the start of every segment.

## Report

Give the file plus the fact that was verified (duration, resolution, audio present, frames checked). Name what is still imperfect — soft upscaled stills, stock footage standing in for real footage, a voice that had to be swapped — instead of presenting the render as flawless. This user asks to open the result immediately after delivery, so keep the summary short and let the file speak.
