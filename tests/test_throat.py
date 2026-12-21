"""Contracts and local deformation tests without loading a production head."""

import unittest
import person

try:
    import numpy as np
    from tools.throat import span, relief
except ModuleNotFoundError as exc:
    if exc.name != "numpy":
        raise
    np = None


class ThroatSpec(unittest.TestCase):
    def test_opt_in(self):
        def cast(**extra):
            return person.parse(
                dict(actor="Demo", body=dict(base="Leif", height_cm=178, **extra))
            )["body"]

        self.assertNotIn("larynx_mm", cast())
        for x in [0, 2.5, 6]:
            self.assertEqual(cast(larynx_mm=x)["larynx_mm"], x)
        for value in [True, -0.1, 6.01, float("nan"), "4"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                cast(larynx_mm=value)


@unittest.skipUnless(np is not None, "Use HUMANKIT_PYTHON for numerical tests")
class ThroatShape(unittest.TestCase):
    def test_anterior_lift_and_fixed_boundaries(self):
        for height in (1.45, 1.78, 2.05):
            with self.subTest(height=height):
                jaw = (
                    np.array([[0, -0.04, 0.865], [0, 0.03, 0.89], [-0.05, -0.02, 0.85]])
                    * height
                )
                shirt = (
                    np.array([[0, -0.046, 0.82], [0, 0.04, 0.85], [0.06, 0, 0.86]])
                    * height
                )
                top, bottom, center = span(jaw, shirt, height)
                self.assertAlmostEqual(top, 0.865 * height)
                self.assertAlmostEqual(bottom, 0.823 * height)
                levels = np.linspace(bottom, top, 161)
                x = np.zeros_like(levels)
                front = np.stack((x, x - 0.034 * height, levels), axis=1)
                data = np.vstack(
                    (
                        front,
                        front + [0, 0.08 * height, 0],
                        front + [0.04 * height, 0, 0],
                    )
                )
                peaks = []
                for t in np.linspace(0, 1, 5):
                    d = relief(data, (top, bottom, center), height, t)
                    self.assertTrue(np.isfinite(d).all())
                    self.assertFalse(np.any(d[len(levels) :]))
                    self.assertFalse(np.any(d[[0, len(levels) - 1]]))
                    self.assertLess(d[:, 1].min(), -0.0009)
                    self.assertGreater(d[:, 1].min(), -0.0013)
                    self.assertTrue(
                        np.all(np.diff(levels + 6 * d[: len(levels), 2]) > 0)
                    )
                    peaks.append(levels[d[:, 1].argmin()])
                self.assertTrue(np.all(np.diff(peaks) > 0))

    def test_closed_collar_has_no_free_span(self):
        seam = np.array([[0, -0.04, 1.52], [0, 0.04, 1.55]])
        with self.assertRaisesRegex(ValueError, "visible throat"):
            span(seam, np.array([[0, -0.06, 1.514]]), 1.75)
