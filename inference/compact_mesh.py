"""Use only cells touching a negative SDF vertex instead of expanding 256³ cells."""

import torch
from trellis.representations.mesh.cube2mesh import (
    FlexiCubes,
    MeshExtractResult,
    SparseFeatures2Mesh,
)
from trellis.representations.mesh.utils_cube import cube_corners, get_defomed_verts


def indices(pos, side):
    return (pos[..., 0] * side + pos[..., 1]) * side + pos[..., 2]


def coordinates(ids, side):
    return torch.stack((ids // (side * side), ids // side % side, ids % side), dim=-1)


class CompactMesh(SparseFeatures2Mesh):
    def __init__(self, device="cuda", res=256, use_color=True):
        self.device, self.res, self.use_color = device, res, use_color
        self.sdf_bias = -1 / res
        self.mesh_extractor = FlexiCubes(device=device)
        self._calc_layout()

    def __call__(self, cubefeats, training=False):
        assert not training and self.use_color
        r = self.res
        coords, feats = cubefeats.coords[:, 1:].long(), cubefeats.feats.float()
        corners = cube_corners.to(coords)
        sdf = self.get_layout(feats, "sdf") + self.sdf_bias
        attrs = torch.cat(
            [sdf, self.get_layout(feats, "deform"), self.get_layout(feats, "color")], -1
        )
        weights = self.get_layout(feats, "weights")
        # Average all predictions that refer to the same lattice vertex.
        vids = indices(coords, r + 1)[:, None] + indices(corners, r + 1)
        ids, inverse = torch.unique(vids.flatten(), return_inverse=True)
        values = attrs.new_zeros((len(ids), attrs.shape[-1]))
        values.index_reduce_(0, inverse, attrs.flatten(0, 1), "mean", include_self=False)
        del attrs, vids, inverse
        negative = coordinates(ids[values[:, 0] < 0], r + 1)
        if not len(negative):
            raise ValueError("No occupied voxels")
        # Include adjacent unpredicted cells, as the dense version initializes missing SDF to +1.
        candidates = negative[:, None, :] - corners
        candidates = candidates[((candidates >= 0) & (candidates < r)).all(-1)]
        cells = torch.unique(indices(candidates, r))
        xyz = coordinates(cells, r)
        vertex_id = indices(xyz, r + 1)[:, None] + indices(corners, r + 1)
        vertices, cubes = torch.unique(vertex_id.flatten(), return_inverse=True)
        idx = torch.searchsorted(ids, vertices).clamp_max(len(ids) - 1)
        v = values[idx]
        missing = ids[idx] != vertices
        v[missing] = 0
        v[missing, 0] = 1
        keys, order = indices(coords, r).sort()
        lookup = torch.searchsorted(keys, cells).clamp_max(len(keys) - 1)
        w = weights[order[lookup]]
        w[keys[lookup] != cells] = 0
        pts = get_defomed_verts(coordinates(vertices, r + 1), v[:, 1:4], r)
        self.mesh_extractor.active_coords = xyz
        verts, faces, _, colors = self.mesh_extractor(
            voxelgrid_vertices=pts,
            scalar_field=v[:, 0],
            cube_idx=cubes.view(-1, 8),
            resolution=r,
            beta=w[:, :12],
            alpha=w[:, 12:20],
            gamma_f=w[:, 20],
            voxelgrid_colors=v[:, 4:],
        )
        return MeshExtractResult(vertices=verts, faces=faces, vertex_attrs=colors, res=r)
