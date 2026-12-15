"""Azure Speech and WAV/MP3 normalization for the local renderer."""
import os
import re
import subprocess
import urllib.error
import urllib.request
import wave
from xml.sax.saxutils import escape


def speech_rate(value):
    if not isinstance(value, str) or not re.fullmatch(r"[+-]?[0-9]{1,2}%", value):
        raise ValueError("Темп задаётся в процентах, например +10%")
    rate = int(value[:-1])
    if not -30 <= rate <= 40:
        raise ValueError("Темп: от −30 до +40 процентов")
    return rate


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def azure(text, target, settings):
    region, name, rate = (settings[k] for k in ("region", "name", "rate"))
    if not isinstance(region, str) or not re.fullmatch(r"[a-z][a-z0-9]{1,29}", region):
        raise ValueError("Azure: укажите регион через --azure-region, например westeurope")
    if not isinstance(name, str) or not re.fullmatch(r"ru-RU-[A-Za-z]+Neural", name):
        raise ValueError("Azure: неверное имя русской нейроголосовой модели")
    key = os.environ.get("VGEN_AZURE_SPEECH_KEY")
    if not key:
        raise ValueError("Azure: задайте переменную окружения VGEN_AZURE_SPEECH_KEY")
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="ru-RU">'
            f'<voice name="{name}"><prosody rate="{rate:+d}%">{escape(text)}</prosody></voice></speak>')
    request = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                                     data=ssml.encode("utf-8"), headers={
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
    })
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=25) as response:
            raw = response.read(5_000_001)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Azure Speech: HTTP {exc.code}; проверьте ключ, регион и доступ к сервису") from None
    except (urllib.error.URLError, TimeoutError):
        raise ValueError("Azure Speech недоступен по сети") from None
    if len(raw) > 5_000_000:
        raise ValueError("Azure вернул слишком длинную запись")
    target.write_bytes(raw)


def normalize(source, target):
    fmt = source.suffix.lower().lstrip(".")
    if fmt not in ("mp3", "wav"):
        raise ValueError(f"{source.name}: требуется WAV или MP3")
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-protocol_whitelist", "file",
                        "-f", fmt, "-i", str(source), "-ac", "2", "-ar", "44100",
                        "-c:a", "pcm_s16le", str(target)],
                       capture_output=True, check=True, timeout=30)
        with wave.open(str(target), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
    except (OSError, subprocess.SubprocessError, wave.Error, EOFError):
        raise ValueError(f"{source.name}: не удалось прочитать WAV или MP3") from None
    if duration <= 0:
        raise ValueError(f"{source.name}: пустая аудиодорожка")
    return duration
