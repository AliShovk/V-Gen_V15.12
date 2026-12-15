# gen.py — генератор вертикальных Shorts (1080×1920)

Готовый скрипт, деплоится на VPS2 в `/root/video/gen.py`. Используется скиллом `shorts-video-pipeline`.

## Вход
- Список слайдов `SLIDES` в коде: `{kind: title|err|fix|cta, kicker?, num?, head, sub?, foot?, voice}`. `voice` — это **что произносится**, не подпись на слайде.
- CLI: `python3 /root/video/gen.py /root/video/out.mp4`

## Зависимости (на сервере уже стоят)
- `python3-pil` (Pillow)
- `edge-tts` (pip, root)
- `ffmpeg 4.4.2` + `ffprobe`
- Шрифт с кириллицей: `/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf` (там же `-Regular`)

## Что делает (порядок)
1. **Синтез голоса**: `edge_tts.Communicate(text, voice, rate="+10%")` → mp3 на каждый слайд. С ретраем 6 раз с бэкоффом 1.5–9 с, после 4-й попытки переключает голос `DmitryNeural` ↔ `SvetlanaNeural`. Проверка по размеру файла >2 кб, иначе retry. Голос по умолчанию `ru-RU-DmitryNeural`.
2. **Длительность**: `ffprobe -v error -show_entries format=duration`, + `apad=pad_dur=0.45` в ffmpeg для паузы после речи.
3. **Слайды (PIL)**: каждый слайд рисуется в PNG 1080×1920. Текст прогоняется через `wrap()` (перенос строк по ширине кадра), иначе строка обрезается правым краем. Крупные декоративные цифры идут в правый верхний угол (`anchor="ra"`), чтобы не наезжать на заголовок. Безопасные зоны: ≥110 сверху, ≤H-140 снизу (UI Shorts).
4. **Сегменты**: `ffmpeg -loop 1 -i png -i mp3 -af apad=pad_dur=0.45 -c:v libx264 -tune stillimage -crf 21 -pix_fmt yuv420p -r 30 -c:a aac -b:a 160k -ar 44100 -ac 2 -t <dur>` на каждый слайд.
5. **Склейка**: `ffmpeg -f concat -safe 0 -i list.txt -c copy -movflags +faststart` — без перекодирования.
6. **Контроль**: после сборки выводится `ГОТОВО: <путь> <длительность>c` и `ls -la`.

## Готовые промпты для копипаста
```bash
# залить свежий gen.py на сервер и собрать ролик:
scp -i ~/.ssh/id_ed25519 gen.py root@201.51.28.250:/root/video/gen.py
ssh root@201.51.28.250 "cd /root/video && python3 gen.py /root/video/<name>.mp4"

# выдернуть кадры для проверки вёрстки:
ssh root@201.51.28.250 "cd /root/video && ffmpeg -y -loglevel error -ss 3 -i <name>.mp4 -frames:v 1 /tmp/frame.png"
# скачать кадр через SFTP-клиент (встроен в klfwork/klf.py) и прогнать через vision_analyze

# скачать готовый mp4 на Windows-ПК:
# klf.put('/root/video/<name>.mp4', 'C:/Users/<user>/Videos/<name>.mp4')
```

## Где менять
- Темп речи: параметр `rate="+10%"` в `voice()` — `+5%` медленнее, `+20%` быстрее, для русского свыше `+25%` артикуляция разваливается.
- Голоса: глобальная `VOICE` вверху файла, минуя `.env` (используется дефолтное имя `ru-RU-DmitryNeural`).
- Вёрстка: `tiles()`, `wrap()`, функция `render()`.
- Цвета и шрифты: константы `BG/PANEL/ACCENT/TEXT/MUTED/RED` и пути `FONT_B/FONT_R`.

## Что часто ломается и что делать
- **`NoAudioReceived`** у edge-tts — это нормальный транзиентный сбой, не ошибка сети. Не лезь в прокси, не меняй голос руками, увеличь retry (есть в `voice()`).
- **Текст обрезается справа** — забыл прогнать строку через `wrap()`. Не подгоняй кегль вручную, оберни.
- **Большая цифра наезжает на заголовок** — рисовать её `anchor="ra"` в правом верхнем углу, не в левом.
- **Чёрные полосы при вертикали в Reels/TikTok** — забыл `-pix_fmt yuv420p` или `-vf scale=W:H`. Без этого iOS кладёт кадр в чёрную рамку.
- **Картинка есть, а звука нет** — TTS отдал пустой файл, проверка по `os.path.getsize(path) > 2000` сработала и retry не помог. Запусти `voice()` отдельно с тем же текстом в интерактивной сессии, посмотри реальный ответ `edge-tts` — если всё ещё пустой, проверить дату в системе (edge-tts иногда капризничает при старом времени).
