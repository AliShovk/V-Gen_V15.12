"""Product voice providers: process-isolated Piper, Azure REST or recordings."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path
from xml.sax.saxutils import escape

from .project import write
from .resources import MODEL_HASHES, piper


def azure(text, target, settings):
    key = os.environ.get("VGEN_AZURE_SPEECH_KEY")
    if not key:
        raise ValueError("Введите ключ ресурса Azure Speech")
    region, name, rate = (settings[k] for k in ("region", "name", "rate"))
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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def recording_files(folder, line_id):
    files = [p for suffix in ("wav", "mp3") if (p := folder / f"{line_id}.{suffix}").is_file()]
    if not files and len(line_id) == 7:
        files = [p for suffix in ("wav", "mp3") if (p := folder / f"{line_id[5:]}.{suffix}").is_file()]
    return files


def recording_hash(folder, line_id):
    sidecar = folder / f"{line_id}.sha256"
    return sidecar.read_text(encoding="ascii").strip() if sidecar.is_file() else ""


def recordings(folder, lines):
    result = []
    for i, line in enumerate(lines, 1):
        line_id = line["id"]
        files = recording_files(folder, line_id)
        if len(files) != 1:
            raise ValueError(f"Загрузите WAV или MP3 для реплики {i}")
        if recording_hash(folder, line_id) != text_hash(line["text"]):
            raise ValueError(f"Запись для реплики {i} устарела. Загрузите её заново")
        result.append(files[0])
    return result


def normalize(source, target):
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-protocol_whitelist", "file",
                        "-f", source.suffix[1:], "-i", str(source), "-t", "31", "-ac", "2",
                        "-ar", "44100", "-c:a", "pcm_s16le", str(target)],
                       capture_output=True, check=True, timeout=30)
        with wave.open(str(target), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
    except (OSError, subprocess.SubprocessError, wave.Error):
        raise ValueError("Не удалось прочитать аудио: требуется исправный WAV или MP3") from None
    if not 0.15 <= duration <= 30:
        raise ValueError("Запись одной реплики должна длиться от 0,15 до 30 секунд")
    return duration


def prepare(root, project_dir, run_dir, data):
    settings = data["voice"]
    provider = settings["provider"]
    lines = [row["text"] for row in data["lines"]]
    target = run_dir / "voice"
    signature = [lines, settings, 1]
    if provider == "recording":
        files = recordings(project_dir / "recordings", data["lines"])
        signature.append([hashlib.sha256(f.read_bytes()).hexdigest() for f in files])
    elif provider == "piper":
        binary, model = piper(root)
        binary_stat = Path(binary).stat()
        signature.extend((MODEL_HASHES, str(binary), binary_stat.st_size, binary_stat.st_mtime_ns))
    digest = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    try:
        items = json.loads((target / "lines.json").read_text(encoding="utf-8"))
        if ((target / "inputs.json").read_text(encoding="utf-8").strip() == digest
                and [item["text"] for item in items] == lines
                and all((run_dir / item["file"]).is_file() for item in items)):
            print(f"voice: reuse {len(items)} lines", flush=True)
            return
    except (OSError, ValueError, KeyError, TypeError):
        pass
    with tempfile.TemporaryDirectory(prefix="_voice_", dir=run_dir) as temp:
        stage = Path(temp) / "voice"
        stage.mkdir()
        meta = []
        for i, text in enumerate(lines):
            raw = Path(temp) / "raw.wav"
            if provider == "piper":
                phrase = Path(temp) / "phrase.txt"
                phrase.write_text(text + "\n", encoding="utf-8")
                try:
                    subprocess.run([binary, "-m", str(model), "-f", str(raw), "-i", str(phrase),
                                    "--length-scale", str(100 / (100 + settings["rate"]))],
                                   capture_output=True, check=True, timeout=45)
                except (OSError, subprocess.SubprocessError):
                    raise ValueError("Piper не смог озвучить реплику; проверьте установку") from None
            elif provider == "azure":
                azure(text, raw, settings)
            else:
                raw = files[i]
            name = f"line_{i:02d}.wav"
            dur = normalize(raw, stage / name)
            meta.append({"id": i, "text": text, "file": f"voice/{name}", "dur": round(dur, 3)})
            print(f"voice: {i + 1}/{len(lines)}", flush=True)
        if sum(item["dur"] for item in meta) > 120:
            raise ValueError("Суммарная длительность речи должна быть не больше 120 секунд")
        write(stage / "lines.json", meta)
        (stage / "inputs.json").write_text(digest, encoding="utf-8")
        if target.exists():
            shutil.rmtree(target)
        stage.replace(target)
