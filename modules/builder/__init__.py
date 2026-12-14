"""Procedural, input-independent demo asset. No inference or external calls."""

from math import cos, pi, sin
from pathlib import Path

import numpy as np
import trimesh as tm
from PIL import Image, ImageDraw

from agent.state import Analysis


def rounded(w, h, d, r):
    # Rounded rectangle with small bevels at the front and back rims.
    rings = []
    b = min(r * 0.65, d * 0.42, 0.045)
    for side in (-1, 1):
        for t in np.linspace(0, pi / 2, 5):
            theta = pi / 2 - t if side < 0 else t
            radius = r - b * (1 - cos(theta))
            z = side * (d / 2 - b + b * sin(theta))
            ring = []
            for i, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
                for angle in np.linspace(i * pi / 2, (i + 1) * pi / 2, 9):
                    ring.append(
                        [
                            sx * (w / 2 - r) + radius * cos(angle),
                            sy * (h / 2 - r) + radius * sin(angle),
                            z,
                        ]
                    )
            rings.append(ring)
    n = len(rings[0])
    faces = []
    for k in range(len(rings) - 1):
        for i in range(n):
            a = k * n + i
            c = k * n + (i + 1) % n
            faces.extend([[a, c, a + n], [a + n, c, c + n]])
    last = (len(rings) - 1) * n
    for j in range(1, n - 1):
        faces.extend([[0, j + 1, j], [last, last + j, last + j + 1]])
    return tm.Trimesh(np.vstack(rings), faces, process=False)


