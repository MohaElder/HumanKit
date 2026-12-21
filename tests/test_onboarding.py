"""Development checkout and standalone onboarding tests without Blender."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import person
from tools.review import VIEWS, write_review


class OnboardingTests(unittest.TestCase):
    def test_docs_and_skill_are_available(self):
        root = person.HERE
        self.assertIn(
            "## Read this if you are an AI agent", (root / "README.md").read_text()
        )
        for path in [
            "AGENTS.md",
            "docs/setup.md",
            "docs/playground.md",
            "playground/index.html",
            "playground/app.js",
            "playground/actor.js",
            "playground/voice.js",
            ".agents/skills/humankit-cast/SKILL.md",
        ]:
            self.assertTrue((root / path).is_file(), path)

    def test_local_path_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sibling = root / "FaceKit"
            sibling.mkdir()
            (sibling / "marker").touch()
            with patch.dict(os.environ, {"FACEKIT_ROOT": ""}):
                self.assertEqual(
                    person.locate("FACEKIT_ROOT", "marker", root, sibling),
                    sibling.resolve(),
                )
            with patch.dict(os.environ, {"FACEKIT_ROOT": str(root)}):
                self.assertEqual(
                    person.locate("FACEKIT_ROOT", "marker", root, sibling),
                    root.resolve(),
                )

    def test_missing_installation_is_actionable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = {
                key: str(root / key)
                for key in (
                    "FACEKIT_ROOT",
                    "BODYKIT_ROOT",
                    "BLENDER",
                    "HUMANKIT_PYTHON",
                )
            }
            cmd = [sys.executable, "-B", str(person.HERE / "person.py"), "--doctor"]
            probe = subprocess.run(
                cmd,
                env={**os.environ, **settings},
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(probe.returncode, 2)
            report = json.loads(probe.stdout)
            self.assertFalse(report["ready"])
            self.assertTrue(set(settings) <= set(report["missing"]))
            self.assertEqual(list(root.iterdir()), [])

    def test_refit_can_skip_new_face_tools(self):
        env = {"HUMANKIT_PYTHON": ["unavailable"]}
        with (
            patch.object(person, "missing_files", return_value=env) as check,
            patch.object(person, "verified") as verify,
        ):
            person.doctor("Mira", "ExistingHead")
            check.assert_called_once_with("Mira", False)
            verify.assert_called_once_with("ExistingHead")

    def test_standalone_review_rejects_modified_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "first take"
            (folder / "views").mkdir(parents=True)
            (folder / "job.json").write_text(
                json.dumps({"actor": "Test", "body": {"base": "Mira"}})
            )
            (folder / "checks.json").write_text(
                json.dumps(
                    {
                        "passed": True,
                        "bare_scalp_height_cm": 169,
                        "neck": {"welded": 1},
                        "actions": {},
                    }
                )
            )
            scene = folder / "Person.blend"
            scene.write_bytes(b"scene")
            views = {}
            for shot in VIEWS:
                image = folder / "views" / (shot + ".png")
                image.write_bytes(shot.encode())
                views[shot] = person.digest(image)
            (folder / "status.json").write_text(
                json.dumps(
                    {
                        "status": "verified",
                        "views": views,
                        "scene_sha256": person.digest(scene),
                    }
                )
            )
            page = folder / "review.html"
            write_review([folder], page)
            self.assertIn('href="./Person.blend"', page.read_text())
            self.assertEqual(page.read_text().count("data-view="), 9)
            overview = folder.parent / "compare.html"
            write_review([folder], overview)
            self.assertIn('href="first%20take/Person.blend"', overview.read_text())
            image.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed file"):
                write_review([folder], page)
