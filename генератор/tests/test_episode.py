import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "engine")]

from episode import prepare_voice, settings_for_run
from episode_audio import pcm, trim_edges, voice_margin
from episode_delivery import merge_publish_card, publish_card
from episode_history import append_plan, check_plan, load_plan, read_history, similarity, warn_composition, warn_phrase
from engine import lighting
from engine.safe_zones import SAFE, caption_center, caption_width
from make_voice import piper_line
from preview_hook import R, _composite_overlay

PLAN = {
    "hook": "Куда исчез свет?", "hook_type": "вопрос", "scenes": ["сравнение", "ответ"],
    "character": "кошка", "location": "ночной город", "visual_devices": ["силуэт"], "music": "джаз",
    "payoff": "Свет скрывает тень от облака.",
}
OTHER = {
    "hook": "Три секунды до старта.", "hook_type": "отсчёт", "scenes": ["старт", "поворот"],
    "character": "робот", "location": "орбита", "visual_devices": ["панорама"], "music": "эмбиент",
    "payoff": "Поворот двигателя меняет орбиту.",
}


class HistoryTests(unittest.TestCase):
    def test_payoff_must_answer_not_repeat_the_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            for invalid in ("", "...", PLAN["hook"].upper()):
                path.write_text(json.dumps(dict(PLAN, payoff=invalid)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "payoff"):
                    load_plan(path)
            path.write_text(json.dumps(PLAN), encoding="utf-8")
            self.assertEqual(load_plan(path)["payoff"], PLAN["payoff"])

    def test_observed_opening_repeats_warn_without_changing_the_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = Path(tmp) / "history.jsonl"
            hashes = ["8123456789abcdef", "0123456789abcdef"]
            append_plan(history, "old_format", OTHER)
            append_plan(history, "recent", PLAN, first_line="Представь лес.", opening_hashes=hashes)
            with redirect_stdout(io.StringIO()) as stdout:
                warn_phrase(history, "next", "  ПРЕДСТАВЬ стены")
                warn_composition(history, "next", ["8123456789abcdee", hashes[1]])
                check_plan(history, "next", dict(OTHER, hook="Солнце взошло."), allow_similar=True)
            self.assertIn("повтор первого слова", stdout.getvalue())
            self.assertIn("похожая композиция", stdout.getvalue())
            with redirect_stdout(io.StringIO()) as stdout:
                warn_composition(history, "next", ["7edcba9876543210", "fedcba9876543210"])
                warn_phrase(history, "recent", "Представь лес.")
            self.assertEqual(stdout.getvalue(), "")

    def test_scene_similarity_blocks_in_either_build_order(self):
        first = dict(PLAN, scenes=list("tide"))
        second = dict(PLAN, scenes=list("diet"))
        self.assertEqual(similarity(first, second), similarity(second, first))
        with tempfile.TemporaryDirectory() as tmp:
            for i, (previous, candidate) in enumerate(((first, second), (second, first))):
                history = Path(tmp) / f"history_{i}.jsonl"
                append_plan(history, "previous", previous)
                with self.assertRaisesRegex(ValueError, "план слишком похож"):
                    check_plan(history, "next", candidate)

    def test_gate_and_idempotent_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = Path(tmp) / "history.jsonl"
            append_plan(history, "first", PLAN)
            append_plan(history, "first", PLAN)
            self.assertEqual(len(history.read_text(encoding="utf-8").splitlines()), 1)
            self.assertAlmostEqual(similarity(PLAN, PLAN), 1)
            self.assertEqual(similarity(PLAN, OTHER), 0)
            with self.assertRaisesRegex(ValueError, "first"):
                check_plan(history, "new", PLAN)
            check_plan(history, "new", PLAN, allow_similar=True)
            check_plan(history, "first", PLAN)
            check_plan(history, "second", OTHER)
            append_plan(history, "first", OTHER)
            self.assertEqual(read_history(history), [{"slug": "first", **OTHER}])


class OverlayTests(unittest.TestCase):
    def test_gravity_speed_badge_is_not_graded_with_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            voice = directory / "voice"
            voice.mkdir()
            lines = [{"text": "Реплика", "dur": 3, "file": "voice/line.wav"}] * 7
            (voice / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
            settings = directory / "settings.json"
            settings.write_text('{"video": {"quality": "realistic"}}', encoding="utf-8")
            script = """
import runpy
import sys
from PIL import Image, ImageFont

episode = runpy.run_path(sys.argv[1])
F = episode["F"]
F.font = lambda *args: ImageFont.load_default(24)
episode["speed_badge"].__globals__["font"] = F.font
t = episode["SCENES"][1][0] + 1.25
episode["frame_at"](t).save("normal.png")
F.grade = lambda scene: Image.new("RGB", scene.size)
episode["frame_at"](t).save("black-scene.png")
print(F.CORAL)
"""
            result = subprocess.run([sys.executable, "-c", script,
                                     ROOT / "episodes/gravity_loss_03/ep_gravity.py"],
                                    cwd=directory, env=dict(os.environ, VIDEO_MULT_SETTINGS=str(settings)),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            coral = tuple(map(int, result.stdout.strip().strip("()").split(",")))
            for label in ("normal", "black-scene"):
                with self.subTest(grade=label), Image.open(directory / f"{label}.png") as frame:
                    badge = frame.crop((0, 0, 380, 190))
                    colors = {color: count for count, color in badge.getcolors(badge.width * badge.height)}
                    self.assertGreater(colors.get(coral, 0), 100)

    def test_material_has_directional_light_and_respects_mask(self):
        color = (118, 95, 71)
        image = Image.new("RGBA", (130, 130), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        self.assertTrue(lighting.paint(pen, "ellipse", (8, 8, 119, 119), color))
        self.assertGreater(sum(image.getpixel((43, 42))[:3]), sum(image.getpixel((86, 86))[:3]))
        self.assertEqual(image.getpixel((8, 8)), (0, 0, 0, 0))
        self.assertEqual(image.getpixel((43, 42))[3], 255)
        self.assertFalse(lighting.paint(pen, "ellipse", (8, 8, 119, 119), (*color, 90)))

    def test_contact_shadow_fades_and_keeps_transparent_edges(self):
        image = Image.new("RGBA", (120, 80))
        self.assertTrue(lighting.contact_shadow(ImageDraw.Draw(image), (10, 20, 109, 59), (28, 34, 38), 140))
        self.assertGreater(image.getpixel((59, 39))[3], image.getpixel((30, 39))[3])
        self.assertEqual(image.getpixel((10, 20)), (0, 0, 0, 0))

    def test_cylinder_keeps_light_direction_and_material_changes_reflections(self):
        image = Image.new("RGBA", (160, 160))
        pen = ImageDraw.Draw(image)
        fill = (150, 125, 100)
        self.assertTrue(lighting.capsule(pen, (48, 24), (48, 136), 17, 17, fill, None, 0, "metal"))
        self.assertGreater(sum(image.getpixel((40, 80))[:3]), sum(image.getpixel((59, 80))[:3]) + 60)
        self.assertEqual(image.getpixel((32, 9))[3], 0)
        self.assertNotEqual(lighting.material(fill, "cylinder", "metal").tobytes(),
                            lighting.material(fill, "cylinder", "fabric").tobytes())

    def test_cast_shadow_projects_height_down_and_right(self):
        image = Image.new("RGBA", (220, 130))
        pen = ImageDraw.Draw(image)
        self.assertTrue(lighting.cast_shadow(pen, [((45, 80), (45, 20), 14)], 80, 160))
        self.assertGreater(image.getpixel((88, 92))[3], 55)
        self.assertEqual(image.getpixel((12, 92))[3], 0)
        self.assertEqual(image.getpixel((45, 25))[3], 0)

    def test_voice_source_changes_reset_disclosure_without_discarding_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "meta.json"
            previous = publish_card(PLAN, "Реплика", "recording")
            previous["youtube_title"] = "Мой заголовок"
            previous["music_rights"]["confirmed"] = True
            previous["ai_voice_checklist"].update(confirmed=True, note="Моя заметка")
            path.write_text(json.dumps(previous), encoding="utf-8")
            updated = merge_publish_card(path, publish_card(PLAN, "Реплика", "piper"))
            self.assertEqual(updated["voice_provider"], "piper")
            self.assertTrue(updated["ai_voice_checklist"]["synthetic_narration"])
            self.assertFalse(updated["ai_voice_checklist"]["confirmed"])
            self.assertEqual(updated["ai_voice_checklist"]["note"], "Моя заметка")
            self.assertTrue(updated["music_rights"]["confirmed"])
            self.assertEqual(updated["youtube_title"], "Мой заголовок")
            updated["ai_voice_checklist"].update(confirmed=True, synthetic_narration=False)
            path.write_text(json.dumps(updated), encoding="utf-8")
            rebuilt = merge_publish_card(path, publish_card(PLAN, "Реплика", "piper"))
            self.assertTrue(rebuilt["ai_voice_checklist"]["synthetic_narration"])
            self.assertTrue(rebuilt["ai_voice_checklist"]["confirmed"])

    def test_music_changes_reset_rights_without_discarding_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "meta.json"
            previous = publish_card(PLAN, "Реплика", "recording")
            previous["music_rights"].update(confirmed=True, note="Моя лицензия", audio_signature="original")
            previous["ai_voice_checklist"]["confirmed"] = True
            path.write_text(json.dumps(previous), encoding="utf-8")
            for music, signature in ((PLAN["music"], "original"), ("другая музыка", "original"),
                                     (PLAN["music"], "changed")):
                with self.subTest(music=music, signature=signature):
                    defaults = publish_card({**PLAN, "music": music}, "Реплика", "recording",
                                            audio_signature=signature)
                    updated = merge_publish_card(path, defaults)
                    self.assertEqual(updated["music_rights"]["plan"], music)
                    self.assertEqual(updated["music_rights"]["audio_signature"], signature)
                    self.assertEqual(updated["music_rights"]["confirmed"],
                                     music == PLAN["music"] and signature == "original")
                    self.assertEqual(updated["music_rights"]["note"], "Моя лицензия")
                    self.assertTrue(updated["ai_voice_checklist"]["confirmed"])

    def test_legacy_caption_coordinates_fit_both_safe_zones(self):
        width, height = 1080, 1920
        box_w = caption_width(width, 900)
        box_h = 250
        x, y = caption_center(width, height, 1692, box_h)
        self.assertLess(y, 1692)
        self.assertGreaterEqual(x - box_w / 2, SAFE[0] * width)
        self.assertLessEqual(x + box_w / 2, SAFE[2] * width)
        self.assertLessEqual(y + box_h / 2, SAFE[3] * height)

    def test_publish_card_marks_tts_but_does_not_certify_rights(self):
        card = publish_card(PLAN, "Настоящая первая реплика.", "piper")
        self.assertTrue(card["ai_voice_checklist"]["synthetic_narration"])
        self.assertFalse(card["music_rights"]["confirmed"])
        self.assertIn(PLAN["payoff"], card["reels_caption"])
        self.assertIn("Настоящая первая реплика.", card["youtube_description"])
        self.assertIsNone(publish_card(OTHER, "Запись", "recording")["ai_voice_checklist"]["synthetic_narration"])

    def test_cropped_lanczos_matches_full_frame(self):
        size = (83, 59)
        for box in ((0, 7, 34, 50), (31, 31, 65, 67), (128, 105, 165, 117)):
            with self.subTest(box=box):
                overlay = Image.new("RGBA", (size[0] * R, size[1] * R))
                draw = ImageDraw.Draw(overlay)
                draw.ellipse(box, fill=(241, 89, 97, 141))
                actual = Image.new("RGBA", size, (90, 220, 50, 255))
                expected = actual.copy()
                expected.alpha_composite(overlay.resize(size, Image.LANCZOS))
                _composite_overlay(actual, overlay)
                self.assertEqual(actual.tobytes(), expected.tobytes())


class SettingsTests(unittest.TestCase):
    def test_piper_is_default_without_proxy(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "settings.json"
            for path in (ROOT / "settings.json", config):
                with self.subTest(path=path):
                    voice = settings_for_run(path)["voice"]
                    self.assertEqual((voice["engine"], voice["voice"], voice["proxy"]),
                                     ("piper", "ru-RU-DmitryNeural", ""))

            config.write_text(json.dumps({"voice": {"engine": "edge", "proxy": "http://127.0.0.1:10809"}}),
                              encoding="utf-8")
            self.assertEqual(settings_for_run(config)["voice"]["proxy"], "http://127.0.0.1:10809")

    def test_relative_piper_model_keeps_sidecar_next_to_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            config = directory / "settings.json"
            model = directory / "snapshots" / "voice.onnx"
            blob = directory / "blobs" / "hash"
            model.parent.mkdir()
            blob.parent.mkdir()
            blob.touch()
            try:
                model.symlink_to(blob)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("creating symlinks needs Windows privileges")
                raise
            model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
            config.write_text(json.dumps({
                "voice": {"piper_model": "snapshots/voice.onnx"},
            }), encoding="utf-8")

            configured_model = Path(settings_for_run(config)["voice"]["piper_model"])
            self.assertEqual(Path(f"{configured_model}.json").read_text(encoding="utf-8"), "{}")
            self.assertEqual(configured_model, model)

    def test_relative_assets_use_original_settings_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            config = directory / "settings.json"
            config.write_text(json.dumps({
                "fonts": {"bold": "assets/bold.ttf", "regular": str(directory / "absolute.ttf")},
                "voice": {"piper_bin": "bin/piper", "piper_model": "assets/model.onnx"},
            }), encoding="utf-8")
            with patch.dict(os.environ, {"VIDEO_MULT_SETTINGS": str(config)}):
                result = settings_for_run(None)
            self.assertEqual(result["fonts"]["bold"], str(directory / "assets/bold.ttf"))
            self.assertEqual(result["fonts"]["regular"], str(directory / "absolute.ttf"))
            self.assertEqual(result["voice"]["piper_bin"], str(directory / "bin/piper"))
            self.assertEqual(result["voice"]["piper_model"], str(directory / "assets/model.onnx"))


class VoiceCacheTests(unittest.TestCase):
    def test_edge_voice_cache_ignores_proxy_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "lines.txt").write_text("test\n", encoding="utf-8")
            cfg = {"voice": {"engine": "edge", "voice": "ru-RU-DmitryNeural",
                             "proxy": "http://127.0.0.1:10809"}}

            def synthesize(*args, **kwargs):
                (directory / "voice/line.wav").write_bytes(b"cached voice")
                (directory / "voice/lines.json").write_text(
                    json.dumps([{"text": "test", "file": "voice/line.wav"}]), encoding="utf-8")

            with patch("episode.run", side_effect=synthesize):
                prepare_voice(directory, directory, cfg, None, {})
            cfg["voice"]["proxy"] = ""
            with patch("episode.run", side_effect=RuntimeError("Edge TTS is unavailable")) as run:
                prepare_voice(directory, directory, cfg, None, {})
                run.assert_not_called()
            self.assertEqual((directory / "voice/line.wav").read_bytes(), b"cached voice")

    def test_piper_voice_cache_tracks_model_target_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "lines.txt").write_text("test\n", encoding="utf-8")
            model = directory / "voice.onnx"
            models = [directory / name for name in ("first", "second")]
            for target in models:
                target.write_bytes(b"model")
                os.utime(target, ns=(1000000000, 1000000000))
            try:
                model.symlink_to(models[0])
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("creating symlinks needs Windows privileges")
                raise
            sidecar = Path(f"{model}.json")
            sidecar.write_text('{"version": 1}', encoding="utf-8")
            os.utime(sidecar, ns=(1000000000, 1000000000))
            cfg = {"voice": {"engine": "piper", "piper_model": str(model)}}

            def synthesize(*args, **kwargs):
                (directory / "voice/line.wav").touch()
                (directory / "voice/lines.json").write_text(
                    json.dumps([{"text": "test", "file": "voice/line.wav"}]), encoding="utf-8")

            with patch("episode.run", side_effect=synthesize) as run:
                prepare_voice(directory, directory, cfg, None, {})
                prepare_voice(directory, directory, cfg, None, {})
                self.assertEqual(run.call_count, 1)
                model.unlink()
                model.symlink_to(models[1])
                prepare_voice(directory, directory, cfg, None, {})
                self.assertEqual(run.call_count, 2)
                sidecar.write_text('{"version": 2}', encoding="utf-8")
                os.utime(sidecar, ns=(3000000000, 3000000000))
                prepare_voice(directory, directory, cfg, None, {})
                self.assertEqual(run.call_count, 3)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class EpisodeTests(unittest.TestCase):
    def test_no_hook_can_export_to_hook_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            frames = directory / "frames"
            frames.mkdir()
            for i in range(15):
                Image.new("RGB", (64, 112), "coral").save(frames / f"f{i:04d}.png")
            audio = directory / "mix.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                tone = [round(6000 * math.sin(2 * math.pi * 440 * i / 44100)) for i in range(22050)]
                wav.writeframes(struct.pack(f"<{len(tone)}h", *tone))
            result = subprocess.run(
                [sys.executable, ROOT / "tools/build.py", "--frames", frames, "--audio", audio,
                 "--no-cover", "--no-hook", "--out", "./hook.mp4"],
                cwd=directory, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((directory / "hook.mp4").is_file())

    def test_bundled_mixes_follow_cold_short_scene_timing(self):
        for slug in ("ant_leaf_01", "ant_scale_02", "gravity_loss_03"):
            with self.subTest(slug=slug), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                (directory / "voice").mkdir()
                sample = directory / "voice/line.wav"
                duration = .4
                sr = 44100
                with wave.open(str(sample), "wb") as audio:
                    audio.setparams((1, 2, sr, 0, "NONE", "not compressed"))
                    audio.writeframes(struct.pack("<h", 2000) * round(sr * duration))
                lines = [{"text": "Реплика", "dur": duration, "file": "voice/line.wav"}] * 7
                (sample.parent / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
                settings = directory / "settings.json"
                settings.write_text(json.dumps({
                    "timeline": {"start": .05, "gap": .2, "min_duration": 0, "tail": .18},
                    "audio": {"music_rms": 0, "sfx_rms": 0},
                }), encoding="utf-8")
                subprocess.run([sys.executable, ROOT / "episodes" / slug / "audio.py"], cwd=directory,
                               env=dict(os.environ, VIDEO_MULT_SETTINGS=str(settings)),
                               capture_output=True, text=True, check=True)
                mix = pcm(directory / "audio/mix.wav")[:, 0]
                speech_end = .05 + 6 * (duration + .2) + duration
                self.assertGreater(abs(int(mix[round(sr * .1)])), 1000, "voice delayed past scene start")
                self.assertAlmostEqual(len(mix) / sr, speech_end + .18, places=4)
                self.assertGreater(abs(int(mix[round(sr * (speech_end - .02))])), 1000)
                self.assertEqual(mix[round(sr * (speech_end + .02))], 0)

    def test_trim_silence_and_detect_music_masking(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "line.wav"
            tone = (6000 * np.sin(np.arange(8820) / 13)).astype("<i2")
            silence = np.zeros(4410, dtype="<i2")
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                audio.writeframes(np.concatenate((silence, tone, silence)).tobytes())
            self.assertAlmostEqual(trim_edges(path, leading=True, trailing=True), .26)
            source = pcm(path)
            self.assertEqual(source.shape[0], 11466)
            music = (7500 * np.cos(np.arange(len(source)) / 21)).astype("<i2")[:, None]
            self.assertGreater(voice_margin(source, source), 12)
            self.assertLess(voice_margin(source, source + music), 12)

    def test_piper_normalizes_model_sample_rate(self):
        run = subprocess.run

        def synthesize(cmd, **kwargs):
            if cmd[0] in ("ffmpeg", "ffprobe"):
                return run(cmd, **kwargs)
            self.assertNotIn("-i", cmd)
            self.assertEqual(kwargs["input"], "Реплика\n".encode("utf-8"))
            self.assertEqual(kwargs["env"]["PYTHONIOENCODING"], "utf-8")
            with wave.open(cmd[cmd.index("-f") + 1], "wb") as raw:
                raw.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
                raw.writeframes(b"\x00\x10" * 22050)

        with tempfile.TemporaryDirectory() as tmp:
            wav = str(Path(tmp) / "line.wav")
            with patch("make_voice.subprocess.run", side_effect=synthesize):
                self.assertAlmostEqual(piper_line("Реплика", wav), 1.0)
            with wave.open(wav, "rb") as pcm:
                self.assertEqual((pcm.getnchannels(), pcm.getsampwidth(), pcm.getframerate()), (2, 2, 44100))

    def test_mp3_recording_import_and_stale_text_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            episode = root / "episode"
            episode.mkdir()
            source = root / "recordings"
            source.mkdir()
            lines = episode / "lines.txt"
            lines.write_text("Реплика\n", encoding="utf-8")
            (source / "lines.json").write_text(
                json.dumps([{"text": "Реплика", "file": "spoken.mp3"}]), encoding="utf-8")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:sample_rate=22050", "-t", "0.35",
                            str(source / "spoken.mp3")], check=True)
            prepare_voice(episode, root, {}, source, {})
            with wave.open(str(root / "voice/line_00.wav"), "rb") as pcm:
                self.assertEqual((pcm.getnchannels(), pcm.getsampwidth(), pcm.getframerate()), (2, 2, 44100))
            lines.write_text("Другой текст\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "не совпадают"):
                prepare_voice(episode, root, {}, source, {})

    def test_isolation_reuse_invalidation_and_early_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            engine = directory / "engine"
            shutil.copytree(ROOT, engine, ignore=shutil.ignore_patterns("out", "tests", "__pycache__"))
            work = directory / "out"
            config = directory / "test.json"
            config.write_text(json.dumps({
                "video": {"width": 160, "height": 280, "fps": 10, "workers": 1, "preset": "ultrafast"},
                "timeline": {"min_duration": 1.2, "tail": 0.48},
                "preview": {"kicker": None, "hook_seconds": 0.4, "ring": None},
            }), encoding="utf-8")

            def invocation(*args, check=True):
                result = subprocess.run(
                    [sys.executable, str(engine / "tools" / "episode.py"), "--work-root", str(work), *args],
                    cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
                if check:
                    self.assertEqual(result.returncode, 0, result.stdout)
                return result

            def setup(slug, plan, tone, color):
                invocation("new", slug)
                ep = engine / "episodes" / slug
                (ep / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
                (ep / "lines.txt").write_text(plan["hook"] + "\n", encoding="utf-8")
                src = ep / f"ep_{slug}.py"
                text = src.read_text(encoding="utf-8").replace("F.CREAM", color)
                src.write_text(text, encoding="utf-8")
                voice = directory / f"voice_{slug}"
                voice.mkdir()
                with wave.open(str(voice / "line_00.wav"), "wb") as wav:
                    wav.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
                    pcm = [round(900 * math.sin(t * tone)) for t in range(13230)]
                    wav.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
                (voice / "lines.json").write_text(json.dumps([{"text": plan["hook"], "file": "line_00.wav"}]),
                                                 encoding="utf-8")
                return src, voice

            scene, voice_a = setup("first", PLAN, 0.056, "F.CREAM")
            _, voice_b = setup("second", OTHER, 0.072, "F.INK")

            invocation("build", "first", "--preview", "--voice-from", str(voice_a))
            preview = work / "first" / "preview" / "scene_00.png"
            self.assertTrue((preview.parent / "safe-zones/scene_00-reels.png").is_file())
            with Image.open(preview) as frame:
                self.assertGreater(len(frame.getcolors(1 << 16)), 1)
            opening = preview.parent / "opening.png"
            realistic = opening.read_bytes()
            self.assertEqual(json.loads((preview.parent.parent / "settings.json").read_text(
                encoding="utf-8"))["video"]["quality"], "realistic")
            invocation("build", "first", "--preview", "--voice-from", str(voice_a), "--quality", "flat")
            self.assertNotEqual(opening.read_bytes(), realistic)

            def build(slug, voice):
                return invocation("build", slug, "--settings", str(config), "--voice-from", str(voice)).stdout

            self.assertIn("frames 0/12, todo 12", build("first", voice_a))
            self.assertIn("frames 0/12, todo 12", build("second", voice_b))
            a, b = (work / slug / "frames" / "f0000.png" for slug in ("first", "second"))
            original = a.read_bytes()
            self.assertNotEqual(original, b.read_bytes())
            stamp = a.stat().st_mtime_ns
            card_path = work / "first" / "meta.json"
            card_path.write_text(json.dumps({
                "youtube_title": "Мой заголовок",
                "reels_caption": "Моя подпись",
                "voice_provider": "recording",
                "ai_voice_checklist": {"confirmed": True, "note": "Проверено"},
                "music_rights": {"confirmed": True},
            }), encoding="utf-8")
            self.assertIn("frames 12/12, todo 0", build("first", voice_a))
            card = json.loads(card_path.read_text(encoding="utf-8"))
            self.assertEqual(card["youtube_title"], "Мой заголовок")
            self.assertEqual(card["reels_caption"], "Моя подпись")
            self.assertTrue(card["ai_voice_checklist"]["confirmed"])
            self.assertEqual(card["ai_voice_checklist"]["note"], "Проверено")
            self.assertTrue(card["music_rights"]["confirmed"])
            self.assertIn("instagram", card["ai_voice_checklist"])
            self.assertIn(PLAN["payoff"], card["youtube_description"])
            self.assertEqual(a.stat().st_mtime_ns, stamp)
            self.assertEqual(len(read_history(work / "history.jsonl")), 2)
            for entry in read_history(work / "history.jsonl"):
                self.assertEqual(entry["first_line"], entry["hook"])
                self.assertGreaterEqual(len(entry["opening_hashes"]), 2)
            self.assertEqual(len((work / "history.jsonl").read_text(encoding="utf-8").splitlines()), 2)

            movie = work / "first" / "out.mp4"
            self.assertTrue(movie.is_file())
            result = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", movie])
            video, audio, poster = json.loads(result)["streams"]
            self.assertEqual(video["codec_name"], "h264")
            self.assertEqual(video["avg_frame_rate"], "10/1")
            self.assertEqual(video["nb_frames"], "16")
            self.assertEqual(video["duration"], audio["duration"])
            self.assertEqual(poster["disposition"]["attached_pic"], 1)

            scene.write_text(scene.read_text(encoding="utf-8").replace("F.CREAM", "F.CORAL"), encoding="utf-8")
            self.assertIn("frames 0/12, todo 12", build("first", voice_a))
            self.assertNotEqual(a.read_bytes(), original)

            audio_script = scene.with_name("audio.py")
            audio_source = audio_script.read_text(encoding="utf-8")
            music = "mix += 300 * (np.arange(len(mix)) % 90 < 45)[:, None]\n"
            audio_script.write_text(audio_source.replace("out = Path", music + "out = Path"), encoding="utf-8")
            build("first", voice_a)
            updated = json.loads(card_path.read_text(encoding="utf-8"))
            self.assertFalse(updated["music_rights"]["confirmed"])
            self.assertTrue(updated["ai_voice_checklist"]["confirmed"])

            setup("duplicate", PLAN, 0.056, "F.CREAM")
            blocked = invocation("build", "duplicate", "--settings", str(config), check=False)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("план слишком похож", blocked.stdout)
            self.assertFalse((work / "duplicate").exists())

            hook = movie.parent / "hook.mp4"
            previous_hook = hook.read_bytes()
            invocation("build", "first", "--settings", str(config), "--voice-from", str(voice_a),
                       "--start-mode", "cold", "--profile", "short")
            result = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", movie])
            video, audio = json.loads(result)["streams"]
            self.assertEqual(video["nb_frames"], "5")
            self.assertEqual(video["duration"], audio["duration"])
            self.assertEqual(hook.read_bytes(), previous_hook)

            old_stamp = movie.stat().st_mtime_ns
            history = work / "history.jsonl"
            old_history = history.read_bytes()
            card_path.write_text('{"youtube_title":', encoding="utf-8")
            broken = invocation("build", "first", "--settings", str(config),
                                "--voice-from", str(voice_a), check=False)
            self.assertNotEqual(broken.returncode, 0, broken.stdout)
            self.assertEqual(movie.stat().st_mtime_ns, old_stamp, "replaced MP4 despite invalid card")
            self.assertEqual(history.read_bytes(), old_history)
            self.assertEqual(card_path.read_text(encoding="utf-8"), '{"youtube_title":')
            self.assertIn("meta.json", broken.stdout)


if __name__ == "__main__":
    unittest.main()
