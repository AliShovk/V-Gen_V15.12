# Vgen: схема эпизода и стадии

Эта справка только для внешнего Vgen_041126/Skia. Локальный V-Gen_V15.12
запускается по [AGENTS.md](../../../AGENTS.md).

```bash
python -m vgen.pipeline episodes/<slug>/project.json --out out
python -m vgen.pipeline episodes/<slug>/project.json --factcheck-only
```

8 стадий: research → engineering → script → fact-check (гейт) → voice → storyboard →
animation → сборка. Гейт останавливает пайплайн (exit 1), если в озвучке есть
число, которого нет в `facts`.

## `project.json`

| Поле | Форма |
|---|---|
| `slug`, `title`, `status`, `today` | строки |
| `renderer` | модуль в `vgen/renderers/` (`lock`, `crane`, `skyscraper`, `tbm`, `ev`) |
| `caption_style` | `"highlight"` — субтитры с подсветкой |
| `keywords` | список основ для подсветки |
| `sources` | **список словарей** `{id, org, title, url, note}` |
| `facts` | `{id, claim, value, source}`; `value` — то, что реально звучит |
| `avoid` | запреты для research.md |
| `engineering` | `{principle, chain[], details[], must_not_show[]}` |
| `script` | `{hook, narration, lines[]}`; `lines` — **строки** |
| `timeline` | словарь якорей или `{}` |
| `scenes` | `{id, title, anchor, objects[], note, camera}` |

Падения, которые это лечит: `KeyError: 'title'`, `'sources'` (строки вместо
словарей), `'engineering'`, `'details'`, `'objects'`, `'timeline'`.

## Числительные

`vgen/stages.py::numbers_in` — парсер русских числительных.

- Границы слова **с обеих сторон**: `\b{phrase}\b`. Иначе «**сто**ял» требует
  факт про 100.
- Разбивать текст токенами `[А-Яа-яЁё]+|[^А-Яа-яЁё]+`; на небуквенном токене с
  дефисом/запятой сбрасывать накопленное. «шести-восьми» → 6 и 8 (не 14),
  «десять-двадцать» → 10 и 20 (не 30).
- Падежные формы в словарях: `сорока`, `пятнадцати`, `восьмидесяти`, `ста`,
  `двухсот`, `шестисот`, `полтора` (1.5). Без них число не находится и гейт
  молча пропускает его.
- `norm_num` приводит `1,5` → `1.5`; форматтер чисел должен отдавать точку, иначе
  факт `1,5` не совпадёт с текстом.
- Проверять оба пути: цифры («130») и слова («сто тридцать») дают одно число.

## Субтитры

`caption_style: "highlight"` → `vgen/animation.py` режет нарезку по 4 слова,
ключи из `keywords` обводятся.

- Резать по `.,!?`, но **не по `—`**: иначе висит «За ротором —».
- В `keywords` класть основы («тает», «сорока»), поиск идёт подстрокой.

## Масштаб SS

Сцена рисуется в 1x-координатах, PIL умножает на `SS`: `X(v)`, `XY(x,y)`, `P(...)`.
Забытый `X()` у `y` ставит плашку в середину кадра (1080 из 2560) вместо низа.

## Рендереры

`vgen/animation.py` — диспетчер: `renderer` → `vgen/renderers/<name>.py`, обязателен
`render(name, t, ctx)`; в `ctx` — `scene_t`, `scene_dur`, `total`, `caption_text`,
`caption_hl`.

- Не оставлять в `animation.build` якоря одного эпизода — `anchors =
  project.get("timeline") or {}`.
- `word_time(marks, "", default)` должен возвращать `default`: пустая строка
  входит в любое слово.
- SFX: есть `timeline` — тайминги шлюза, нет — 4 общих акцента от `total`.

## Скорость и приёмка

- 1300–1900 кадров при SS=2 — 7–12 минут; только `background=true` +
  `notify_on_complete=true`. Foreground-таймаут убивает рендер и обнуляет лог.
- `ffmpeg -hide_banner -i final.mp4` → Duration / Stream (1080×1920, 30 fps, aac).
- 5–6 кадров через `-ss` и vision. Смотреть полный кадр: на миниатюре 300 px
  «чёрное пятно» и корректная машина неразличимы, а неудачный `crop` «доказывает»
  ошибку, которой нет.
