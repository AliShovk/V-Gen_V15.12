# Vgen episode JSON — full schema

External Vgen_041126/Skia only. For V-Gen_V15.12, follow [AGENTS.md](../../../AGENTS.md).

Every key below is read by `vgen/pipeline.py` or one of the stages. A missing key stops the run at the stage that needs it, so fill the whole shape up front.

```jsonc
{
  "slug": "tbm_city",                    // folder name under episodes/ and out/
  "title": "Как машина прокладывает тоннели",  // pipeline prints it; stages write it into headers
  "status": "draft",
  "today": "2026-11-05",
  "renderer": "tbm",                    // vgen/renderers/tbm.py
  "caption_style": "highlight",         // optional: dark night-vector captions with keywords
  "keywords": ["машина", "щит", "ротор", "домкраты"],  // painted lime in captions

  "sources": [                           // list of OBJECTS, not strings
    {"id": "s1", "org": "Herrenknecht AG", "title": "Shield technology",
     "url": "https://www.herrenknecht.com/en/products/", "note": "диаметры, ротор, обделка"}
  ],

  "facts": [                             // every number in the narration must be here
    {"id": "f1", "claim": "Щит оставляет тоннель диаметром около 6 метров",
     "value": "6", "source": "Herrenknecht, типовые диаметры 5,5–6,5 м"}
  ],

  "avoid": ["не называть точные диаметры без источника"],

  "engineering": {
    "principle": "Щит — подвижная стальная крепь: ротор режет, кожух держит, домкраты толкают от обделки.",
    "chain": ["ротор режет грунт", "конвейер выносит породу", "домкраты упираются в кольцо"],
    "details": ["ротор с дисковыми резцами", "кожух", "гидродомкраты", "обделка 6–8 блоков", "тампонаж"],
    "must_not_show": ["машину, толкающую себя от грунта"]
  },

  "script": {
    "hook": "машина размером с пятиэтажный дом",   // copied into the fact-check text
    "narration": "Полный текст диктора…",          // Edge TTS input; numbers checked here
    "lines": ["Под городом идёт машина…", "…"]    // plain strings for script.md
  },

  "timeline": {},                        // optional anchors for hand-built renderers

  "scenes": [
    {"id": "hook", "title": "город сверху не замечает", "anchor": "пятиэтажный",
     "camera": "wide", "objects": ["город", "тоннель", "щит"],
     "labels": ["18 м"], "note": "общий план"}
  ]
}
```

## Field → failure map

| Missing / wrong | Error |
|---|---|
| `title` | `KeyError: 'title'` at stage 1 |
| `sources` as strings | `TypeError: string indices must be integers` in `write_sources` |
| `sources` absent | `KeyError: 'sources'` |
| `engineering` absent | `KeyError: 'engineering'` |
| `engineering.details` absent | `KeyError: 'details'` |
| `scenes[].objects` absent | `KeyError: 'objects'` in `storyboard.build` |
| `script.narration` numbers not in `facts` | gate exits 1, `factcheck.json` lists `unsupported` |
| hand-built renderer uses `project["timeline"]` | `KeyError: 'timeline'` — use `project.get("timeline") or {}` |

## Renderer contract

```python
def render(name, t, ctx):   # name = scene id, t = seconds, ctx = dict
    ...
    return img.convert("RGB")
```

`ctx`: `scene_t` (seconds into the scene), `scene_dur`, `total`, `caption_text`, `caption_hl` (tuple of words to highlight). If the renderer draws `caption_style: highlight` captions itself, it can reuse `vgen.renderers.skyscraper.caption(d, text, hl, y)` and `progress(d, t, total)`.

## Useful facts on this pipeline

- Voice cache: `out/<slug>/voice.mp3` + `marks.json`; deleting them is the only way to force new TTS.
- 45 s episode ≈ 1370 PNG frames; `assets/frames/` is wiped at the start of each render.
- Encode chain: silent mp4 → sfx mix → 1080x1920 lanczos upscale, `-crf 19`, AAC 160k.
- `factcheck.json` fields: `checked_numbers`, `known_numbers`, `unsupported`, `passed`.
