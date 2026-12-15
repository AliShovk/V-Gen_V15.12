import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from product.voices import azure  # noqa: E402


class AzureTests(unittest.TestCase):
    def test_default_voice_and_xml_escaped_narration_use_official_region_endpoint(self):
        from settings import DEFAULTS

        settings = {"region": "westeurope", "name": DEFAULTS["voice"]["voice"], "rate": 10}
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

    def test_invalid_region_rejected_before_network_request(self):
        with patch("urllib.request.build_opener") as opener:
            with self.assertRaisesRegex(ValueError, "регион"):
                azure("Тест", Path("unused.wav"), {"region": "evil.example",
                                                   "name": "ru-RU-DmitryNeural", "rate": 0})
        opener.assert_not_called()
