import sys

import numpy as np
import trimesh
from pymeshfix import _meshfix
from repair import OUT
from scipy.sparse import coo_matrix


def smooth(s: str):
    folder = OUT / s / "r3"
    m = trimesh.load(folder / "shape.glb", force="mesh", process=False)
    v, f = m.vertices.copy(), m.faces.copy()
    a = f.ravel()
    b = np.roll(f, -1, axis=1).ravel()
    A = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(v), len(v))).tocsr()
    A += A.T
    deg = A.sum(axis=1).A
    for i in range(10):
        t = _meshfix.PyTMesh(False)
        t.load_array(v.astype("f").astype("d"), f.astype("i"))
        p, g = t.return_arrays()
        hit = t.select_intersecting_triangles()
        assert np.array_equal(p, v.astype("f"))
        bad = trimesh.triangles.area(p[f]) < 1e-11
        print(s, i, len(hit), sum(bad), abs(v - m.vertices).max(), flush=True)
        if len(hit) + sum(bad) == 0:
            np.save(folder / "relaxed.npy", v)
            return
        touched = np.unique(np.r_[g[hit], f[bad]])
        if i == 0:
            touched = np.union1d(touched, np.unique(f[m.area_faces < 1e-8]))
        for _ in range(3):
            disp = (A[touched] @ v) / deg[touched] - v[touched]
            v[touched] += (
                0.56
                * disp
                * np.minimum(1, 0.004 / (np.linalg.norm(disp, axis=1, keepdims=True) + 1e-9))
            )
    raise ValueError("Local correction did not converge")


if __name__ == "__main__":
    smooth(sys.argv[1])
