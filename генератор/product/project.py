"""Validate a project as data before saving or rendering it."""
import json
import math
import re
from pathlib import Path

TEMPLATES = {
    "character": {"present": "Рассказ", "action": "Действие"},
    "comparison": {"bars": "Столбцы", "cards": "Карточки"},
}
MUSIC = {"none": "без музыки", "soft": "мягкие аккорды", "pulse": "ритмичный фон"}


def user_folder():
    import os
    import sys

    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "V-Gen"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "vgen"


def text(value, limit, name, optional=False):
    if not isinstance(value, str) or len(value.strip()) > limit or any(ord(c) < 32 for c in value):
        raise ValueError(f"{name}: требуется текст до {limit} знаков без переносов")
    if not optional and not value.strip():
        raise ValueError(f"{name}: заполните поле")
    return value.strip()


def choice(value, choices, name):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"{name}: неизвестный вариант")
    return value


def fields(value, allowed, name):
    if not isinstance(value, dict) or value.keys() - allowed:
        raise ValueError(f"{name}: неверные поля")
    return value


def slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", value) or len(value) > 48:
        raise ValueError("ID проекта: до 48 знаков (a–z, 0–9, _)")
    if value in {"con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(1, 10))}:
        raise ValueError("Этот ID зарезервирован Windows")
    return value


def validate(raw):
    fields(raw, {"version", "title", "template", "lines", "voice", "music"}, "Проект")
    if type(raw.get("version", 1)) is not int or raw.get("version", 1) != 1:
        raise ValueError("Неподдерживаемая версия проекта")
    title = text(raw.get("title"), 48, "Название")
    template = choice(raw.get("template"), TEMPLATES, "Шаблон")
    music = choice(raw.get("music", "none"), MUSIC, "Музыка")
    voice = fields(raw.get("voice", {}), {"provider", "rate", "region", "name"}, "Озвучка")
    provider = choice(voice.get("provider", "piper"), {"piper", "azure", "recording"}, "Озвучка")
    rate = voice.get("rate", 0)
    if type(rate) is not int or not -30 <= rate <= 40:
        raise ValueError("Темп: целое число от −30 до +40")
    voice_settings = {"provider": provider}
    if provider != "recording":
        voice_settings["rate"] = rate
    if provider == "azure":
        region = voice.get("region", "")
        name = voice.get("name", "ru-RU-DmitryNeural")
        if not isinstance(region, str) or not re.fullmatch(r"[a-z][a-z0-9]{1,29}", region):
            raise ValueError("Azure: введите регион ресурса, например westeurope")
        if not isinstance(name, str) or not re.fullmatch(r"ru-RU-[A-Za-z]+Neural", name):
            raise ValueError("Azure: неверное имя русской нейроголосовой модели")
        voice_settings.update(region=region, name=name)
    rows = raw.get("lines")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
        raise ValueError("Нужно от 1 до 12 реплик")
    lines = []
    line_ids = set()
    for i, line in enumerate(rows, 1):
        label = f"Реплика {i}"
        fields(line, {"id", "text", "template", "scene", "params"}, label)
        line_id = line.get("id", f"line_{i:02d}")
        if not isinstance(line_id, str) or not re.fullmatch(r"line_(?:0[1-9]|1[0-2]|[0-9a-f]{32})", line_id):
            raise ValueError(f"{label}: неверный ID")
        if line_id in line_ids:
            raise ValueError(f"{label}: повторяющийся ID")
        line_ids.add(line_id)
        narration = text(line.get("text"), 130, label)
        line_template = choice(line.get("template", template), TEMPLATES, f"{label}, шаблон")
        scene = choice(line.get("scene"), TEMPLATES[line_template], f"{label}, сцена")
        raw_params = fields(line.get("params", {}), {"heading"} if line_template == "character" else
                            {"heading", "left", "right", "left_value", "right_value"}, f"{label}, параметры")
        params = {"heading": text(raw_params.get("heading", ""), 48, "Заголовок", optional=True)}
        if line_template == "comparison":
            for side, fallback in (("left", "Первый"), ("right", "Второй")):
                params[side] = text(raw_params.get(side, fallback), 16, "Подпись сравнения")
                key = f"{side}_value"
                value = raw_params.get(key, 30 if side == "left" else 70)
                if type(value) not in (int, float) or not 0 <= value <= 9999 or not math.isfinite(value):
                    raise ValueError("Значение сравнения: число от 0 до 9999")
                params[key] = value
        lines.append({"id": line_id, "text": narration, "template": line_template, "scene": scene, "params": params})
    return {"version": 1, "title": title, "template": template, "lines": lines,
            "voice": voice_settings, "music": music}


def plan(project):
    rows = project["lines"]
    templates = {row["template"] for row in rows}
    scenes = [f'{row["template"]}/{row["scene"]}' + ("/2-items" if row["template"] == "comparison" else "")
              for row in rows]
    return {
        "hook": project["lines"][0]["text"],
        "hook_type": "реплика персонажа" if rows[0]["template"] == "character" else "сравнение",
        "scenes": scenes,
        "character": "ведущий" if "character" in templates else "без персонажа",
        "location": ("сцена и инфографика" if len(templates) > 1 else
                     "плоская сцена" if "character" in templates else "инфографический экран"),
        "visual_devices": sorted({TEMPLATES[row["template"]][row["scene"]] for row in rows}),
        "music": MUSIC[project["music"]],
    }


def read(path):
    return validate(json.loads(path.read_text(encoding="utf-8")))


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
