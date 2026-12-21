"""Small no-Blender contract tests for the agent entry point."""

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import person


class SpecTests(unittest.TestCase):
    def spec(self, **extra):
        return {"actor": "Example", "body": {"base": "Mira", "height_cm": 170}, **extra}

    def test_examples(self):
        for file in (person.HERE / "examples").glob("*.json"):
            with self.subTest(example=file):
                person.parse(person.read(file))

    def test_defaults(self):
        spec = person.parse(self.spec())
        self.assertEqual(spec["body"]["shoulders"], 0)
        self.assertEqual(set(spec["wardrobe"]), {"knit", "chino"})

    def test_values(self):
        for k, v in [
            ("base", "other"),
            ("height_cm", "175"),
            ("height_cm", 205.1),
            ("identity", [0] * 44),
            ("identity", [5] * 45),
            ("hips", True),
            ("waist", float("nan")),
            ("shoulders", -1.01),
            ("weght", 0.4),
        ]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                spec = self.spec()
                spec["body"][k] = v
                person.parse(spec)

    def test_bad_options(self):
        for spec in [
            self.spec(actor="../head"),
            self.spec(actor=""),
            self.spec(debug=False),
            self.spec(surface={"Grain": -1}),
            self.spec(surface={"Warm": 1}),
            self.spec(wardrobe={"jacket": True}),
            self.spec(wardrobe={"knit": "red"}),
            self.spec(skin_linear=[1, 0, 0]),
            self.spec(skin_linear=[0.5, 0.5]),
        ]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                person.parse(spec)

    def test_preexisting_folder_is_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            spec = Path(root) / "input.json"
            spec.write_text(json.dumps(self.spec()))
            args = ["person.py", str(spec), "--out", root]
            with (
                patch.object(sys, "argv", args),
                patch.object(person, "preflight", return_value=None),
                self.assertRaises(FileExistsError),
            ):
                person.main()
            self.assertEqual(list(Path(root).iterdir()), [spec])

    def test_head_identity_actions_and_hash(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(person, "N", Path(root)),
        ):
            directory = Path(root) / "review/Example/hair-v3"
            directory.mkdir(parents=True)
            head = directory / "Head.blend"
            head.write_bytes(b"test")
            info = {
                "actor": "Example",
                "version": "hair-v3",
                "actions": "blink happy sad wink surprise concern".split(),
                "output": person.digest(head),
            }
            path = directory / "validated.json"
            path.write_text(json.dumps(info))
            self.assertEqual(person.verified("Example"), (head, info))
            for change in [
                {"actor": "Different"},
                {"version": "v2"},
                {"actions": ["blink"]},
                {"output": "changed"},
            ]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    path.write_text(json.dumps({**info, **change}))
                    person.verified("Example")

    def test_reference_headers(self):
        def png_header(w, h):
            return b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + struct.pack(">II", w, h)

        with tempfile.TemporaryDirectory() as root:
            d = Path(root)
            (d / "brief.txt").write_text("A fictional adult.")
            sheet = d / "sheet.png"
            for payload in [b"bad", png_header(999, 999), png_header(960, 720)]:
                sheet.write_bytes(payload)
                with self.assertRaises(ValueError):
                    person.references(d)
            sheet.write_bytes(png_header(1024, 1024))
            self.assertEqual(person.references(d), [sheet])
            (d / "front.png").write_bytes(png_header(900, 900))
            with self.assertRaises(ValueError):
                person.references(d)
            sheet.unlink()
            with self.assertRaises(FileNotFoundError):
                person.references(d)
            (d / "profile.png").write_bytes(png_header(900, 900))
            self.assertEqual(len(person.references(d)), 2)


if __name__ == "__main__":
    unittest.main()
