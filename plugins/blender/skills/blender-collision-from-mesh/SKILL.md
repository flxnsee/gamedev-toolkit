---
name: blender-collision-from-mesh
description: Makes collision meshes in Blender for game models - a box, a convex hull, or one hull per part - and names them so the engine turns them into colliders on import (UCX_/UBX_ for Unreal and Unity, -convcolonly for Godot). Use when the user wants collision, colliders, physics shapes or a "simple collision" for a Blender model, when an imported model has no collision or uses a slow per-polygon mesh collider, when UCX_ collision is ignored on import, or when collision meshes show up as visible geometry in the engine.
license: MIT
compatibility: Requires Blender 4.2+ (tested on 5.2 and 5.3). Uses only bpy and bmesh. Unity also needs the included editor script.
metadata:
  author: gamedev-toolkit
  version: "0.1.0"
---

# Blender collision from mesh

`${CLAUDE_SKILL_DIR}` is this skill's folder, where its scripts are. Run the commands from the
project folder as shown, without searching for the script. If the variable was not filled
in, use the base directory shown when the skill loaded.

## Workflow

1. **Pick the shape** for each mesh (table below). Ask if it isn't clear from the model.
2. **Run [scripts/make_colliders.py](scripts/make_colliders.py)** for the target engine.
3. **Check the JSON report**: `created` (name, vertex and triangle counts, `convex`),
   `skipped` with the reason, and `warnings`. Mention every warning.
4. **Export** with the `blender-export-to-engine` skill if it is available. Colliders are
   children of their mesh: with `--selected`, select them too.
5. **Unity only**: copy [assets/CollisionImportPostprocessor.cs](assets/CollisionImportPostprocessor.cs)
   into an `Editor` folder of the Unity project once, then reimport the models.

```bash
blender -b model.blend --python "${CLAUDE_SKILL_DIR}/scripts/make_colliders.py" -- --engine unreal --shape convex --save
blender -b model.blend --python "${CLAUDE_SKILL_DIR}/scripts/make_colliders.py" -- --engine godot --shape parts --objects SM_Table --save
```

Options after `--`: `--engine unreal|unity|godot` (required), `--shape box|convex|parts`
(default `convex`), `--objects NAME ...` or `--selected` (default: every mesh in the scene),
`--max-verts N` per hull (default 64, at most 128), `--parts-by loose|groups`, `--replace`,
`--save` or `--save-as PATH`, `--json out.json`. Headless runs change nothing on disk
without `--save` or `--save-as`. Parse the output between `COLLIDERS_JSON_BEGIN` and
`COLLIDERS_JSON_END`.

Live Blender (MCP `execute_blender_code` or Text Editor):

```python
exec(open(r"${CLAUDE_SKILL_DIR}/scripts/make_colliders.py").read())
print(make_colliders(engine="unreal", shape="parts", objects=["SM_Table"]))
```

The render meshes are not changed. Colliders are built from the evaluated mesh (modifiers
applied), parented to it with no offset, drawn as wireframe and hidden from renders.

## Shapes

| `shape` | Result | Use for |
| --- | --- | --- |
| `box` | Axis-aligned box in the mesh's local space | Crates, walls, doors, anything box-like. Cheapest. Flat meshes get 1 cm of thickness |
| `convex` | One convex hull, at most `max_verts` vertices | Rocks, barrels, rounded props. Fills in every hollow: a cup or arch becomes solid |
| `parts` | One hull per loose part, or per vertex group with `--parts-by groups` | Concave props: tables, chairs, arches, shelves |

For `parts --parts-by groups`, put each convex piece in its own vertex group. Vertices in no
group get no collider. Convex hulls are reduced by keeping the vertices spread furthest apart,
so a reduced hull sits slightly inside the mesh, never outside it.

## Names per engine

| Engine | Box | Convex / parts | How the engine uses them |
| --- | --- | --- | --- |
| `unreal` | `UBX_<Mesh>_00` | `UCX_<Mesh>_00`, `_01` … | FBX import builds the static mesh's simple collision from them and drops them from the render mesh |
| `unity` | `UBX_<Mesh>_00` | `UCX_<Mesh>_00`, `_01` … | The editor script adds a `BoxCollider` or a convex `MeshCollider` and removes the renderer |
| `godot` | `<Mesh>-convcolonly` | `<Mesh>-convcolonly`, `<Mesh>_00-convcolonly` … | glTF import makes each a `StaticBody3D` with a `CollisionShape3D` |

Rules the script checks or warns about:
- **Unreal and Unity**: the part after `UCX_` must be the mesh's exact object name. Names with
  characters other than letters, digits and `_` (such as Blender's `.001`) are changed by
  the FBX importer and then no longer match: rename the mesh first.
- **Godot**: `-convcolonly` makes static bodies. For a `RigidBody3D` or `CharacterBody3D`, set
  the body type in the Advanced Import Settings or add the shapes in the scene instead.
- A mesh that already has colliders is skipped. `--replace` removes them and makes new ones.
- Hulls stay under PhysX's limits (255 polygons; Unity: 255 triangles), which is why
  `--max-verts` stops at 128.
