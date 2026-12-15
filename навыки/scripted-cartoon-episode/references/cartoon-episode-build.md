# Рецепты сборки мультэпизода

Код-нарезка под `scripted-cartoon-episode`: голоса, шумы, сведение, сцены, титры, проверка.
Всё проверено на ролике 624×848 / 30 fps / 40 с.

## 1. Голоса без edge-tts (Windows, блок по региону)

Google Translate TTS отдаёт mp3 24 кГц моно, ~200 символов на запрос — для реплик хватает.

```python
PROXY = os.environ.get('SPICH_PROXY', 'http://127.0.0.1:10809')
q = urllib.parse.quote(text)
url = f'https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=ru&q={q}'
opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({'http': PROXY, 'https': PROXY}))
opener.addheaders = [('User-Agent', 'Mozilla/5.0'), ('Referer', 'https://translate.google.com/')]
data = opener.open(url, timeout=30).read()
if len(data) < 1500:
    raise SystemExit('пустой ответ TTS')          # иначе получишь 0-байтовый mp3
```

Характер голоса — не другим голосом, а ffmpeg-фильтрами (тон + компенсация темпа):

```
asetrate=24000*PITCH,aresample=44100,atempo=TEMPO*(1/PITCH),apad=pad_dur=0.15
```

Проверенная таблица: рассказчик/герой `(1.0, 1.07)` (чуть быстрее), злодей `(0.84, 1.0)` (ниже и
медленнее), писклявый робот `(1.28, 1.12)`. `lines.json` собирается сразу с `dur` из `ffprobe`.

## 2. Шумы синтезом (NumPy → wav, 44100 моно)

```python
def env(n, attack=0.01, decay=1.0, power=2.0):
    t = np.linspace(0, 1, n)
    return np.clip(t/attack, 0, 1) * np.exp(-power*t/decay)

def lowpass(x, k=0.02):                 # однополюсный ФНЧ: шум → шуршание
    y = np.zeros_like(x); acc = 0.0
    for i in range(len(x)):
        acc += k*(x[i]-acc); y[i] = acc
    return y
```

Рабочие рецепты: **скрип** — `lowpass(noise, .06) * (0.5+0.5*sin(2π(6+9t)t))` + синус 520→1220 Гц;
**хлопок** — синус 90→50 Гц с `exp(-9t)` + шум с `exp(-30t)`; **скольжение** — разность двух ФНЧ
(полосовой) с восходящей модуляцией, 1 с; **плюх** — шум `exp(-7t)` + 3–4 синуса-пузыря с `exp(-11t)`;
**гул робота** — 130 + 196 Гц с тремоло 18 Гц. Сохранять через `wave`, `int16`, клип `[-1,1]`.

## 3. Сведение: adelay + amix

```
-i line_00.wav ... -i sfx_creak.wav ...
-filter_complex "
 [0:a]aresample=44100,volume=1.0,adelay=900|900[v0];
 [5:a]aresample=44100,volume=0.55,adelay=2800|2800[s0];
 [v0][s0]...amix=inputs=N:normalize=0:dropout_transition=0,
 volume=1.3,alimiter=limit=0.95,apad,atrim=0:40[out]"
-map "[out]" -ar 44100 -ac 1 out.wav
```

`normalize=0` обязателен: иначе amix делит громкость на число входов и речь утонет в шумах.
Проверка — RMS по секундам:

```python
for i in range(int(n/sr)):
    r = float(np.sqrt((x[i*sr:(i+1)*sr]**2).mean()))
    print(f'{i}-{i+1}с {r:.3f} ' + '#'*int(r*180))
```

## 4. Сцена: диспетчер и помощники

```python
def ease(t): return (t*t*(3-2*t)) if 0 <= t <= 1 else float(t > 1)
def seg(t, t0, t1): return ease((t-t0)/(t1-t0))

if   t < 5:  frame = scene_a(t, sp, rng)
elif t < 12: frame = scene_b(t-5, sp, rng)
...
frame = captions(frame, t, lines)     # lines из audio/lines.json
frame.convert('RGB').save(f'{out}/f_{i:04d}.png')
```

Тряска без чёрных краёв:

```python
def shake(frame, amp, seed):
    rng = random.Random(seed)
    dx, dy = rng.uniform(-amp, amp), rng.uniform(-amp, amp)
    big = frame.resize((int(W*1.06), int(H*1.06)), Image.BILINEAR)
    x = int((big.width-W)/2 + dx); y = int((big.height-H)/2 + dy)
    return big.crop((x, y, x+W, y+H))
```

## 5. Герой в кадре

```python
def put(frame, cx, feet_y, height, phase, swing=13, rock=2.4, lean=0, greens=0, rng=None):
    lay = layer(phase, swing, rock, lean)              # body + 2 ноги на базовом холсте
    s = height / BASE_H
    lay = lay.resize((int(lay.width*s), int(lay.height*s)), Image.LANCZOS)
    if greens: lay = add_greens(lay, greens, rng)      # листья поверх, seeded rng
    frame.alpha_composite(lay, (int(cx - lay.width/2), int(feet_y - lay.height)))
```

Посадка: `feet_y` = линия пола; проверить числом (`max(y alpha>128)` + смещение) == линия, утопить 3–4 px.

## 6. Титры (кириллица)

`C:/Windows/Fonts/arialbd.ttf`, перенос по словам через `draw.textlength(probe, font=f)`, плашка
`rounded_rectangle` в зоне `0.845H`, строки по центру, `lh = size*1.28`. Обновлять текст из `lines.json`
с окном `start … start+dur+0.5`.

## 7. Проверка

- `ffprobe -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,nb_frames`
- кадр из готового mp4: `ffmpeg -ss 19 -i out.mp4 -frames:v 1 frame.png`
- vision: `.resize((312, 424))` → jpg q≈85; большие листы уходят в таймаут
- контактный лист 4×2 (280×380 тайлов) — для клиента; GIF `fps=10, scale=280`