def camera(scale: float = 1.0):
    scene = tm.Scene()
    ink, grey, orange, silver, ivory = "20232b", "393e49", "ff6427", "bbc0c4", "fff3d8"

    def add(mesh, pos, color):
        mesh.apply_translation(pos)
        # Angle-weighted normals without a sparse matrix dependency.
        normals = np.zeros_like(mesh.vertices)
        for corner in range(3):
            np.add.at(
                normals,
                mesh.faces[:, corner],
                mesh.face_normals * mesh.face_angles[:, corner, None],
            )
        mesh.vertex_normals = tm.util.unitize(normals)
        mesh.visual = tm.visual.TextureVisuals(
            material=tm.visual.material.PBRMaterial(
                baseColorFactor=[*bytes.fromhex(color), 255],
                metallicFactor=0.33 if color == silver else 0.06,
                roughnessFactor=0.24 if color in (ink, silver) else 0.5,
            )
        )
        scene.add_geometry(mesh, geom_name=f"part_{len(scene.geometry)}")

    def box(pos, dims, color, r=0.035):
        add(rounded(*dims, r), pos, color)

    def disc(pos, r, d, color, up=False):
        mesh = tm.creation.cylinder(radius=r, height=d, sections=80)
        if up:
            mesh.apply_transform(tm.transformations.rotation_matrix(-pi / 2, [1, 0, 0]))
        add(mesh, pos, color)

    box((0, 0.62, 0), (2, 1.24, 0.56), orange, 0.165)
    box((0, 0.62, -0.248), (1.99, 1.23, 0.12), ink, 0.16)
    box((0, 0.64, -0.315), (1.37, 0.86, 0.045), grey, 0.08)
    box((0, 0.64, -0.343), (1.28, 0.76, 0.025), "22364a", 0.05)
    box((-0.804, 0.51, 0.29), (0.27, 0.84, 0.155), ink, 0.118)
    for i in range(6):
        box((-0.88 + i * 0.03, 0.51, 0.368), (0.012, 0.65, 0.012), grey, 0.005)
    for y, r, d, c in [
        (1.255, 0.17, 0.05, ink),
        (1.3, 0.139, 0.054, silver),
        (1.335, 0.114, 0.034, orange),
    ]:
        disc((-0.68, y, 0), r, d, c, True)
    disc((0.59, 1.27, 0), 0.177, 0.084, ink, True)
    disc((0.59, 1.318, 0), 0.145, 0.02, grey, True)
    for t in np.linspace(0, 2 * pi, 36, endpoint=False):
        disc((0.59 + 0.175 * cos(t), 1.27, 0.175 * sin(t)), 0.009, 0.063, grey, True)
    box((0.705, 0.989, 0.29), (0.394, 0.26, 0.08), ink, 0.067)
    box((0.705, 0.989, 0.338), (0.328, 0.193, 0.03), ivory, 0.043)
    for i in range(9):
        box((0.58 + i * 0.031, 0.989, 0.358), (0.012, 0.151, 0.012), "e0c6a2", 0.006)
    box((-0.395, 1.043, 0.293), (0.297, 0.153, 0.074), ink, 0.047)
    box((-0.395, 1.043, 0.336), (0.222, 0.094, 0.02), "38495b", 0.033)
    disc((-0.129, 1.048, 0.303), 0.047, 0.054, ivory)
    for i, c in enumerate([ivory, "ffb83c", "d53823"]):
        box((0.675 + i * 0.057, 0.35, 0.286), (0.047, 0.158, 0.022), c, 0.016)
    # Lens, focus ring, concentric glass elements and reflected highlights.
    for r, z, d, c in [
        (0.524, 0.31, 0.075, ink),
        (0.501, 0.361, 0.043, silver),
        (0.484, 0.404, 0.054, ink),
        (0.463, 0.49, 0.14, grey),
        (0.47, 0.571, 0.041, ink),
        (0.425, 0.596, 0.021, silver),
        (0.404, 0.613, 0.022, ink),
        (0.351, 0.626, 0.019, grey),
        (0.326, 0.64, 0.02, ink),
        (0.278, 0.653, 0.016, "414652"),
        (0.252, 0.664, 0.014, "182235"),
        (0.207, 0.672, 0.013, "273952"),
        (0.157, 0.681, 0.012, "101526"),
        (0.102, 0.689, 0.009, "080d17"),
    ]:
        disc((0.075, 0.56, z), r * scale, d, c)
    for t in np.linspace(0, 2 * pi, 84, endpoint=False):
        x, y = np.cos(t), np.sin(t)
        add(
            tm.creation.cylinder(radius=0.009 * scale, height=0.115, sections=8),
            (0.075 + 0.464 * x * scale, 0.56 + 0.464 * y * scale, 0.489),
            ink,
        )
    disc((0.075 - 0.091 * scale, 0.56 + 0.098 * scale, 0.697), 0.045 * scale, 0.006, "96bbd1")
    disc((0.075 + 0.084 * scale, 0.56 - 0.09 * scale, 0.697), 0.022 * scale, 0.006, "52789c")
    return scene


def build(image: Path, analysis: Analysis, path: Path, scale: float) -> None:
    camera(scale).export(path, file_type="glb", include_normals=True)


def fixture(path: Path) -> None:
    """Rasterize the sample geometry to supply a deterministic PNG input."""
    scene = camera()
    img = Image.new("RGB", (960, 640), "#f3e9df")
    draw = ImageDraw.Draw(img)
    draw.ellipse((112, 489, 870, 582), fill="#d9cabe")
    polys = []
    for mesh in scene.geometry.values():
        mesh.apply_translation([0, -0.67, 0])
        points = mesh.vertices[:, :2] * [320, -320] + [480, 310]
        normals = mesh.face_normals
        visible = normals[:, 2] > 0
        colors = np.clip(
            (0.78 + 0.25 * (normals @ [-0.45, 0.64, 0.65]))[:, None]
            * mesh.visual.material.baseColorFactor[:3],
            0,
            255,
        ).astype(int)
        for z, tri, rgb in zip(
            mesh.triangles_center[visible, 2],
            points[mesh.faces[visible]],
            colors[visible],
            strict=True,
        ):
            polys.append((z, tri.reshape(-1).tolist(), tuple(rgb.tolist())))
    for _, tri, rgb in sorted(polys, key=lambda x: x[0]):
        draw.polygon(tri, fill=rgb)
    img.save(path)
