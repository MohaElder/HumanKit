"""Synthetic speech tests. No recordings or model weights required."""

import unittest

try:
    import numpy as np
    from playground.lipkit import features, articulate, LABELS
except ModuleNotFoundError as exc:
    if exc.name != "numpy":
        raise
    np = None


@unittest.skipIf(np is None, "NumPy is optional")
class LipKit(unittest.TestCase):
    def test_clock(self):
        for n in (1, 319, 320, 321, 16000):
            mel, level = features(np.zeros(n))
            self.assertEqual(len(level), (n + 319) // 320)
            self.assertEqual(mel.shape, (1, len(level) * 2, 80))
            self.assertTrue(np.isfinite(mel).all())
        for x in ([], [float("nan")], [[1, 1]]):
            with self.assertRaises(ValueError):
                features(x)

    def test_contacts_and_silence(self):
        def speech(labels, volume=0.1):
            logits = np.full((len(labels), 15), -12.0)
            for i, name in enumerate(labels):
                logits[i, LABELS.index(name)] = 12.0
            curves = np.tile([0.5, 0.0, 0.0], (len(labels), 1))
            return articulate(logits, curves, np.full(len(labels), volume))

        poses = speech(["aa"] * 6 + ["PP"] + ["aa"] * 6)
        self.assertEqual(poses[6].tolist(), [0, 0, 0, 100, 0, 0])
        self.assertGreater(poses[5, 3], 80)
        self.assertGreater(poses[8, 0], 70)
        self.assertFalse(speech(LABELS, 0).any())
        for phone, col in [("FF", 4), ("TH", 5), ("ou", 1), ("ih", 2)]:
            self.assertGreater(speech([phone] * 8)[4, col], 50)

    def test_out_of_sync_model(self):
        with self.assertRaises(ValueError):
            articulate(np.zeros((5, 15)), np.zeros((5, 3)), np.ones(6))
