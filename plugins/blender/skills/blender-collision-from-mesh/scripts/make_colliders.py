"""Make collision meshes for render meshes, named so the target engine's importer turns them into colliders.

Headless:
  blender -b model.blend --python make_colliders.py -- --engine unreal --shape convex --save

Live Blender (MCP / Text Editor):
  exec(open(r"/path/make_colliders.py").read()); print(make_colliders(engine="godot", shape="box", objects=["Crate"]))

Shapes:
  box     axis-aligned box in the mesh's local space (8 vertices)
  convex  one convex hull, reduced to at most --max-verts vertices
  parts   one convex hull per loose part (or per vertex group with --parts-by groups)

Names:
  unreal, unity  UBX_<Mesh>_00 (box), UCX_<Mesh>_00, _01 ... (convex, parts)
                 Unity needs assets/CollisionImportPostprocessor.cs in the project.
  godot          <Mesh>-convcolonly, or <Mesh>_00-convcolonly ... for parts

Colliders are parented to their mesh with no offset, shown as wireframe and hidden from
renders. The render meshes are not changed. Prints a JSON report between
COLLIDERS_JSON_BEGIN and COLLIDERS_JSON_END.
"""
from __future__ import annotations

import json
import re
import sys

import bmesh
import bpy
from mathutils import Vector

ENGINES = ("unreal", "unity", "godot")
SHAPES = ("box", "convex", "parts")
DEFAULT_MAX_VERTS = 64
# A hull with V vertices has at most 2V-4 triangles. PhysX (Unreal, Unity) caps convex
# meshes at 255 polygons and Unity at 255 triangles, so 128 vertices is the ceiling.
HARD_MAX_VERTS = 128
MIN_THICKNESS = 0.01  # a box collider for a flat mesh gets at least 1 cm

# Names any of the engines treats as collision, so they are never given colliders themselves.
COLLIDER_NAME_RE = re.compile(r"^(UCX|UBX|USP|UCP|MCDCX)_|[-_$](conv)?col(only)?$", re.IGNORECASE)
UNREAL_SAFE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def is_collider_name(name: str) -> bool:
    return bool(COLLIDER_NAME_RE.search(name))


def collider_names(engine: str, shape: str, base: str, count: int) -> list[str]:
    if engine == "godot":
        if shape == "parts":
            return [f"{base}_{i:02d}-convcolonly" for i in range(count)]
        return [f"{base}-convcolonly"]
    prefix = "UBX" if shape == "box" else "UCX"
    return [f"{prefix}_{base}_{i:02d}" for i in range(count)]


def existing_colliders(engine: str, base: str) -> list:
    """Objects already named as colliders for this mesh, in any shape."""
    if engine == "godot":
        pat = re.compile(rf"^{re.escape(base)}(_\d+)?[-_$](conv)?col(only)?$", re.IGNORECASE)
    else:
        pat = re.compile(rf"^(UCX|UBX|USP|UCP)_{re.escape(base)}(_\d+)?$")
    return [o for o in bpy.data.objects if pat.match(o.name)]


# ---------------------------------------------------------------- geometry

def _mesh_points(obj, depsgraph) -> tuple[list, list, dict]:
    """Local-space vertex positions of the evaluated mesh (modifiers applied), its edges,
    and {vertex group name: [vertex indices]}."""
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        pts = [v.co.copy() for v in me.vertices]
        edges = [tuple(e.vertices) for e in me.edges]
        names = {g.index: g.name for g in obj.vertex_groups}
        groups: dict = {}
        for v in me.vertices:
            for g in v.groups:
                if g.weight > 0 and g.group in names:
                    groups.setdefault(names[g.group], []).append(v.index)
    finally:
        ev.to_mesh_clear()
    return pts, edges, groups


def _dedupe(points: list) -> list:
    seen = {}
    for p in points:
        seen.setdefault((round(p.x, 5), round(p.y, 5), round(p.z, 5)), p)
    return list(seen.values())


def _diagonal(points: list) -> float:
    lo = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    hi = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return (hi - lo).length


def _hull_bmesh(points: list):
    """Convex hull of the points as a BMesh, or None when they have no volume."""
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    try:
        res = bmesh.ops.convex_hull(bm, input=bm.verts[:], use_existing_faces=False)
    except (RuntimeError, ValueError):
        bm.free()
        return None
    junk = [g for g in list(res["geom_interior"]) + list(res["geom_unused"]) if isinstance(g, bmesh.types.BMVert)]
    if junk:
        bmesh.ops.delete(bm, geom=list(set(junk)), context="VERTS")
    if len(bm.verts) < 4 or len(bm.faces) < 4 or _volume(bm) <= 1e-12:
        bm.free()
        return None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    return bm


def _volume(bm) -> float:
    bm2 = bm.copy()
    bmesh.ops.triangulate(bm2, faces=bm2.faces[:])
    vol = abs(sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) for f in bm2.faces)) / 6.0
    bm2.free()
    return vol


