"""Compact, comparable summaries of successfully built episodes."""
import json
import re
from difflib import SequenceMatcher

TEXT = ("hook", "hook_type", "character", "location", "music")
LISTS = ("scenes", "visual_devices")
RECENT = 12
START_MODES = ("cold", "preroll")
PROFILES = ("short", "standard")


def load_plan(path):
    plan = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict):
        raise ValueError(f"{path}: нужен JSON-объект")
    for field in (*TEXT, "payoff"):
        value = plan.get(field)
        if not isinstance(value, str) or not value.strip() or len(value) > 180:
            raise ValueError(f"{path}: {field} — непустая строка до 180 символов")
    for field in LISTS:
        value = plan.get(field)
        if not isinstance(value, list) or not 1 <= len(value) <= 20 or not all(
                isinstance(item, str) and item.strip() and len(item) <= 60 for item in value):
            raise ValueError(f"{path}: {field} — список из 1–20 коротких тегов")
    result = {field: plan[field] for field in (*TEXT, *LISTS, "payoff")}
    for field, choices in (("start_mode", START_MODES), ("profile", PROFILES)):
        if field in plan:
            if plan[field] not in choices:
                raise ValueError(f"{path}: {field} — {' / '.join(choices)}")
            result[field] = plan[field]
    if norm(result["payoff"]) == norm(result["hook"]) or not norm(result["payoff"]):
        raise ValueError(f"{path}: payoff — сформулируйте конкретный ответ или результат, не повторяя хук")
    return result


def read_history(path):
    try:
        with path.open(encoding="utf-8") as src:
            latest = {}
            for line in src:
                if line.strip():
                    entry = json.loads(line)
                    slug = entry["slug"]
                    latest.pop(slug, None)
                    latest[slug] = entry
            return list(latest.values())
    except FileNotFoundError:
        return []


def norm(value):
    return " ".join(re.findall(r"\w+", value.casefold().replace("ё", "е")))


def overlap(a, b):
    return len(a & b) / len(a | b) if a or b else 0


def similarity(a, b):
    match = lambda field: norm(a[field]) == norm(b[field])
    hook = max(overlap(set(norm(a["hook"]).split()), set(norm(b["hook"]).split())),
               0.65 if match("hook_type") else 0)
    first, second = (list(map(norm, plan["scenes"])) for plan in (a, b))
    scenes = max(SequenceMatcher(None, first, second, autojunk=False).ratio(),
                 SequenceMatcher(None, second, first, autojunk=False).ratio())
    devices = overlap(set(map(norm, a["visual_devices"])), set(map(norm, b["visual_devices"])))
    return (0.23 * hook + 0.34 * scenes + 0.08 * match("character") + 0.10 * match("location")
            + 0.20 * devices + 0.05 * match("music"))


def recent_entries(path, slug):
    return [entry for entry in read_history(path) if entry["slug"] != slug][-RECENT:]


def check_plan(path, slug, plan, allow_similar=False):
    entries = recent_entries(path, slug)
    if not entries:
        print("similarity: нет предыдущих выпусков", flush=True)
        return
    score, previous = max((similarity(plan, entry), entry["slug"]) for entry in entries)
    status = f"similarity: {score:.0%} — {previous}"
    if score >= 0.75 and not allow_similar:
        raise ValueError(f"{status}: план слишком похож; измените хук, композицию или последовательность сцен")
    if score >= 0.55:
        status += " (предупреждение: проверьте сходство)"
    print(status, flush=True)


def warn_phrase(path, slug, line):
    words = norm(line).split()
    if not words:
        return
    for entry in reversed(recent_entries(path, slug)):
        if norm(entry.get("first_line", "")).split()[:1] == words[:1]:
            print(f"opening: повтор первого слова «{words[0]}» — {entry['slug']}", flush=True)
            return


def warn_composition(path, slug, hashes):
    for entry in reversed(recent_entries(path, slug)):
        pairs = list(zip(hashes, entry.get("opening_hashes", [])))
        if len(pairs) >= 2 and sum((int(a, 16) ^ int(b, 16)).bit_count() <= 8
                                   for a, b in pairs) * 4 >= len(pairs) * 3:
            print(f"opening: похожая композиция первых кадров — {entry['slug']}", flush=True)
            return


def append_plan(path, slug, plan, **observed):
    record = {"slug": slug, **plan, **observed}
    if record in read_history(path):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as dest:
        dest.write(json.dumps(record, ensure_ascii=False) + "\n")
