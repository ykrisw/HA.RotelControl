"""Check that HA and the control panel have matching, complete translations."""

import json
import re
import unittest
from importlib.resources import files
from pathlib import Path
from string import Formatter

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "rotel_control"


def flattened_strings(tree, path=()):
    """Read every translated string, including form errors and service messages."""
    for key, value in tree.items():
        if isinstance(value, dict):
            yield from flattened_strings(value, path + (key,))
        else:
            yield path + (key,), value


class TranslationTests(unittest.TestCase):
    def test_catalogs_cover_all_languages_shipped_by_the_target_frontend(self):
        frontend = files("hass_frontend").joinpath("static", "translations")
        languages = {
            match[1]
            for entry in frontend.iterdir()
            if (match := re.fullmatch(r"(.+)-[0-9a-f]{32}\.json", entry.name))
        }
        self.assertIn("zh-Hant", languages)
        self.assertIn("pt-BR", languages)
        backend = {
            entry.stem: json.loads(entry.read_text(encoding="utf-8"))
            for entry in (COMPONENT / "translations").glob("*.json")
        }
        self.assertEqual(set(backend), languages)

        panel = (COMPONENT / "frontend" / "panel.js").read_text(encoding="utf-8")
        panel_catalog, _ = json.JSONDecoder().raw_decode(
            panel.removeprefix("const labels = ")
        )
        self.assertEqual(set(panel_catalog), {lang.lower() for lang in languages})

        english = dict(flattened_strings(backend["en"]))
        self.assertEqual(
            backend["en"],
            json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8")),
        )
        form_fields = {
            "host", "port", "max_volume", "create_panel", "show_sidebar", "panel_title"
        }
        panel_fields = {
            "source",
            "volume",
            "audio",
            "power",
            "mute",
            "down",
            "up",
            "analog",
            "noSignal",
            "unavailable",
            "failed",
        }
        formatter = Formatter()
        for lang, translations in backend.items():
            with self.subTest(language=lang):
                self.assertEqual(
                    set(translations["config"]["step"]["user"]["data"]), form_fields
                )
                self.assertEqual(
                    set(translations["options"]["step"]["init"]["data"]), form_fields
                )
                actual = dict(flattened_strings(translations))
                self.assertEqual(set(actual), set(english))
                for key, value in actual.items():
                    self.assertIsInstance(value, str)
                    self.assertTrue(value.strip(), key)
                    self.assertEqual(
                        {name for _, name, _, _ in formatter.parse(value) if name},
                        {
                            name
                            for _, name, _, _ in formatter.parse(english[key])
                            if name
                        },
                        key,
                    )
                labels = panel_catalog[lang.lower()]
                self.assertEqual(set(labels), panel_fields)
                self.assertTrue(
                    all(
                        isinstance(value, str) and value.strip()
                        for value in labels.values()
                    )
                )
