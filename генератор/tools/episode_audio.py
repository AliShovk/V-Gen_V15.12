"""Keep short narration tight and check the voice against the final episode mix."""
import math
import wave

import numpy as np

SR = 44100


def pcm(path):
    with wave.open(str(path), "rb") as audio:
        if audio.getframerate() != SR or audio.getsampwidth() != 2 or audio.getnchannels() not in (1, 2):
            raise ValueError("Ожидается PCM WAV 16 бит, 44100 Гц, моно или стерео")
        return np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2").reshape(-1, audio.getnchannels())


def trim_edges(path, *, leading, trailing):
    samples = pcm(path)
    block = SR // 100
    padded = np.pad(samples.astype(np.float32), ((0, -len(samples) % block), (0, 0)))
    rms = np.sqrt(np.mean(padded.reshape(-1, block, samples.shape[1]) ** 2, axis=(1, 2)))
    active = np.flatnonzero(rms >= 32768 * 10 ** (-48 / 20))
    if not active.size:
        return None
    first = max(0, (int(active[0]) - 3) * block) if leading else 0
    last = min(len(samples), (int(active[-1]) + 4) * block) if trailing else len(samples)
    if first == 0 and last == len(samples):
        return None
    with wave.open(str(path), "wb") as audio:
        audio.setparams((samples.shape[1], 2, SR, 0, "NONE", "not compressed"))
        audio.writeframes(samples[first:last].tobytes())
    return round((last - first) / SR, 3)


def voice_margin(source, mixed):
    count = min(len(source), len(mixed))
    if not count:
        return -math.inf
    src = source[:count:4].astype(np.float64)
    dst = mixed[:count:4].astype(np.float64)
    if src.shape[1] != dst.shape[1]:
        if dst.shape[1] == 1:
            src = src.mean(axis=1, keepdims=True)
        else:
            src = np.broadcast_to(src, dst.shape)
    energy = np.sum(src ** 2, axis=0)
    gain = np.maximum(0, np.sum(src * dst, axis=0) / np.maximum(energy, 1))
    voice = src * gain
    return 10 * math.log10(max(1, np.sum(voice ** 2)) / max(1, np.sum((dst - voice) ** 2)))


def review_mix(directory, cfg, lines):
    timeline = cfg["timeline"]
    t = float(timeline.get("start", 0.35))
    mix = pcm(directory / cfg["paths"]["audio"])
    for i, line in enumerate(lines, 1):
        source = pcm(directory / line["file"])
        start = round(t * SR)
        margin = voice_margin(source, mix[start:start + len(source)])
        if margin < 12:
            print(f"audio: реплика {i}, оценка запаса над фоном {margin:.1f} дБ (<12 дБ); "
                  "проверьте речь на слух, при необходимости приглушите музыку/SFX", flush=True)
        t += line["dur"] + float(timeline["gap"])
