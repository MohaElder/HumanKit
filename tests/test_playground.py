"""WebGL export tests using synthetic geometry only."""

import gzip
import io
import struct
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import numpy as np
    from PIL import Image
    from playground.pack import EXPRESSIONS, encode, pack_portraits
    from playground.visibility import depth_test, directions, groom_color
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "numba", "scipy", "PIL"}:
        raise
    np = None


@unittest.skipUnless(np is not None, "Use the Playground packing environment")
class PlaygroundTests(unittest.TestCase):
    def test_reference_pack_rejects_missing_views_before_encoding(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            Image.new("RGB", (2048, 2048)).save(path / "blender-0.png")
            with self.assertRaisesRegex(FileNotFoundError, "blender-45"):
                pack_portraits(path, path)
            self.assertFalse(list(path.glob("*.webp")))

    def test_reference_pack_rejects_thumbnail_as_source(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            Image.new("RGB", (440, 440)).save(path / "blender-0.png")
            with self.assertRaisesRegex(ValueError, "2048"):
                pack_portraits(path, path)

    def test_silhouette_rejects_hidden_point(self):
        points = np.array(
            [[0, 0, 0.1], [6, 0, 0.1], [0, 6, 0.1], [2, 2, 0.091], [2, 2, 0.10]], "f"
        )
        vis = depth_test(points, np.array([[0, 1, 2]], "i"), 8)
        self.assertEqual((vis[3], vis[4]), (0, 1))

    def test_camera_basis_and_crown(self):
        cameras = list(directions())
        self.assertEqual(len(cameras), 9)
        for name, view, basis in cameras:
            np.testing.assert_allclose(basis @ view, [0, 0, 1], atol=1e-6)
            self.assertAlmostEqual(float(np.linalg.det(basis)), 1, places=5, msg=name)
        np.testing.assert_array_equal(cameras[-1][-1] @ [1, 2, 3], [1, -3, 2])

    def test_empty_bake_is_rejected(self):
        with TemporaryDirectory() as folder:
            Image.new("RGBA", (12, 12)).save(Path(folder) / "front.png")
            with self.assertRaisesRegex(ValueError, "misframed"):
                groom_color(Path(folder), np.zeros((1, 9, 3), "f"), [0, 0, 0])

    def test_odd_vertex_count_keeps_strands_aligned(self):
        v = np.zeros((3, 3), "f")
        byte = np.zeros((3, 1), "u1")
        buffers = [v, v, byte, np.zeros((3, 8), "u1"), byte] + [v] * len(EXPRESSIONS)
        strands = np.full((1, 9, 3), 0.5, "f")
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            file = Path(folder) / "portrait.bin"
            encode(
                file,
                buffers,
                np.array([[0, 1, 2]], "<u4"),
                strands,
                np.zeros_like(strands, dtype="u1"),
            )
            raw = gzip.decompress(file.read_bytes())
            version, count, n, hair, steps, poses = struct.unpack_from("<6I", raw)
            self.assertEqual(
                (version, count, n, hair, steps, poses), (3, 3, 3, 1, 9, 11)
            )
            offset = 24 + 4 * n + (6 + 3 + 1 + 1 + 8 + poses * 3) * count
            self.assertEqual(offset % 2, 0)
            self.assertEqual(struct.unpack_from("<h", raw, offset)[0], 7000)
            self.assertEqual(len(raw), offset + hair * steps * 9)
