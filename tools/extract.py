"""Read the actual neutral, corrected Hair Kit 3 head at render subdivision."""

from pathlib import Path
import bpy, numpy as np, sys, json

job = json.loads(Path("job.json").read_text())
sys.path.insert(0, job["palmlab"])
from surface_in import mark, attr, XYZ

head = bpy.context.scene.objects[job["actor"] + " | Identity"]
mesh = head.data
assert not head.parent and len(mesh.vertices) == 17821
assert head.modifiers[0].type == "SUBSURF" and head.modifiers[0].render_levels == 2
assert mesh.materials[8].name.startswith("Eye |")
assert (
    len(
        [
            k
            for k in mesh.shape_keys.key_blocks
            if k.name.startswith("XR |") and k.value == 0
        ]
    )
    == 68
)
assert all(abs(v - 1) < 1e-6 for v in head.scale)
F = np.array([f.vertices[:] for f in mesh.loop_triangles])
mi = np.array([f.material_index for f in mesh.loop_triangles])
P = XYZ(mesh)
me = mark(head)
V = XYZ(me)
H = attr(me, "Adapter.height")
q = np.empty(len(me.loops), "i")
me.loops.foreach_get("vertex_index", q)
assert len(V) == 283198 and len(q) == 4 * len(me.polygons)
np.savez("face.npz", V=V, H=H, Q=q.reshape(-1, 4), F=F, P=P, mi=mi)
print("Read neutral head", head.name, V.min(0), V.max(0))