def _farthest_point_sample(points: list, k: int) -> list:
    """k points spread over the set: start with the one farthest from the centre, then keep
    adding the point farthest from those chosen. Deterministic."""
    centre = sum(points, Vector()) / len(points)
    first = max(range(len(points)), key=lambda i: (points[i] - centre).length_squared)
    chosen = [first]
    dist = [(p - points[first]).length_squared for p in points]
    while len(chosen) < k:
        nxt = max(range(len(points)), key=dist.__getitem__)
        if dist[nxt] <= 0:
            break
        chosen.append(nxt)
        q = points[nxt]
        dist = [min(d, (p - q).length_squared) for d, p in zip(dist, points)]
    return [points[i] for i in chosen]


def convex_hull(points: list, max_verts: int) -> tuple:
    """(bmesh, vertices before reduction) or (None, 0) when the points have no volume."""
    points = _dedupe(points)
    if len(points) < 4:
        return None, 0
    bm = _hull_bmesh(points)
    if bm is None:
        return None, 0
    full = len(bm.verts)
    if full > max_verts:
        hull_pts = [v.co.copy() for v in bm.verts]
        bm.free()
        bm = _hull_bmesh(_farthest_point_sample(hull_pts, max_verts))
        if bm is None:
            return None, 0
    return bm, full


def box(points: list) -> tuple:
    """Axis-aligned box around the points as a BMesh, and whether a flat side was padded."""
    lo = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    hi = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    size = hi - lo
    padded = False
    for i in range(3):
        if size[i] < MIN_THICKNESS:
            size[i] = MIN_THICKNESS
            padded = True
    centre = (lo + hi) / 2
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((centre.x + v.co.x * size.x, centre.y + v.co.y * size.y, centre.z + v.co.z * size.z))
    bm.normal_update()
    return bm, padded


def is_convex(bm) -> bool:
    """True when no vertex lies in front of any face plane (closed, outward-facing hull)."""
    if not bm.verts:
        return False
    eps = 1e-4 * max(_diagonal([v.co for v in bm.verts]), 1e-6)
    for f in bm.faces:
        n, c = f.normal, f.verts[0].co
        if n.length_squared == 0:
            return False
        for v in bm.verts:
            if (v.co - c).dot(n) > eps:
                return False
    return True


def loose_parts(n_points: int, edges: list) -> list:
    """Vertex index lists, one per connected piece of the mesh."""
    parent = list(range(n_points))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    parts: dict = {}
    for i in range(n_points):
        parts.setdefault(find(i), []).append(i)
    return sorted(parts.values(), key=lambda idx: min(idx))


# ---------------------------------------------------------------- objects

def _link_collider(name: str, bm, src):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    ob = bpy.data.objects.new(name, me)
    cols = src.users_collection or [bpy.context.scene.collection]
    for col in cols:
        col.objects.link(ob)
    ob.parent = src
    ob.matrix_parent_inverse.identity()
    ob.display_type = "WIRE"
    ob.hide_render = True
    return ob


def _remove(objs: list) -> None:
    for o in objs:
        me = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def _targets(objects, selected: bool, errors: list) -> list:
    if objects:
        found = []
        for name in objects:
            o = bpy.data.objects.get(name)
            if o is None:
                errors.append(f"no object named {name!r}")
            else:
                found.append(o)
        return found
    if selected:
        return list(bpy.context.selected_objects)
    scene = bpy.context.scene
    return [o for o in scene.objects if o.type == "MESH" and not is_collider_name(o.name)]


