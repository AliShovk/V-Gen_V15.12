import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from product.project import plan, slug, validate
from product.templates import comparison
from product.voices import azure


def fixture(**changes):
    return {"title": "Сравнение", "template": "comparison",
            "lines": [{"text": "Два результата", "scene": "bars",
                       "params": {"left_value": 20, "right_value": 60}}], **changes}


class ProjectTests(unittest.TestCase):
    def test_projects_default_to_piper_and_generate_history_summary(self):
        data = validate(fixture())
        self.assertEqual(data["voice"], {"provider": "piper", "rate": 0})
        self.assertEqual(plan(data)["hook"], "Два результата")
        self.assertEqual(plan(data)["visual_devices"], ["Столбцы"])
        self.assertEqual(validate(data), data)

    def test_scene_tags_track_visual_structure_not_narration_or_numbers(self):
        original = fixture()
        paraphrase = fixture(lines=[{"text": "Вот как отличаются итоги", "scene": "bars",
                                     "params": {"left_value": 20, "right_value": 60}}])
        first, second = (plan(validate(data)) for data in (original, paraphrase))
        self.assertNotEqual(first["hook"], second["hook"])
        self.assertEqual(first["scenes"], second["scenes"])
        paraphrase["lines"][0]["params"]["left_value"] = 45
        self.assertEqual(first["scenes"], plan(validate(paraphrase))["scenes"])
        paraphrase["lines"][0]["scene"] = "cards"
        self.assertNotEqual(first["scenes"], plan(validate(paraphrase))["scenes"])

    def test_project_rejects_unsafe_names_and_unsupported_data(self):
        for name in ("../escape", "con", "foo/bar"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                slug(name)
        for overrides in (
                {"script": "episode.py"}, {"voice": {"provider": "edge"}},
                {"voice": {"provider": "azure", "region": "evil.example"}},
                {"voice": {"provider": "azure", "region": "westeurope", "key": "not-saved"}},
                {"lines": [{"text": "Два результата", "scene": "action"}]},
                {"lines": [{"text": "Два результата", "scene": "cards", "params": {"left_value": float("nan")}}]},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                validate(fixture(**overrides))


class AzureTests(unittest.TestCase):
    def test_default_voice_and_xml_escaped_narration_use_official_region_endpoint(self):
        settings = validate(fixture(voice={"provider": "azure", "region": "westeurope",
                                           "rate": 10}))["voice"]
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b"fake-mock-recording"
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "clip.wav"
            with patch.dict("os.environ", {"VGEN_AZURE_SPEECH_KEY": "unit-test-only"}), \
                 patch("urllib.request.build_opener", return_value=opener):
                azure("А & Б < 5", dest, settings)
            request = opener.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1")
            self.assertIn(b'ru-RU-DmitryNeural', request.data)
            self.assertIn("А &amp; Б &lt; 5".encode(), request.data)
            self.assertEqual(dest.read_bytes(), b"fake-mock-recording")


class TemplateTests(unittest.TestCase):
    def test_comparison_bars_scale_to_the_largest_fraction(self):
        primitives = MagicMock()
        primitives.ease_out.return_value = 1
        comparison(primitives, None, "bars", 1, {
            "left": "A", "right": "B", "left_value": 0.001, "right_value": 0.008,
        })
        heights = [1210 - draw.args[1][1] for draw in primitives.rrect.call_args_list]
        self.assertEqual(heights, [78.75, 630])
