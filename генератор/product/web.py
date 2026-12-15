"""Loopback-only browser UI and project API."""
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import webbrowser
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .project import read, slug, validate, write
from .voices import recording_files, recording_hash, text_hash

PAGE = Path(__file__).with_name("index.html")
PROJECT = re.compile(r"/api/projects/([^/]+)(?:/(.*))?")
SIMILARITY_WARNING = " (предупреждение: проверьте сходство)"


def open_video(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
            return True
        if sys.platform.startswith("linux"):
            handler = subprocess.run(["xdg-mime", "query", "default", "video/mp4"],
                                     capture_output=True, timeout=5, check=True)
            if not handler.stdout.strip():
                return False
        opener = subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return opener.wait(timeout=5) == 0
        except subprocess.TimeoutExpired:
            threading.Thread(target=opener.wait, daemon=True).start()
            return True
    except (OSError, subprocess.SubprocessError):
        return False


class Store:
    def __init__(self, root, command):
        self.root = root
        self.command = command
        self.token = secrets.token_hex(32)
        self.lock = threading.Lock()
        self.job = None
        (root / "projects").mkdir(parents=True, exist_ok=True)

    def path(self, name):
        return self.root / "projects" / slug(name)

    def idle(self):
        if self.job and self.job["status"] == "running":
            raise ValueError("Дождитесь завершения текущей задачи")

    def projects(self):
        projects = []
        for path in (self.root / "projects").glob("*/project.json"):
            try:
                name = slug(path.parent.name)
                title = read(path)["title"]
                updated = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
            except (OSError, ValueError):
                continue
            projects.append({"id": name, "title": title, "updated_at": updated})
        return sorted(projects, key=lambda item: (item["updated_at"], item["id"]), reverse=True)

    def start(self, name, mode, key):
        with self.lock:
            self.idle()
            project = read(self.path(name) / "project.json")
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            if project["voice"]["provider"] != "azure":
                env.pop("VGEN_AZURE_SPEECH_KEY", None)
            elif key:
                env["VGEN_AZURE_SPEECH_KEY"] = key
            worker = subprocess.Popen([*self.command, "--data-dir", str(self.root), "worker", name, mode],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8", errors="replace")
            job = {"project": name, "mode": mode, "status": "running", "log": deque(maxlen=30), "warning": ""}
            self.job = job
            threading.Thread(target=self.monitor, args=(worker, job), daemon=True).start()

    def monitor(self, worker, job):
        with worker.stdout:
            for line in worker.stdout:
                with self.lock:
                    line = line.rstrip()
                    job["log"].append(line[:500])
                    if line.startswith("similarity: ") and line.endswith(SIMILARITY_WARNING):
                        job["warning"] = "Проверьте сходство: " + line[len("similarity: "):-len(SIMILARITY_WARNING)]
        status = worker.wait()
        with self.lock:
            job["status"] = "error" if status else "done"

    def status(self, name):
        with self.lock:
            if not self.job or self.job["project"] != name:
                return {"status": "idle"}
            return {**self.job, "log": list(self.job["log"])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    @property
    def store(self):
        return self.server.store

    def send(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", len(data))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def json(self, data, code=200):
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def file(self, path, content_type):
        with path.open("rb") as file:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", path.stat().st_size)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            shutil.copyfileobj(file, self.wfile)

    def request_body(self, limit):
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if not 0 <= length <= limit:
            raise ValueError("Пустой или слишком большой запрос")
        return self.rfile.read(length)

    def handle_api(self, change=False):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host:
            return self.json({"error": "Разрешены только локальные запросы"}, 403)
        if change and (self.headers.get("Origin", f"http://{host}") != f"http://{host}"
                       or not hmac.compare_digest(self.headers.get("X-VGen-Token", ""), self.store.token)):
            return self.json({"error": "Откройте редактор из V-Gen"}, 403)
        route = urlsplit(self.path).path
        if not change and route == "/":
            html = PAGE.read_text(encoding="utf-8").replace("__VGEN_TOKEN__", self.store.token)
            return self.send(200, html.encode(), "text/html; charset=utf-8")
        if not change and route == "/api/projects":
            return self.json(self.store.projects())
        match = PROJECT.fullmatch(route)
        if not match:
            return self.json({"error": "Страница не найдена"}, 404)
        name, action = match.groups()
        folder = self.store.path(name)
        project_file = folder / "project.json"
        if not change:
            if action is None:
                return self.json(read(project_file))
            if action == "status":
                return self.json(self.store.status(name))
            if action == "recordings":
                with self.store.lock:
                    lines = read(project_file)["lines"]
                    dest = folder / "recordings"
                    return self.json({line_id: recording_hash(dest, line_id)
                                      for line in lines if recording_files(dest, line_id := line["id"])})
            if action == "video":
                return self.file(folder / "result/out.mp4", "video/mp4")
            if re.fullmatch(r"preview/scene_[0-9]{2}\.png", action):
                return self.file(folder / "result" / action, "image/png")
        else:
            if action in ("preview", "render"):
                body = json.loads(self.request_body(4096))
                key = body.get("key", "") if isinstance(body, dict) else None
                if not isinstance(key, str) or len(key) > 256 or any(ord(c) < 33 for c in key):
                    raise ValueError("Неверный формат ключа Azure")
                self.store.start(name, action, key)
                return self.json({"status": "running"}, 202)
            if action == "open":
                path = folder / "result/out.mp4"
                if not path.is_file():
                    raise FileNotFoundError(path)
                if open_video(path):
                    return self.json({"status": "opened"})
                return self.json({"status": "unavailable", "path": str(path)})
            with self.store.lock:
                self.store.idle()
                if action is None:
                    project = validate(json.loads(self.request_body(64 * 1024)))
                    folder.mkdir(exist_ok=True)
                    write(project_file, project)
                    return self.json(project)
                upload = re.fullmatch(r"recordings/(line_[a-f0-9]+)/(wav|mp3)", action)
                if upload:
                    stem, suffix = upload.groups()
                    line = next((line for line in read(project_file)["lines"] if line["id"] == stem), None)
                    if line is None:
                        raise ValueError("Реплика не найдена")
                    audio = self.request_body(12 * 1024 * 1024)
                    if not audio:
                        raise ValueError("Файл записи пуст")
                    dest = folder / "recordings"
                    dest.mkdir(exist_ok=True)
                    temp = dest / f"{stem}.tmp"
                    temp.write_bytes(audio)
                    other = "mp3" if suffix == "wav" else "wav"
                    sidecar = dest / f"{stem}.sha256"
                    sidecar.unlink(missing_ok=True)
                    temp.replace(dest / f"{stem}.{suffix}")
                    (dest / f"{stem}.{other}").unlink(missing_ok=True)
                    temp.write_text(text_hash(line["text"]), encoding="ascii")
                    temp.replace(sidecar)
                    return self.json({"status": "saved"})
        return self.json({"error": "Страница не найдена"}, 404)

    def dispatch(self, change):
        try:
            self.handle_api(change)
        except FileNotFoundError:
            self.json({"error": "Проект или файл не найден"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ValueError as exc:
            self.json({"error": str(exc)}, 400)
        except OSError:
            self.json({"error": "Не удалось прочитать или записать файл"}, 500)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)


def serve(root, command, port, browser):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.store = Store(root, command)
        url = f"http://127.0.0.1:{server.server_port}"
        print(url, flush=True)
        if browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