def make_colliders(engine: str, shape: str = "convex", objects=None, selected: bool = False,
                   max_verts: int = DEFAULT_MAX_VERTS, parts_by: str = "loose", replace: bool = False) -> dict:
    engine, shape = engine.lower(), shape.lower()
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {list(ENGINES)}")
    if shape not in SHAPES:
        raise ValueError(f"shape must be one of {list(SHAPES)}")
    if parts_by not in ("loose", "groups"):
        raise ValueError("parts_by must be 'loose' or 'groups'")
    if not 4 <= max_verts <= HARD_MAX_VERTS:
        raise ValueError(f"max_verts must be between 4 and {HARD_MAX_VERTS}")

    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    errors: list = []
    warnings: list = []
    created: list = []
    skipped: list = []
    targets = _targets(objects, selected, errors)
    depsgraph = bpy.context.evaluated_depsgraph_get()

    for src in targets:
        if src.type != "MESH":
            skipped.append({"object": src.name, "reason": f"{src.type.lower()}, not a mesh"})
            continue
        if is_collider_name(src.name):
            skipped.append({"object": src.name, "reason": "already a collider by its name"})
            continue
        base = src.name
        if engine in ("unreal", "unity") and not UNREAL_SAFE_RE.match(base):
            warnings.append(f"{base!r}: use only letters, digits and _ in mesh names; the FBX importer "
                            f"changes other characters and the UCX_/UBX_ names then no longer match")
        if engine == "godot" and "." in base:
            warnings.append(f"{base!r}: Blender's .001 suffixes end up in Godot node names; rename the mesh")

        old = existing_colliders(engine, base)
        if old and not replace:
            skipped.append({"object": base, "reason": "already has colliders "
                            f"({', '.join(sorted(o.name for o in old))}); pass replace=True / --replace"})
            continue

        pts, edges, groups = _mesh_points(src, depsgraph)
        if len(pts) == 0:
            skipped.append({"object": base, "reason": "mesh has no vertices"})
            continue

        pieces: list = []  # (bmesh, info)
        if shape == "box":
            bm, padded = box(pts)
            if padded:
                warnings.append(f"{base!r} is flat; its box was given {MIN_THICKNESS} m of thickness")
            pieces.append((bm, {}))
        else:
            if shape == "parts":
                if parts_by == "groups":
                    if not groups:
                        skipped.append({"object": base, "reason": "no vertex groups; use parts_by='loose'"})
                        continue
                    sets = [(name, idx) for name, idx in sorted(groups.items())]
                else:
                    sets = [(f"part {i}", idx) for i, idx in enumerate(loose_parts(len(pts), edges))]
            else:
                sets = [("mesh", list(range(len(pts))))]
            for label, idx in sets:
                bm, full = convex_hull([pts[i] for i in idx], max_verts)
                if bm is None:
                    warnings.append(f"{base!r} {label}: flat or too small for a convex hull, skipped")
                    continue
                info = {"reduced_from_verts": full} if full > len(bm.verts) else {}
                if shape == "parts":
                    info["part"] = label
                pieces.append((bm, info))
            if shape == "parts" and len(sets) == 1 and pieces:
                warnings.append(f"{base!r} has one part only; the result is the same as shape='convex'")
            if not pieces:
                skipped.append({"object": base, "reason": "no part has volume; try shape='box'"})
                continue

        names = collider_names(engine, shape, base, len(pieces))
        old_names = {o.name for o in old}
        clash = [n for n in names if n in bpy.data.objects and n not in old_names]
        if clash:
            for bm, _ in pieces:
                bm.free()
            skipped.append({"object": base, "reason": f"name already taken by another object: {', '.join(clash)}"})
            continue
        _remove(old)

        for name, (bm, info) in zip(names, pieces):
            tris = sum(len(f.verts) - 2 for f in bm.faces)
            entry = {"name": name, "source": base, "shape": shape, "verts": len(bm.verts), "tris": tris,
                     "convex": is_convex(bm), **info}
            _link_collider(name, bm, src)
            bm.free()
            created.append(entry)

    if not targets and not errors:
        errors.append("no mesh objects to make colliders for")
    return {
        "ok": not errors,
        "engine": engine,
        "shape": shape,
        "created": created,
        "skipped": skipped,
        "warnings": warnings,
        "errors": errors,
        "blender": bpy.app.version_string,
    }


def _main(argv):
    import argparse

    args = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(prog="make_colliders.py")
    ap.add_argument("--engine", required=True, choices=ENGINES)
    ap.add_argument("--shape", default="convex", choices=SHAPES)
    ap.add_argument("--objects", nargs="+", metavar="NAME", help="mesh objects (default: every mesh in the scene)")
    ap.add_argument("--selected", action="store_true", help="the selection saved in the file")
    ap.add_argument("--max-verts", type=int, default=DEFAULT_MAX_VERTS)
    ap.add_argument("--parts-by", default="loose", choices=("loose", "groups"))
    ap.add_argument("--replace", action="store_true", help="replace colliders the meshes already have")
    save = ap.add_mutually_exclusive_group()
    save.add_argument("--save", action="store_true", help="save the .blend in place")
    save.add_argument("--save-as", metavar="PATH")
    ap.add_argument("--json", metavar="PATH", help="also write the report to this file")
    ns = ap.parse_args(args)

    rep = make_colliders(ns.engine, ns.shape, ns.objects, ns.selected, ns.max_verts, ns.parts_by, ns.replace)
    if rep["ok"] and rep["created"]:
        if ns.save:
            bpy.ops.wm.save_mainfile()
        elif ns.save_as:
            bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(ns.save_as))
        elif bpy.app.background:
            rep["warnings"].append("not saved: pass --save or --save-as, or export in the same run")
    text = json.dumps(rep, indent=1)
    if ns.json:
        with open(ns.json, "w", encoding="utf-8") as fh:
            fh.write(text)
    print("COLLIDERS_JSON_BEGIN")
    print(text)
    print("COLLIDERS_JSON_END")
    if not rep["ok"]:
        sys.exit(1)


if __name__ == "__main__" and "--" in sys.argv:
    _main(sys.argv)
