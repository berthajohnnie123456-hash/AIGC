"""Offline regression cases, using the same QA Python as the repair worker."""

import unittest
from pathlib import Path
from uuid import uuid4

import numpy as np
import trimesh
from auto_repair import run, verdict
from run import ROOT, choose_delivery


class GeneralRepairTests(unittest.TestCase):
    def evaluate(self, mesh, kind="auto"):
        root = ROOT / ".tools" / ("mesh-fixture-" + uuid4().hex)
        root.mkdir(parents=True)
        path = Path(root) / "source.glb"
        original = mesh.export(file_type="glb")
        path.write_bytes(original)
        folder = Path(root) / "inspection"
        report = run(path, folder, kind)
        self.assertEqual(path.read_bytes(), original)
        if report["state"] == "accepted":
            saved = trimesh.load(folder / "candidate.glb", force="mesh")
            self.assertTrue(saved.is_volume)
            self.assertEqual(report["after"]["intersections"], 0)
            self.assertEqual(len(report["overlaps"]), 8)
        return report

    def test_offline_path(self):
        folder = ROOT / ".tools" / ("mesh-offline-" + uuid4().hex)
        folder.mkdir(parents=True)
        mesh = trimesh.creation.box()
        mesh.update_faces(np.arange(11))
        mesh.export(folder / "final.glb")

        def check(module, source, target, option, kind):
            self.assertEqual(module, "auto_repair")
            run(Path(source), Path(target), kind)

        self.assertEqual(choose_delivery(folder, False, check), folder / "inspection/candidate.glb")
        self.assertTrue((folder / "final.glb").is_file())

    def test_no_change(self):
        sphere = trimesh.creation.icosphere()
        self.assertEqual(self.evaluate(sphere)["state"], "clean")
        self.assertEqual(self.evaluate(trimesh.creation.box())["category"], "building")

    def test_duplicate_and_degenerate(self):
        mesh = trimesh.creation.box()
        mesh.faces = np.vstack((mesh.faces, mesh.faces[0], [0, 0, 0]))
        report = self.evaluate(mesh)
        self.assertEqual(report["before"]["duplicate"], 1)
        self.assertGreater(report["before"]["degenerate"], 0)
        self.assertEqual(report["state"], "accepted")

    def test_inverted_and_open(self):
        mesh = trimesh.creation.box()
        mesh.invert()
        self.assertEqual(self.evaluate(mesh)["state"], "accepted")
        mesh.update_faces(np.arange(11))
        self.assertEqual(self.evaluate(mesh)["state"], "accepted")

    def test_tiny_fragment(self):
        box = trimesh.creation.box()
        speck = trimesh.creation.box(extents=[0.01] * 3)
        speck.apply_translation([0, 0.53, 0])
        report = self.evaluate(trimesh.util.concatenate([box, speck]))
        self.assertEqual(report["fragments"], 1)
        self.assertEqual(report["state"], "accepted")
        self.assertEqual(report["after"]["components"], 1)

    def test_keep_assembly(self):
        part = trimesh.creation.box()
        other = part.copy().apply_translation([0, 2, 0])
        result = self.evaluate(trimesh.Scene([part, other]))
        self.assertEqual(result["state"], "review")
        self.assertEqual(result["before"]["detached"], 1)

    def test_gate(self):
        report = self.evaluate(trimesh.creation.box())["before"]
        self.assertIsNotNone(verdict(report, report, [0.92] + [1.0] * 7, False))
        self.assertIsNotNone(verdict(report, report, [0.95] * 8, False))
        for key, value in [
            ("supported", False),
            ("intersections", 1),
            ("thin", 0.6),
            ("components", 2),
        ]:
            self.assertIsNotNone(verdict(report, {**report, key: value}, [1.0] * 8, False))


if __name__ == "__main__":
    unittest.main()
