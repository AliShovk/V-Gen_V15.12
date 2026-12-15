---
name: video-deliverable-qa
description: Use when delivering a rendered video to the user.
---

# Video deliverables: verify, then put it on screen

Applies to anything that ends in a `.mp4` — MoneyPrinterTurbo, whiteboard-animator, chalkboard, hand-coded ffmpeg/PIL pipelines. The render "succeeding" is not the deliverable; a verified, opened file is.

## Order of operations

1. **Read the file's real properties before showing it.**
   ```bash
   ffmpeg -hide_banner -i out.mp4 2>&1 | grep -E "Duration|Stream #"
   ```
   Check duration matches the narration, resolution/aspect matches the target (1080x1920 for shorts), and **an audio stream exists**.
2. **Probe content, not just metadata.** Pull 5–7 frames across the timeline, tile them into one strip, and read that strip with vision:
   ```bash
   for t in 1 6 11 16 21; do ffmpeg -y -v error -ss $t -i out.mp4 -frames:v 1 -vf scale=300:-1 f_$t.png; done
   ffmpeg -y -v error -i f_1.png -i f_6.png -i f_11.png -filter_complex hstack=inputs=3 sheet.jpg
   ```
   This catches the failures metadata never shows: black stretches, missing subject, clipped character, empty first second, unreadable captions.
3. **Scan for black frames numerically** when transitions or fades are involved: extract frames per second and print `ImageStat.Stat(img.convert('L')).mean`; a 0 at any timestamp is a hole in the video.
4. **Fix before delivering.** Re-mux, re-burn, or re-render — never send a file you know is broken and describe the defect instead. If the defect is cosmetic and time-bound, say it plainly in the reply rather than silently shipping it.
5. **Open it for the user unprompted.** The user watches every result immediately and asks "открой видео" / "запусти" otherwise.

## Showing it

```powershell
Start-Process -FilePath 'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe' `
  -ArgumentList '"C:\abs\path\out.mp4"' -PassThru
```

Then confirm the window exists (`Get-Process vlc`), and say what is playing.

- **Launching VLC from a bash background job, or with `--no-one-instance`, exits immediately** — the process is gone by the time you check and nothing appears on screen. Use PowerShell `Start-Process`.
- **Never build a playlist for "show me all of them"**: VLC's queue/`--playlist-enqueue` plays the first item only and the user reports "opens only one video". Concatenate into one reel and open that single file:
  ```bash
  ffmpeg -i a.mp4 -i b.mp4 -filter_complex \
    "[0:v]scale=1080:1920,setsar=1,fps=30[v0];[1:v]scale=1080:1920,setsar=1,fps=30[v1];[v0][0:a][v1][1:a]concat=n=2:v=1:a=1[v][a]" \
    -map "[v]" -map "[a]" -c:v libx264 -crf 21 -c:a aac -movflags +faststart reel.mp4
  ```
  All inputs must actually carry audio before this works (see below).

## Silent-audio trap (costliest failure of this class)

Pipeline intermediates are often **video-only**. MoneyPrinterTurbo's `combined-1.mp4`, for example, has no audio track — narration lives in a separate `audio.mp3` and only the final pass mixes it in. Burning subtitles onto such an intermediate with a bare `-vf subtitles=...` yields a perfectly encoded, completely silent video.

- Always pass the narration explicitly and verify: `-i intermediate.mp4 -i narration.mp3 -filter_complex "[0:v]subtitles=...:force_style='...'[v]" -map "[v]" -map 1:a -c:a aac -shortest out.mp4`.
- After any re-encode, re-check the stream list. Loudness sanity check: `ffmpeg -ss N -t 20 -i out.mp4 -af volumedetect -f null -` → `mean_volume` should sit near −20 dB, not silence.

## Caption legibility

- Judge captions on a **full-resolution crop**, not on a 300 px thumbnail: at thumbnail scale a correct word reads as a typo (and vice versa) and you will chase a bug that is only downscaling.
- Bright or busy backgrounds need a thicker outline, not a bigger font; the engine's own burn (moviepy/chalk) usually beats a hand-rolled libass `force_style`, so treat manual burns as rescue, not upgrade.
- Keep captions clear of the bottom ~15% in 9:16 — that band belongs to the platform UI.

## Motion gate — «не зацикливаться на одной картинке»

Пользователь требует, чтобы кадр всё время объяснял движением; статичная сцена =
брак, даже если картинка красивая. Проверяй это числом, а не на глаз.

```bash
python tools/motion_qa.py out/<ep>/final.mp4 out/<ep>/storyboard.json
```

Метрика: средняя разница соседних кадров (fps=3, grayscale, width=180) по каждой
сцене из `storyboard.json` + доля «живых» кадров.

- Порог: **score ≥ 1.2 и живых кадров ≥ 60 %**; сцены короче 2,5 с не оцениваются.
- Калибровка: референсный ролик пользователя даёт ≈ 3.0, статичная сцена 0.2–0.4,
  сцена со сменой планов и движущимися объектами 1.5–2.6.
- Быстрее всего поднимают score: смена плана внутри сцены каждые ~3 с, объект,
  едущий целиком (прокрутка текстуры, поток иконок), плавающий блик. Дрейф камеры
  сам по себе порог не пробивает.
- Метрика ловит статику, но не осмысленность: смысл движения проверяй по кадрам.

## Пост-обработка: одним проходом ffmpeg, проверять на range

Bloom/грейд/хроматику/виньетку/зерно делай одной цепочкой в ffmpeg, а не в PIL
(numpy-вариант стоит ~3 с/кадр против 0.17 с/кадр).

- `split=N` — только столько веток, сколько реально используется: лишний
  неподключённый выход валит ffmpeg.
- Аудио из единственного входа — `-map 0:a`, не `1:a`.
- **JPEG-последовательность кадров = full range**: без
  `scale=...:in_range=full:out_range=tv,format=yuv420p` и `-color_range tv` на
  выходе получаешь `yuvj420p(pc)` и «мыльные» цвета в плеерах. Проверяй
  `ffmpeg -i out.mp4 | grep Stream` — пиксельный формат должен быть `yuv420p(tv)`.
- Bloom по всему кадру засвечивает текст: субтитры рисовать после пост-прохода или
  держать opacity screen-слоя ≤ 0.30.

## Reporting

One short message: absolute path, duration/resolution, what it shows, what is honestly weak in it. Attach with `MEDIA:<absolute path>` so it renders in the chat, and only then offer the next step.
