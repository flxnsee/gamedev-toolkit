"""Builds a .blend with props for the collider smoke test.
blender -b --factory-startup --python make_collider_scene.py -- out.blend
"""
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)

# A bevelled crate: the bevel modifier adds vertices the colliders must take into account.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5))
crate = bpy.context.object
crate.name = "SM_Crate"
crate.modifiers.new("Bevel", "BEVEL").width = 0.05

# A table from five loose pieces (top + four legs), concave as a whole.
bpy.ops.mesh.primitive_cube_add(size=1, location=(3, 0, 0))
table = bpy.context.object
table.name = "SM_Table"
me = table.data
top = [(-1, -0.6, 0.9), (1, -0.6, 0.9), (1, 0.6, 0.9), (-1, 0.6, 0.9),
       (-1, -0.6, 1.0), (1, -0.6, 1.0), (1, 0.6, 1.0), (-1, 0.6, 1.0)]
pieces = [top]
for x, y in ((-0.9, -0.5), (0.9, -0.5), (0.9, 0.5), (-0.9, 0.5)):
    pieces.append([(x - 0.05, y - 0.05, 0), (x + 0.05, y - 0.05, 0), (x + 0.05, y + 0.05, 0), (x - 0.05, y + 0.05, 0),
                   (x - 0.05, y - 0.05, 0.9), (x + 0.05, y - 0.05, 0.9), (x + 0.05, y + 0.05, 0.9), (x - 0.05, y + 0.05, 0.9)])
verts, faces = [], []
quads = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
for p in pieces:
    base = len(verts)
    verts += p
    faces += [tuple(base + i for i in q) for q in quads]
me.clear_geometry()
me.from_pydata(verts, [], faces)
me.update()
# Vertex groups for parts_by="groups": the top and one leg. The other legs are in no group,
# so they get no collider.
table.vertex_groups.new(name="top").add(list(range(8)), 1.0, "REPLACE")
table.vertex_groups.new(name="leg_0").add(list(range(8, 16)), 1.0, "REPLACE")

# A dense rock: its hull has far more than 64 vertices before reduction.
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1, location=(-3, 0, 1))
rock = bpy.context.object
rock.name = "SM_Rock"
rock.scale = (1.4, 1.0, 0.8)

# A flat floor tile: no volume for a hull, a box gets padded.
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 3, 0))
bpy.context.object.name = "SM_Floor"

# A name Unreal's FBX importer rewrites.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -3, 0.5))
bpy.context.object.name = "Barrel.001"

bpy.ops.object.empty_add(location=(0, 0, 3))
bpy.context.object.name = "Marker"

bpy.ops.wm.save_as_mainfile(filepath=out)
