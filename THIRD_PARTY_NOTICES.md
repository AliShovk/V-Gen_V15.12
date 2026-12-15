# Сторонние компоненты V-Gen 0.1.0

Лицензия V-Gen приведена в `генератор/LICENSE` (MIT). Это уведомление
не предоставляет дополнительных прав на сторонний сервис или голос.

| Компонент | Версия и лицензия |
| --- | --- |
| Python | CPython 3.12 в Windows-сборке, [PSF License](https://docs.python.org/3.12/license.html) |
| Pillow | 12.3.0, MIT-CMU, [лицензия](https://github.com/python-pillow/Pillow/blob/12.3.0/LICENSE) |
| NumPy | 2.2.6, BSD-3-Clause и уведомления об компонентах в [LICENSE.txt](https://github.com/numpy/numpy/blob/v2.2.6/LICENSE.txt) |
| SciPy | 1.15.3, BSD-3-Clause, [лицензия и сторонние уведомления](https://github.com/scipy/scipy/blob/v1.15.3/LICENSE.txt) |
| PyInstaller | 6.19.0, GPL-2.0-or-later с [исключением для распространяемых сборок](https://pyinstaller.org/en/stable/license.html) |
| Noto Sans | исходники/шрифты из ревизии `ffebf8c1ee449e544955a7e813c54f9b73848eac`, SIL OFL 1.1, полный текст рядом со шрифтами |
| FFmpeg и FFprobe | Отдельные процессы Gyan 8.0.1 Essentials, с libx264; GPL-сборка. [Архив](https://github.com/GyanD/codexffmpeg/releases/tag/8.0.1), [ревизия исходников сборки](https://github.com/FFmpeg/FFmpeg/commit/894da5ca7d), текст лицензии рядом с бинарниками. [Правила FFmpeg](https://ffmpeg.org/legal.html). |
| Piper | Отдельный процесс, [piper-tts 1.9.1](https://pypi.org/project/piper-tts/1.9.1/), GPL-3.0-or-later; исходники [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl). Точка входа компаньона — `упаковка/piper_app.py`. ONNX Runtime 1.23.2 — [MIT и уведомления зависимостей](https://github.com/microsoft/onnxruntime/tree/v1.23.2). |
| Модель Piper | `ru_RU-dmitri-medium`, только ревизия [58a8b9408e89ae616f72cdef2df05ebce43aa58d](https://huggingface.co/rhasspy/piper-voices/tree/58a8b9408e89ae616f72cdef2df05ebce43aa58d/ru/ru_RU/dmitri/medium), контрольные суммы в `product/resources.py`. По [данным Piper](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md), русский набор — CC0; базовая модель `en_US-hifi_tts_92-medium` обучена на записях читателя 92 (Cori Samuel) из [Hi-Fi Multi-Speaker English TTS Dataset](https://www.openslr.org/109/) (Bakhturina, Lavrukhin, Ginsburg, Zhang; [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Обе лицензии допускают коммерческое использование, для базового датасета необходимо указание авторства. Не подменяйте версию более старыми весами и не смешивайте лицензию датасета с лицензией движка или гарантией прав на модель. |
| Azure Speech | Внешний сервис только по отдельному выбору пользователя, его ключу и [условиям Microsoft Azure](https://www.microsoft.com/licensing/terms/productoffering/MicrosoftAzure/all). Azure SDK, Edge TTS и голоса Microsoft не входят в пакет. |

Windows-артефакт CI предназначен для проверки. Перед публичной или платной
раздачей владелец релиза проверяет право на распространение точных весов,
сохраняет полный комплект сторонних лицензий, предоставляет соответствующие
исходники и материалы сборки GPL-компонентов и проверяет условия H.264/AAC
для выбранных рынков. MIT-лицензия существующего движка не изменена.
