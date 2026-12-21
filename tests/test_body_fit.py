"""Synthetic observations only. No personal images, weights or Blender needed."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import person
from tools.proportions import HEAD, LIMITS

try:
    import numpy as np
    from PIL import Image
    from tools import body_fit, body_refs, body_eval
    from tools.mount import fit_neck
except ModuleNotFoundError as error:
    if error.name not in ("numpy", "PIL", "scipy"):
        raise
    np = None


class FitContract(unittest.TestCase):
    def test_parameter_bounds(self):
        for name, (lo, hi) in (HEAD | {k: (-v, v) for k, v in LIMITS.items()}).items():
            for x in [lo - 0.0001, hi + 0.0001, float("nan"), False]:
                with self.subTest(key=name, x=x), self.assertRaises(ValueError):
                    person.parse(
                        dict(
                            actor="Demo",
                            body={"base": "Mira", "height_cm": 173, name: x},
                        )
                    )

    def test_fit_only_is_headless(self):
        deps = person.dependencies("Leif", False, fit_only=True)
        self.assertNotIn("FACEKIT_ROOT", deps)
        self.assertNotIn("BLENDER", deps)
        self.assertNotIn(person.GALLERY, deps["BODYKIT_ROOT"])
        self.assertIn(person.P / "dress.py", deps["BODYKIT_ROOT"])


@unittest.skipUnless(np is not None, "Run with HUMANKIT_PYTHON for numerical tests")
class PhotoFit(unittest.TestCase):
    def test_neck_changes_throat_but_locks_joint(self):
        angle = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        ring = np.array(
            [0.08 * np.sin(angle), 0.075 * np.cos(angle), np.full_like(angle, 1.52)]
        ).T
        original = np.concatenate([ring, ring, ring - [0, 0, 0.3]])
        joint = {
            "V": original.copy()[None, :, :],
            "fac": np.repeat([0.0, 1.0, 0.0], 48),
        }
        spec = dict(height_cm=178, neck_width=0.066, neck_depth=0.07)
        result = fit_neck(joint, spec, 1.54)
        fitted = joint["V"][0]
        np.testing.assert_array_equal(fitted[48:], original[48:])
        for axis in (0, 1):
            self.assertLess(np.ptp(fitted[:48, axis]), np.ptp(original[:48, axis]))
        self.assertNotEqual(*result["scale_xy"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def panel(self, side=False):
        # Alpha masks with a 500 px height and known section diameters.
        mask = np.zeros((560, 256, 4), dtype=np.uint8)

        def rect(x, y, w, h):
            mask[y : y + h, x : x + w, 3] = 255

        rect(104, 30, 48, 70)
        rect(112, 96, 32, 30)
        rect(88, 119, 80, 175)
        if side:
            rect(97, 280, 62, 140)
            rect(106, 405, 44, 125)
        else:
            rect(61, 119, 134, 55)
            for x in (61, 175):
                rect(x, 155, 20, 171)
            for x in (88, 134):
                rect(x, 280, 34, 250)
        return mask

    def test_sheet_and_separate_views_agree(self):
        cols = [self.panel(), self.panel(True), self.panel()]
        sheet = self.path / "turnaround.png"
        Image.fromarray(np.hstack(cols)).save(sheet)
        (self.path / "body.json").write_text('{"source":"generated","hair_cm":0}')
        a = body_refs.observe(self.path, 178)
        for key, col in zip(("front", "side", "back"), cols):
            Image.fromarray(col).save(self.path / (key + ".png"))
        with self.assertRaisesRegex(ValueError, "single three-column"):
            body_refs.observe(self.path, 178)
        sheet.unlink()
        b = body_refs.observe(self.path, 178)
        for key in a["views"]:
            self.assertEqual(a["views"][key]["bands"], b["views"][key]["bands"])
        self.assertEqual(a["views"]["front"]["stature_px"], 500)
        self.assertAlmostEqual(a["views"]["front"]["bands"]["waist"][0][1], 80 / 500)
        self.assertAlmostEqual(a["views"]["front"]["bands"]["calf"][0][1], 34 / 500)
        self.assertAlmostEqual(
            body_eval.proportions(a)["shoulder_to_head_width"], 134 / 48, places=3
        )

    def test_no_scale_inferred_from_a_portrait(self):
        Image.fromarray(self.panel()[60:480]).save(self.path / "front.png")
        with self.assertRaisesRegex(ValueError, "margins"):
            body_refs.observe(self.path, 178)

    def test_reject_ambiguous_input(self):
        Image.fromarray(self.panel(True)).save(self.path / "front.png")
        with self.assertRaisesRegex(ValueError, "profile"):
            body_refs.observe(self.path, 178)
        (self.path / "body.json").write_text('{"source":"measured","hair_cm":-1}')
        with self.assertRaises(ValueError):
            body_refs.observe(self.path, 178)

    def test_real_solver_bounded_and_back_cannot_steer_fit(self):
        profile = self.path / "db/Leif"
        profile.mkdir(parents=True)
        (profile / "Mira.json").write_text(
            json.dumps(dict(identity=[0] * 45, skeleton={}))
        )
        job = person.parse(dict(actor="Demo", body=dict(base="Leif", height_cm=178)))
        job["palmlab"] = str(self.path)
        initial = copy.deepcopy(job)
        target = dict(source="generated", views={})
        for view in ("front", "back"):
            target["views"][view] = dict(
                bands={"waist": [[0.6, 310 / 1780]]}, landmarks={}
            )

        def observe_mesh(mesh, spec, obs, index=None):
            waist = spec["waist"] if index is None else float(index == 2)
            return {(v, "waist"): np.array([345 + 52 * waist]) for v in obs["views"]}

        with patch.object(body_fit, "dressed", return_value={}), patch.object(
            body_fit, "measure", observe_mesh
        ):
            a, r = body_fit.solve(job, target)
            target["views"]["back"]["bands"]["waist"][0][1] = 460 / 1780
            b, s = body_fit.solve(job, target)
        self.assertEqual(initial, job)
        self.assertEqual(a, b)
        self.assertEqual(a["height_cm"], 178)
        self.assertLess(r["train"]["after_mm"], 3)
        self.assertTrue(s["views"]["back"]["held_out"])
        self.assertGreater(s["views"]["back"]["after_mm"], 100)
        self.assertTrue(any("No profile" in w for w in s["warnings"]))
        person.parse(dict(actor="Demo", body=a))
