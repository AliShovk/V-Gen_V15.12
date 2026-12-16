---
name: vgen-video
description: "Создавать вертикальные 2D-выпуски в локальном V-Gen_V15.12 (Pillow, Edge TTS, FFmpeg)."
version: 3.0.0
metadata:
  hermes:
    tags: [video, shorts, explainer, tts, animation]
    category: creative
---

# Локальный V-Gen: вертикальные 2D-выпуски

Начните с [AGENTS.md](../../AGENTS.md): там правила брифа, компактной истории
и проверки сходства. Для новой партии начните чистый сеанс. Не копируйте код
или сценарии готовых выпусков.

При первом запуске установите зависимости из `генератор/requirements.txt`.
Нужны `ffmpeg`, `ffprobe` и кириллические шрифты. По умолчанию голос —
Edge TTS `ru-RU-DmitryNeural`; `voice.proxy` задаётся только при необходимости.

1. Из `генератор/` запустите `python tools/episode.py new <slug>`.
2. Заполните `episodes/<slug>/plan.json` по свежему брифу и истории. Проверьте
   сходство до озвучки: `python tools/episode.py check <slug>`.
3. Напишите `lines.txt`, сцены Pillow в `ep_<slug>.py`, подстройте `audio.py`
   и `preview.json`. `flat2d.T` и `flat2d.SCENES` используют тайминги реплик.
4. Запустите `python tools/episode.py build <slug> --preview`, проверьте
   композицию и титры. Затем соберите без флага и проверьте
   `out/<slug>/out.mp4`. Сборка в этом репозитории не публикует ролик.

[README движка](../../генератор/README.md) описывает параметры и отладку.
