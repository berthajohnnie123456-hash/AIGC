"""Extract the actual boundary of the sampled sparse grid without another decoder."""

from pathlib import Path

import numpy as np
import trimesh


def publish(coords: np.ndarray, folder: Path, rotation: np.ndarray) -> None:
    cells = np.asarray(coords[:, 1:], dtype=np.int32)
    if not len(cells) or cells.min() < 0 or cells.max() >= 64:
        raise ValueError("Invalid structure coordinates")
    occupied = np.zeros((66,) * 3, bool)
    occupied[tuple((cells + 1).T)] = True
    sides = []
    for axis in range(3):
        a, b, c = np.roll(np.eye(3, dtype="i"), -axis, axis=0)
        for sign in (-1, 1):
            visible = cells[~occupied[tuple((cells + 1 + a * sign).T)]]
            corners = np.array([0 * b, b, b + c, c])
            if sign < 0:
                corners = corners[::-1]
            sides.append(visible[:, None, :] + corners[None, :, :] + a * int(sign > 0))
    quads = np.concatenate(sides)
    vertices, indices = np.unique(quads.reshape(-1, 3), axis=0, return_inverse=True)
    faces = indices.reshape(-1, 4)[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)
    points = vertices.astype("f") @ rotation
    center = (points.min(0) + points.max(0)) * 0.5
    center[1] = points[:, 1].min()
    model = trimesh.Trimesh(
        (points - center) * (2 / np.ptp(points, axis=0).max()), faces, process=False
    )
    model.export(folder / "structure.glb")
    (folder / "structure.ready").touch()
