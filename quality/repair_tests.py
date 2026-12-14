"""Analytic checks for repair measurements. Run in the isolated QA environment."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import trimesh
from render import Model
from repair import interior, largest, stamp
from repair_review import contact, cut, view


class RepairTests(unittest.TestCase):
    def test_front_chord(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "plate.glb"
            for depth, expected in [(0.006, 1.0), (0.025, 0.0)]:
                slab = trimesh.creation.box(extents=(2.0, 1.0, depth))
                path.write_bytes(slab.export(file_type="glb"))
                model = Model(path)
                _, _, report = view(model, (0, 0), 200)
                self.assertEqual(report["thin_fraction"], expected)
                self.assertEqual(report["upper_void_px"], 0)
                self.assertEqual(contact(model), 1.0)

    def test_plane_and_surface(self):
        cube = trimesh.creation.box(extents=[1.0, 1.0, 1.0])
        image = cut(cube, 1, 0.0, 200)
        self.assertLess(image[100, 100, 0], 50)
        self.assertGreater(image[25, 25, 0], 200)
        grid = np.zeros((32, 32, 32), bool)
        for i in range(3):
            stamp(grid, cube.vertices * 20 + 16, cube.faces, i, (i + 1) % 3, (i + 2) % 3)
        self.assertFalse(grid[16, 16, 16])
        self.assertTrue(grid[6, 16, 16])
        solid = ~largest(~grid)
        self.assertEqual(solid.sum(), 21**3)

    def test_closed_slice_and_open_slot(self):
        plane = np.zeros((12, 12), bool)
        plane[2:10, 2:10] = True
        plane[3:9, 3:9] = False
        self.assertTrue(interior(plane)[5, 5])
        plane[2, 6] = False
        self.assertFalse(interior(plane)[5, 5])


if __name__ == "__main__":
    unittest.main()
