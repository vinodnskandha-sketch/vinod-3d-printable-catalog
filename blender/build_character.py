"""Headless Blender 5.3.1 builder for micro-detailed 3D-printable characters.

Usage:
    /Applications/Blender.app/Contents/MacOS/Blender --background \
        --python blender/build_character.py -- \
        --spec /path/to/spec.json --outdir /path/to/output_dir
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    parser.add_argument("--outdir", required=True)
    return parser.parse_args(argv)


def hex_to_rgba(hex_color: str, alpha: float = 1.0):
    h = hex_color.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    # sRGB to linear approximation for Cycles/EEVEE
    def to_lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (to_lin(r), to_lin(g), to_lin(b), alpha)


def make_material(name: str, hex_color: str, roughness: float = 0.42, metallic: float = 0.15, subsurface: float = 0.0):
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = hex_to_rgba(hex_color)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if subsurface > 0 and "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = subsurface
            if "Subsurface Scale" in bsdf.inputs:
                bsdf.inputs["Subsurface Scale"].default_value = 0.03
    return mat


def make_temple_material(name: str, base_hex: str, cavity_hex: str = "#1C140C", roughness: float = 0.34, metallic: float = 0.62):
    """Museum-grade Chola bronze / carved temple stone shader with real Cycles Ambient Occlusion cavity patina."""
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.inputs["Distance"].default_value = 0.35
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = hex_to_rgba(cavity_hex)
        ramp.color_ramp.elements[1].position = 0.85
        ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)
        nt.links.new(ao.outputs["AO"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
    return mat


def _finalize_bmesh_obj(name, bm, mat, smooth=True, location=(0, 0, 0), rotation=(0, 0, 0)):
    """Create a watertight manifold Blender object from a bmesh with consistent outward normals."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    bpy.context.collection.objects.link(obj)
    if rotation != (0, 0, 0):
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    assign_mat(obj, mat)
    set_smooth(obj, smooth)
    return obj


def _add_swept_tube(name, points, radii, mat, segments=14, cap_ends=True, smooth=True):
    """Build a continuous smooth closed watertight tube along arbitrary 3D points using parallel transport frames."""
    pts = [Vector(p) for p in points]
    rads = [float(r) for r in radii]
    # Remove near-duplicate consecutive points to prevent degenerate tangents
    clean_pts = [pts[0]]
    clean_rads = [rads[0]]
    for p, r in zip(pts[1:], rads[1:]):
        if (p - clean_pts[-1]).length > 1e-4:
            clean_pts.append(p)
            clean_rads.append(r)
    pts, rads = clean_pts, clean_rads
    if len(pts) < 2:
        return add_sphere(name, tuple(pts[0]), max(rads[0], 0.01), mat, segments=segments, rings=8)

    tangents = []
    for i in range(len(pts)):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[i] - pts[i - 1]).normalized()
            t2 = (pts[i + 1] - pts[i]).normalized()
            s = t1 + t2
            t = s.normalized() if s.length > 1e-4 else t1
        tangents.append(t)

    # Initial perpendicular frame
    up = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.92 else Vector((1, 0, 0))
    normal = tangents[0].cross(up).normalized()

    bm = bmesh.new()
    rings = []
    for i, (p, r, t) in enumerate(zip(pts, rads, tangents)):
        if i > 0:
            prev_t = tangents[i - 1]
            axis = prev_t.cross(t)
            if axis.length > 1e-5:
                ang = math.acos(max(-1.0, min(1.0, prev_t.dot(t))))
                rot_m = Matrix.Rotation(ang, 3, axis.normalized())
                normal = (rot_m @ normal).normalized()
            # Re-orthogonalize against tangent
            normal = (normal - t * normal.dot(t))
            if normal.length < 1e-5:
                up2 = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
                normal = t.cross(up2).normalized()
            else:
                normal.normalize()
        binorm = t.cross(normal).normalized()
        ring = []
        rr = max(r, 1e-3)
        for s_i in range(segments):
            ang = (2.0 * math.pi * s_i) / segments
            offset = (normal * math.cos(ang) + binorm * math.sin(ang)) * rr
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s_i in range(segments):
            sn = (s_i + 1) % segments
            bm.faces.new((r0[s_i], r0[sn], r1[sn], r1[s_i]))

    if cap_ends:
        c0 = bm.verts.new(pts[0])
        c1 = bm.verts.new(pts[-1])
        for s_i in range(segments):
            sn = (s_i + 1) % segments
            bm.faces.new((rings[0][sn], rings[0][s_i], c0))
            bm.faces.new((rings[-1][s_i], rings[-1][sn], c1))

    return _finalize_bmesh_obj(name, bm, mat, smooth=smooth)


def _add_limb_segment(name, p0, p1, r0, r1, mat, segments=16):
    """Build a smoothly capped tapered anatomical limb or mechanical strut connecting exact 3D endpoints p0 -> p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-4:
        return add_sphere(name, p0, max(r0, r1, 0.01), mat, segments=segments, rings=10)
    direction = diff.normalized()
    pts = [
        v0 - direction * (r0 * 0.48),
        v0 - direction * (r0 * 0.16),
        v0,
        v0.lerp(v1, 0.33),
        v0.lerp(v1, 0.67),
        v1,
        v1 + direction * (r1 * 0.16),
        v1 + direction * (r1 * 0.48),
    ]
    rads = [
        r0 * 0.55,
        r0 * 0.92,
        r0,
        r0 * 0.67 + r1 * 0.33,
        r0 * 0.33 + r1 * 0.67,
        r1,
        r1 * 0.92,
        r1 * 0.55,
    ]
    return _add_swept_tube(name, pts, rads, mat, segments=segments, cap_ends=True, smooth=True)


def _add_lathe_profile(name, profile_rz, mat, segments=32, location=(0, 0, 0), rotation=(0, 0, 0), smooth=True):
    """Build a closed watertight lathed/turned solid from [(r, z), ...] points. Handles r=0 apexes with zero degenerate quads."""
    bm = bmesh.new()
    rings = []
    # Ensure bottom & top are closed cleanly
    prof = [(max(0.0, float(r)), float(z)) for r, z in profile_rz]
    if prof[0][0] > 1e-4:
        prof.insert(0, (0.0, prof[0][1]))
    if prof[-1][0] > 1e-4:
        prof.append((0.0, prof[-1][1]))

    for r, z in prof:
        if r <= 1e-4:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for s_i in range(segments):
                ang = (2.0 * math.pi * s_i) / segments
                ring.append(bm.verts.new((math.cos(ang) * r, math.sin(ang) * r, z)))
            rings.append(ring)

    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for s_i in range(segments):
                sn = (s_i + 1) % segments
                bm.faces.new((a[0], b[sn], b[s_i]))
        elif len(b) == 1:
            for s_i in range(segments):
                sn = (s_i + 1) % segments
                bm.faces.new((a[s_i], a[sn], b[0]))
        else:
            for s_i in range(segments):
                sn = (s_i + 1) % segments
                bm.faces.new((a[s_i], a[sn], b[sn], b[s_i]))

    return _finalize_bmesh_obj(name, bm, mat, smooth=smooth, location=location, rotation=rotation)


def _add_faceted_crystal(name, base_pos, direction, length, radius, mat, sides=6, tip_ratio=0.30, base_taper=0.92):
    """Build a crisp flat-shaded faceted crystal spire emerging from base_pos along direction."""
    d = Vector(direction).normalized()
    up = Vector((0, 0, 1)) if abs(d.z) < 0.92 else Vector((1, 0, 0))
    u = d.cross(up).normalized()
    v = d.cross(u).normalized()
    b0 = Vector(base_pos)
    shaft_len = length * (1.0 - tip_ratio)
    tip_pt = b0 + d * length
    bm = bmesh.new()
    bot_c = bm.verts.new(b0)
    ring_b = []
    ring_t = []
    for i in range(sides):
        ang = (2.0 * math.pi * i) / sides
        # Subtle natural hexagonal irregularity
        irr = 0.88 + 0.22 * (math.sin(ang * 2.0 + sides) * 0.5 + 0.5)
        rb = radius * irr * base_taper
        rt = radius * irr
        ring_b.append(bm.verts.new(b0 + (u * math.cos(ang) + v * math.sin(ang)) * rb))
        ring_t.append(bm.verts.new(b0 + d * shaft_len + (u * math.cos(ang) + v * math.sin(ang)) * rt))
    apex = bm.verts.new(tip_pt)
    for i in range(sides):
        inext = (i + 1) % sides
        bm.faces.new((ring_b[inext], ring_b[i], bot_c))
        bm.faces.new((ring_b[i], ring_b[inext], ring_t[inext], ring_t[i]))
        bm.faces.new((ring_t[i], ring_t[inext], apex))
    return _finalize_bmesh_obj(name, bm, mat, smooth=False)


def _add_pointed_scale(name, location, normal, up_dir, radius_w, length, thickness, mat):
    """Build a sharp diamond/teardrop faceted dragon scale oriented outward along normal and pointing toward up_dir."""
    n = Vector(normal).normalized()
    u = Vector(up_dir).normalized()
    side = u.cross(n)
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    else:
        side.normalize()
    u = n.cross(side).normalized()
    loc = Vector(location)
    bm = bmesh.new()
    # Closed sharp 6-vert diamond scale prism with raised central spine ridge
    p_base = bm.verts.new(loc - u * (length * 0.42) - n * (thickness * 0.55))
    p_tip = bm.verts.new(loc + u * (length * 0.62) + n * (thickness * 0.15))
    p_left = bm.verts.new(loc - side * radius_w - n * (thickness * 0.18))
    p_right = bm.verts.new(loc + side * radius_w - n * (thickness * 0.18))
    p_top = bm.verts.new(loc + u * (length * 0.05) + n * thickness)
    p_bot = bm.verts.new(loc + u * (length * 0.05) - n * (thickness * 0.90))
    bm.faces.new((p_base, p_right, p_top))
    bm.faces.new((p_base, p_top, p_left))
    bm.faces.new((p_right, p_tip, p_top))
    bm.faces.new((p_top, p_tip, p_left))
    bm.faces.new((p_base, p_bot, p_right))
    bm.faces.new((p_base, p_left, p_bot))
    bm.faces.new((p_right, p_bot, p_tip))
    bm.faces.new((p_bot, p_left, p_tip))
    return _finalize_bmesh_obj(name, bm, mat, smooth=False)


def _build_temple_prabhavali_arch(parts, tz, top_z, mat_arch, mat_gold):
    """Classical Chola/Hoysala carved Prabhavali temple arch: twin fluted pillars, continuous swept horseshoe arch, sculpted flame scrolls (Jwala) & Kirtimukha apex."""
    for s in (-1, 1):
        px = s * 1.18
        parts.append(add_cylinder(f"ArchPillar_{s}", (px, 0.36, tz + 1.38), 0.105, 2.74, 20, mat_arch, bevel_width=0.02))
        for rz, rr, rh in [(tz + 0.14, 0.175, 0.16), (tz + 0.34, 0.145, 0.10), (tz + 1.38, 0.155, 0.14), (tz + 2.58, 0.165, 0.14)]:
            parts.append(add_cylinder(f"PillarRing_{s}_{rz:.2f}", (px, 0.36, rz), rr, rh, 20, mat_gold, bevel_width=0.02))
    # Continuous smooth swept horseshoe Makara Torana arch
    arch_cz = tz + 2.66
    arch_rx, arch_rz = 1.18, 1.34
    arch_pts = []
    arch_rads = []
    segs = 32
    for i in range(segs + 1):
        ang = (math.pi * i) / segs
        arch_pts.append((math.cos(ang) * arch_rx, 0.36, arch_cz + math.sin(ang) * arch_rz))
        arch_rads.append(0.115 + 0.025 * math.sin(ang))
    parts.append(_add_swept_tube("PrabhavaliArchCore", arch_pts, arch_rads, mat_arch, segments=16))
    # Inner golden fillet ring just inside arch
    inner_pts = [(math.cos(math.pi * i / 28) * (arch_rx - 0.10), 0.36, arch_cz + math.sin(math.pi * i / 28) * (arch_rz - 0.10)) for i in range(29)]
    parts.append(_add_swept_tube("PrabhavaliInnerFillet", inner_pts, [0.036] * 29, mat_gold, segments=10))
    # Sculpted sharp tapered Jwala flame scrolls radiating seamlessly out of the arch
    flame_count = 17
    for i in range(flame_count):
        ang = math.pi * (0.04 + 0.92 * i / (flame_count - 1))
        base = Vector((math.cos(ang) * (arch_rx + 0.05), 0.36, arch_cz + math.sin(ang) * (arch_rz + 0.05)))
        out_dir = Vector((math.cos(ang), 0.0, math.sin(ang))).normalized()
        parts.append(_add_faceted_crystal(f"ArchFlame_{i}", base, out_dir, 0.25 + 0.05 * (i % 2), 0.072, mat_gold, sides=6, tip_ratio=0.58))
    # Central Kirtimukha / Kalasha crown emblem at apex
    parts.append(add_sphere("KirtimukhaApex", (0, 0.34, arch_cz + arch_rz + 0.16), 0.21, mat_gold, 20, 14, scale=(1.12, 0.62, 1.24)))
    parts.append(_add_lathe_profile("KirtimukhaFinial", [(0.12, 0.0), (0.09, 0.12), (0.04, 0.26), (0.0, 0.34)], mat_gold, segments=16, location=(0, 0.34, arch_cz + arch_rz + 0.28)))


def _build_flared_sculpted_dhoti(parts, tz, height, mat_robe, mat_gold):
    """Gracefully tapered classical Shilpa Shastra pleated dhoti using a continuous lathed bell-curve skirt with crisp sculpted folds & Katisutra waist belt."""
    profile = [
        (0.68, 0.0),
        (0.69, 0.08),
        (0.66, 0.18),
        (0.62, height * 0.34),
        (0.58, height * 0.56),
        (0.54, height * 0.78),
        (0.52, height),
    ]
    parts.append(_add_lathe_profile("DhotiSkirt", profile, mat_robe, segments=48, location=(0, 0, tz)))
    # Sculpted subtle overlapping drapery folds embedded flush along skirt curve
    for i in range(18):
        ang = (2.0 * math.pi * i) / 18.0
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [
            (ca * 0.65, sa * 0.65, tz + 0.10),
            (ca * 0.59, sa * 0.59, tz + height * 0.45),
            (ca * 0.51, sa * 0.51, tz + height * 0.94),
        ]
        parts.append(_add_swept_tube(f"DrapeFold_{i}", pts, [0.058, 0.050, 0.042], mat_robe, segments=10))
    # Central cascading silk pleat sash (Kachcha fold) draping cleanly down the front
    sash_pts = [(0, -0.53, tz + height * 0.96), (0, -0.59, tz + height * 0.52), (0, -0.66, tz + 0.10)]
    parts.append(_add_swept_tube("CenterKachcha", sash_pts, [0.13, 0.115, 0.145], mat_gold, segments=10))
    parts.append(add_cylinder("ZariHemRing", (0, 0, tz + 0.07), 0.70, 0.10, 36, mat_gold, bevel_width=0.025))
    # Ornate Katisutra waist girdle with flush jewel beads
    parts.append(add_cylinder("KatisutraBelt", (0, 0, tz + height + 0.02), 0.54, 0.16, 36, mat_gold, bevel_width=0.03))
    build_rivet_ring("KatisutraGems", (0, 0), 0.555, tz + height + 0.02, 18, 0.042, mat_gold, parts)


def _build_conical_kirita_mukuta(parts, hz, r, mat_gold, crest_mat=None):
    """Authentic tapered conical Kirita Mukuta temple crown (5 carved architectural tiers + diadem + lotus petals + Kalasha finial)."""
    parts.append(add_cylinder("MukutaBase", (0, 0, hz + 0.54 * r), r * 0.84, r * 0.20, 32, mat_gold, bevel_width=0.025))
    parts.append(add_sphere("MukutaDiadem", (0, -0.84 * r, hz + 0.60 * r), r * 0.15, mat_gold, 16, 12, scale=(0.82, 0.48, 1.35)))
    for i in range(14):
        ang = (2.0 * math.pi * i) / 14.0
        parts.append(add_sphere(f"MukutaPetal_{i}", (math.cos(ang) * r * 0.82, math.sin(ang) * r * 0.82, hz + 0.66 * r), r * 0.095, mat_gold, 10, 8, scale=(0.82, 0.82, 1.45)))
    for ti, (z_off, rad_m, h_m, beads) in enumerate([(0.84, 0.72, 0.24, 18), (1.08, 0.58, 0.24, 16), (1.30, 0.44, 0.22, 12), (1.50, 0.30, 0.20, 10)]):
        parts.append(add_cylinder(f"MukutaSpire_{ti}", (0, 0, hz + z_off * r), r * rad_m, r * h_m, 24, mat_gold, bevel_width=0.02))
        build_rivet_ring(f"MukutaBead_{ti}", (0, 0), r * (rad_m + 0.01), hz + z_off * r, beads, r * 0.038, mat_gold, parts)
    parts.append(add_sphere("MukutaKalasha", (0, 0, hz + 1.72 * r), r * 0.18, mat_gold, 18, 12, scale=(0.95, 0.95, 1.45)))
    if crest_mat:
        parts.append(add_sphere("MukutaCrest", (0.28 * r, -0.08 * r, hz + 1.62 * r), r * 0.30, crest_mat, 18, 12, scale=(0.52, 0.24, 1.40), rotation=(0, math.radians(-18), 0)))


def _add_vanamala_garland(parts, tz, mat_gold):
    """Sculpted sacred Vanamala flower garland seated tightly against shoulders & torso with a continuous inner cord (zero floating beads)."""
    pts = []
    rads = []
    for i in range(21):
        t = (i / 20.0) * 2.0 - 1.0  # -1 to +1
        gx = t * 0.39
        gz = tz + 1.38 + (t * t) * 0.88
        gy = -0.32 - (1.0 - t * t) * 0.07 + (t * t) * 0.10
        pts.append((gx, gy, gz))
        rads.append(0.036)
        if i % 2 == 0:
            parts.append(add_sphere(f"Vanamala_{i}", (gx, gy, gz), 0.056, mat_gold, 12, 8))
    parts.append(_add_swept_tube("VanamalaCord", pts, rads, mat_gold, segments=10))


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def add_bevel(obj, width=0.025, segments=3):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(30)
    mod.harden_normals = False
    return mod


def assign_mat(obj, mat):
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def set_smooth(obj, smooth=True):
    for poly in obj.data.polygons:
        poly.use_smooth = smooth


def add_cube(name, location, scale, mat, bevel_width=0.025, bevel_segments=3, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bevel_width > 0:
        add_bevel(obj, bevel_width, bevel_segments)
    assign_mat(obj, mat)
    set_smooth(obj, False)
    return obj


def add_cylinder(name, location, radius, depth, vertices, mat, rotation=(0, 0, 0), bevel_width=0.015):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation
    )
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bevel_width > 0:
        add_bevel(obj, bevel_width, 2)
    assign_mat(obj, mat)
    set_smooth(obj, True)
    return obj


def add_sphere(name, location, radius, mat, segments=32, rings=20, scale=(1, 1, 1), rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    assign_mat(obj, mat)
    set_smooth(obj, True)
    return obj


def _voxel_sculpt_fuse(objs, name, mat, voxel_size=0.017, smooth_iters=3):
    """Fuse overlapping anatomical volumes into one watertight, high-poly (~120k-210k tris) organic sculpt."""
    for obj in objs:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    sculpt = bpy.context.active_object
    sculpt.name = name
    assign_mat(sculpt, mat)

    rem = sculpt.modifiers.new(name="SculptRemesh", type="REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = voxel_size
    rem.adaptivity = 0.0
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=rem.name)

    if smooth_iters > 0:
        sm = sculpt.modifiers.new(name="SculptSmooth", type="SMOOTH")
        sm.factor = 0.5
        sm.iterations = smooth_iters
        bpy.ops.object.modifier_apply(modifier=sm.name)

    set_smooth(sculpt, True)
    return sculpt


def _add_sculpted_hand(skin_parts, prefix, wrist_pos, side, mat_skin, scale=1.0, pose="grip", detail_parts=None, mat_nail=None):
    """Sculpt an anatomical hand with palm, wrist metacarpals, opposable thumb, 4 articulated fingers & individual micro-fingernails."""
    wx, wy, wz = wrist_pos
    s = scale
    nail_target = detail_parts if (detail_parts is not None and mat_nail is not None) else skin_parts
    n_mat = mat_nail if mat_nail is not None else mat_skin
    if pose == "blessing":
        skin_parts.append(add_sphere(f"{prefix}_Palm", (wx, wy - 0.04 * s, wz + 0.06 * s), 0.105 * s, mat_skin, 18, 12, scale=(1.05, 0.48, 1.18)))
        finger_specs = [
            (-0.072, 0.17, 0.115, 0.025),
            (-0.024, 0.19, 0.128, 0.026),
            (0.024, 0.18, 0.120, 0.024),
            (0.068, 0.15, 0.098, 0.021),
        ]
        for fi, (fx, fz, flen, frad) in enumerate(finger_specs):
            px = wx + side * fx * s
            tip_z = wz + (fz + flen * 0.5) * s
            skin_parts.append(add_cylinder(f"{prefix}_F{fi}_P", (px, wy - 0.045 * s, wz + fz * s), frad * s, flen * s, 12, mat_skin, rotation=(math.radians(-6), 0, 0), bevel_width=0.005))
            skin_parts.append(add_sphere(f"{prefix}_F{fi}_Tip", (px, wy - 0.052 * s, tip_z), frad * 0.95 * s, mat_skin, 10, 8))
            nail_target.append(add_sphere(f"{prefix}_F{fi}_Nail", (px, wy - 0.032 * s, tip_z - 0.004 * s), frad * 0.72 * s, n_mat, 10, 8, scale=(0.82, 0.32, 1.18)))
        skin_parts.append(add_cylinder(f"{prefix}_Thumb", (wx - side * 0.11 * s, wy - 0.05 * s, wz + 0.06 * s), 0.028 * s, 0.105 * s, 12, mat_skin, rotation=(0, side * math.radians(32), 0), bevel_width=0.005))
        skin_parts.append(add_sphere(f"{prefix}_ThumbTip", (wx - side * 0.14 * s, wy - 0.055 * s, wz + 0.105 * s), 0.027 * s, mat_skin, 10, 8))
        nail_target.append(add_sphere(f"{prefix}_ThumbNail", (wx - side * 0.14 * s, wy - 0.038 * s, wz + 0.105 * s), 0.021 * s, n_mat, 10, 8, scale=(0.85, 0.32, 1.15)))
    else:
        skin_parts.append(add_sphere(f"{prefix}_Palm", (wx, wy - 0.03 * s, wz - 0.03 * s), 0.105 * s, mat_skin, 18, 12, scale=(0.95, 0.78, 1.05)))
        finger_z = [0.038, 0.006, -0.026, -0.056]
        finger_r = [0.024, 0.026, 0.024, 0.021]
        for fi, (fz, fr) in enumerate(zip(finger_z, finger_r)):
            skin_parts.append(add_cylinder(f"{prefix}_F{fi}_P", (wx + side * 0.03 * s, wy - 0.085 * s, wz + fz * s), fr * s, 0.095 * s, 12, mat_skin, rotation=(math.radians(82), 0, side * math.radians(16)), bevel_width=0.004))
            skin_parts.append(add_sphere(f"{prefix}_F{fi}_K", (wx + side * 0.015 * s, wy - 0.125 * s, wz + fz * s), fr * 1.05 * s, mat_skin, 10, 8))
            skin_parts.append(add_cylinder(f"{prefix}_F{fi}_D", (wx - side * 0.02 * s, wy - 0.115 * s, wz + fz * s), fr * 0.90 * s, 0.075 * s, 10, mat_skin, rotation=(0, math.pi / 2, math.radians(-18)), bevel_width=0.004))
            nail_target.append(add_sphere(f"{prefix}_F{fi}_Nail", (wx - side * 0.048 * s, wy - 0.128 * s, wz + fz * s), fr * 0.68 * s, n_mat, 8, 6, scale=(0.85, 0.35, 1.1)))
        skin_parts.append(add_cylinder(f"{prefix}_Thumb", (wx - side * 0.055 * s, wy - 0.065 * s, wz + 0.055 * s), 0.028 * s, 0.095 * s, 12, mat_skin, rotation=(math.radians(65), side * math.radians(-28), 0), bevel_width=0.005))
        skin_parts.append(add_sphere(f"{prefix}_ThumbTip", (wx - side * 0.025 * s, wy - 0.105 * s, wz + 0.065 * s), 0.026 * s, mat_skin, 10, 8))
        nail_target.append(add_sphere(f"{prefix}_ThumbNail", (wx - side * 0.025 * s, wy - 0.115 * s, wz + 0.080 * s), 0.020 * s, n_mat, 8, 6, scale=(0.85, 0.85, 0.35)))


def _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_skin, mat_gold, foot_y=-0.74, mat_nail=None):
    """Add sculpted bare feet with 5 distinct toes, micro-toenails + ornate gold Nupura anklets peeking gracefully in front of the pleated dhoti."""
    n_mat = mat_nail if mat_nail is not None else mat_skin
    for s in (-1, 1):
        fx = s * 0.24
        skin_parts.append(add_sphere(f"FootArch_{s}", (fx, foot_y, tz + 0.068), 0.155, mat_skin, 18, 12, scale=(0.82, 1.38, 0.48)))
        for ti, (tx_off, ty_off, tr) in enumerate([(-0.075, foot_y - 0.18, 0.038), (-0.032, foot_y - 0.185, 0.030), (0.008, foot_y - 0.175, 0.027), (0.045, foot_y - 0.16, 0.024), (0.078, foot_y - 0.14, 0.021)]):
            tx = fx + s * tx_off
            skin_parts.append(add_sphere(f"Toe_{s}_{ti}", (tx, ty_off, tz + 0.044), tr, mat_skin, 10, 8, scale=(0.9, 1.25, 0.85)))
            detail_parts.append(add_sphere(f"ToeNail_{s}_{ti}", (tx, ty_off - tr * 0.32, tz + 0.044 + tr * 0.72), tr * 0.62, n_mat, 8, 6, scale=(0.85, 0.95, 0.28)))
        detail_parts.append(add_cylinder(f"Anklet_{s}", (fx, foot_y + 0.10, tz + 0.125), 0.138, 0.058, 20, mat_gold, bevel_width=0.01))


def _chubby_skin_palette(slug: str):
    """Return canonical soft satin Bal-Roop (chubby-kid) skin palette: (skin_hex, blush_hex, lip_hex, hair_hex, is_elder)."""
    s = (slug or "").lower()
    is_elder = any(k in s for k in ("valmiki", "vyasa", "vishwamitra", "bhishma", "drona", "agastya", "vasishtha", "dasharatha"))
    if any(k in s for k in ("ram-kodanda", "ram-darbar", "krishna", "vishnu", "narayana", "kalki")):
        return ("#74B0EC", "#A79CE2", "#35538F", "#1A171C", is_elder)
    if any(k in s for k in ("shiva", "mahadev", "nataraj", "adiyogi", "rudra")):
        return ("#94B9DC", "#B6A6DC", "#415A7C", "#18181F", False)
    if any(k in s for k in ("kali", "bhairavi")):
        return ("#7A89A8", "#B392B8", "#3B3455", "#14121A", False)
    if any(k in s for k in ("hanuman", "bhima", "sugriva", "angada", "surya", "balarama", "ghatotkacha")):
        return ("#E8B084", "#E98676", "#A44E3D", "#1E1612", False)
    if is_elder:
        return ("#EAC4A4", "#E89B8B", "#A35847", "#E2E6EC", True)
    return ("#EDC6A5", "#ED9589", "#A85648", "#1E1613", False)


def _add_sculpted_human_anatomy(
    skin_parts,
    detail_parts,
    tz,
    hz,
    head_r,
    mat_skin,
    mat_hair,
    mat_eye,
    mat_iris,
    mat_gold=None,
    beard=False,
    tilak=True,
    earrings=True,
    athletic_build=1.0,
    arm_pose="heroic",
    include_torso=True,
    temple_sculpt=False,
    mat_blush=None,
    mat_lip=None,
    chubby_kid=True,
):
    """Build studio-quality realistic sculpted face (80x60 seamless anatomy: brow ridge, orbital sockets, cheekbones,
    sculpted nose bridge/tip/nostrils, Cupid's-bow lips, layered iris/pupil/eyelids) + connected torso/limbs/hands/nails."""
    # Refined youthful collectible proportions (balanced natural head size!)
    r = head_r * (1.14 if chubby_kid else 1.0)
    # Route head directly to detail_parts so facial micro-planes stay silky-smooth (NO voxel-remesh pitting!)
    f_dst = detail_parts if chubby_kid else skin_parts

    # --- 1. SEAMLESS 80x60 SCULPTED HEAD (brow ridge, orbital sockets, cheekbones, jawline & chin) ---
    base_r = r * 0.91
    bm_head = bmesh.new()
    bmesh.ops.create_uvsphere(bm_head, u_segments=80, v_segments=60, radius=base_r)
    for v in bm_head.verts:
        nx, ny, nz = v.co.x / base_r, v.co.y / base_r, v.co.z / base_r
        # Natural sculpted cranial oval (slightly taller & cleaner jaw taper than a balloon sphere)
        x = v.co.x * 1.04
        y = v.co.y * 0.98
        z = v.co.z * 0.99
        # Gentle jawline taper below the cheekbones toward a natural rounded chin
        if nz < -0.18 and ny < 0.25:
            jaw_t = min(1.0, (-0.18 - nz) / 0.82)
            x *= (1.0 - 0.16 * (jaw_t ** 1.35))
        # Subtle supraorbital brow ridge (anchors eyes realistically under forehead)
        brow_g = math.exp(-(nx ** 2 / 0.34 + (ny + 0.86) ** 2 / 0.14 + (nz - 0.26) ** 2 / 0.032))
        y -= r * 0.048 * brow_g
        # Gently recessed orbital eye sockets so layered eyeballs sit naturally inside the skull
        orbit_g = math.exp(-((abs(nx) - 0.34) ** 2 / 0.055 + (ny + 0.88) ** 2 / 0.14 + (nz - 0.06) ** 2 / 0.048))
        y += r * 0.072 * orbit_g
        # Subtle temple hollowing for realistic cranial structure
        temple_g = math.exp(-((abs(nx) - 0.82) ** 2 / 0.06 + (ny + 0.36) ** 2 / 0.16 + (nz - 0.22) ** 2 / 0.09))
        x -= math.copysign(r * 0.038 * temple_g, nx)
        # Sculpted zygomatic cheekbones + soft youthful cheek fullness (zero hard seams!)
        zygo_g = math.exp(-((abs(nx) - 0.56) ** 2 / 0.10 + (ny + 0.60) ** 2 / 0.22 + (nz + 0.08) ** 2 / 0.085))
        x += math.copysign(r * 0.062 * zygo_g, nx)
        y -= r * 0.058 * zygo_g
        cheek_g = math.exp(-((abs(nx) - 0.46) ** 2 / 0.13 + (ny + 0.56) ** 2 / 0.24 + (nz + 0.26) ** 2 / 0.11))
        x += math.copysign(r * 0.042 * cheek_g, nx)
        y -= r * 0.046 * cheek_g
        # Subtle muzzle/mouth barrel convexity + tiny philtrum dimple
        muzzle_g = math.exp(-(nx ** 2 / 0.14 + (ny + 0.86) ** 2 / 0.18 + (nz + 0.36) ** 2 / 0.075))
        y -= r * 0.042 * muzzle_g
        philtrum_g = math.exp(-(nx ** 2 / 0.008 + (ny + 0.90) ** 2 / 0.08 + (nz + 0.23) ** 2 / 0.015))
        y += r * 0.018 * philtrum_g
        # Clean rounded chin cushion
        chin_g = math.exp(-(nx ** 2 / 0.14 + (ny + 0.54) ** 2 / 0.26 + (nz + 0.80) ** 2 / 0.09))
        z -= r * 0.055 * chin_g
        y -= r * 0.052 * chin_g
        v.co = Vector((x, y + 0.02 * r, hz + 0.03 * r + z))
    f_dst.append(_finalize_bmesh_obj("KidHeadCore", bm_head, mat_skin, smooth=True))

    blush_mat = mat_blush if mat_blush is not None else make_material("KidBlushAuto", "#E9958A", roughness=0.52, metallic=0.0, subsurface=0.22)
    lip_mat = mat_lip if mat_lip is not None else make_material("KidLipAuto", "#A8544B", roughness=0.34, metallic=0.0, subsurface=0.16)
    iris_brown = make_material("RealIrisWarm", "#4A2C1D", roughness=0.06, metallic=0.04)
    pupil_blk = make_material("RealPupilBlack", "#0C0908", roughness=0.03, metallic=0.02)
    sparkle_w = make_material("RealCorneaGlint", "#FFFFFF", roughness=0.02, metallic=0.0)
    soft_sclera = make_material("RealSclera", "#F7F3EE", roughness=0.14, metallic=0.0)
    lid_mat = make_material("RealLashLine", "#1C1513", roughness=0.42, metallic=0.02)

    for s in (-1, 1):
        # Soft translucent cheekbone blush hugging the sculpted zygomatic arch
        detail_parts.append(add_sphere(f"KidBlush_{s}", (s * 0.52 * r, -0.72 * r, hz - 0.13 * r), r * 0.115, blush_mat, 24, 16, scale=(1.25, 0.12, 0.62), rotation=(0, s * math.radians(-10), s * math.radians(32))))
        # Anatomically shaped ear (outer helix, recessed concha & earlobe for Kundala)
        f_dst.append(add_sphere(f"KidEar_{s}", (s * 0.94 * r, 0.05 * r, hz - 0.02 * r), r * 0.21, mat_skin, 28, 20, scale=(0.38, 0.68, 1.08), rotation=(math.radians(-6), s * math.radians(-12), s * math.radians(14))))
        f_dst.append(add_sphere(f"KidEarInner_{s}", (s * 0.955 * r, -0.01 * r, hz - 0.01 * r), r * 0.11, blush_mat, 20, 14, scale=(0.28, 0.56, 0.84), rotation=(math.radians(-6), s * math.radians(-12), s * math.radians(14))))
        f_dst.append(add_sphere(f"KidEarlobe_{s}", (s * 0.92 * r, -0.01 * r, hz - 0.20 * r), r * 0.085, mat_skin, 16, 12, scale=(0.50, 0.72, 0.82)))

    # --- 2. REALISTIC SCULPTED NOSE (continuous bridge + rounded tip + twin alar nostril wings) ---
    nose_pts = [
        (0.0, -0.78 * r, hz + 0.16 * r),
        (0.0, -0.835 * r, hz + 0.04 * r),
        (0.0, -0.875 * r, hz - 0.07 * r),
        (0.0, -0.895 * r, hz - 0.125 * r),
    ]
    nose_rads = [0.050 * r, 0.048 * r, 0.058 * r, 0.068 * r]
    f_dst.append(_add_swept_tube("RealNoseBridge", nose_pts, nose_rads, mat_skin, segments=18))
    f_dst.append(add_sphere("RealNoseTip", (0, -0.905 * r, hz - 0.130 * r), r * 0.070, mat_skin, 28, 20, scale=(1.10, 0.80, 0.78)))
    for s in (-1, 1):
        f_dst.append(add_sphere(f"RealNostril_{s}", (s * 0.070 * r, -0.85 * r, hz - 0.158 * r), r * 0.044, mat_skin, 20, 14, scale=(1.04, 0.84, 0.68)))
        detail_parts.append(add_sphere(f"RealNostrilShade_{s}", (s * 0.058 * r, -0.872 * r, hz - 0.184 * r), r * 0.022, lip_mat, 14, 10, scale=(1.1, 0.50, 0.38)))

    # --- 3. SCULPTED LIPS WITH CUPID'S BOW, GRACEFUL LOWER LIP & SERENE SMILE LINE ---
    # Upper lip M-arch (refined noble Cupid's bow, lifted corners -> warm serene smile)
    ulip_pts = [
        (-0.220 * r, -0.780 * r, hz - 0.285 * r),
        (-0.105 * r, -0.835 * r, hz - 0.312 * r),
        (-0.036 * r, -0.850 * r, hz - 0.300 * r),
        (0.0, -0.845 * r, hz - 0.314 * r),
        (0.036 * r, -0.850 * r, hz - 0.300 * r),
        (0.105 * r, -0.835 * r, hz - 0.312 * r),
        (0.220 * r, -0.780 * r, hz - 0.285 * r),
    ]
    ulip_rads = [0.010 * r, 0.020 * r, 0.024 * r, 0.020 * r, 0.024 * r, 0.020 * r, 0.010 * r]
    detail_parts.append(_add_swept_tube("RealUpperLip", ulip_pts, ulip_rads, lip_mat, segments=14))
    # Subtle serene smile parting line
    mline_pts = [
        (-0.228 * r, -0.776 * r, hz - 0.286 * r),
        (-0.112 * r, -0.830 * r, hz - 0.328 * r),
        (0.0, -0.844 * r, hz - 0.338 * r),
        (0.112 * r, -0.830 * r, hz - 0.328 * r),
        (0.228 * r, -0.776 * r, hz - 0.286 * r),
    ]
    detail_parts.append(_add_swept_tube("RealMouthLine", mline_pts, [0.009 * r, 0.012 * r, 0.014 * r, 0.012 * r, 0.009 * r], lid_mat, segments=10))
    # Graceful lower lip cushion
    llip_pts = [
        (-0.165 * r, -0.790 * r, hz - 0.324 * r),
        (-0.065 * r, -0.838 * r, hz - 0.358 * r),
        (0.0, -0.846 * r, hz - 0.365 * r),
        (0.065 * r, -0.838 * r, hz - 0.358 * r),
        (0.165 * r, -0.790 * r, hz - 0.324 * r),
    ]
    llip_rads = [0.011 * r, 0.024 * r, 0.027 * r, 0.024 * r, 0.011 * r]
    detail_parts.append(_add_swept_tube("RealLowerLip", llip_pts, llip_rads, lip_mat, segments=14))

    # --- 4. REALISTIC LAYERED EYES (clear sclera + warm amber iris + pupil + dual corneal glint + upper/lower eyelids) ---
    for s in (-1, 1):
        ex = s * 0.32 * r
        ez = hz + 0.075 * r
        # Almond eyeball nested cleanly forward of orbital floor (zero cheek clipping!)
        detail_parts.append(add_sphere(f"RealSclera_{s}", (ex, -0.775 * r, ez), r * 0.168, soft_sclera, 32, 24, scale=(1.12, 0.48, 0.94), rotation=(0, 0, s * math.radians(-16))))
        # Natural rich dark-amber iris ring
        detail_parts.append(add_sphere(f"RealIris_{s}", (ex - s * 0.008 * r, -0.835 * r, ez), r * 0.120, iris_brown, 28, 22, scale=(0.98, 0.28, 1.02), rotation=(0, 0, s * math.radians(-16))))
        # Crisp glossy black pupil centered inside iris
        detail_parts.append(add_sphere(f"RealPupil_{s}", (ex - s * 0.008 * r, -0.856 * r, ez), r * 0.068, pupil_blk, 22, 16, scale=(0.98, 0.24, 1.00), rotation=(0, 0, s * math.radians(-16))))
        # Dual crisp corneal catchlights
        detail_parts.append(add_sphere(f"RealGlintBig_{s}", (ex - 0.042 * r, -0.875 * r, ez + 0.044 * r), r * 0.030, sparkle_w, 14, 10, scale=(1.0, 0.28, 1.0)))
        detail_parts.append(add_sphere(f"RealGlintSm_{s}", (ex + 0.038 * r, -0.872 * r, ez - 0.038 * r), r * 0.016, sparkle_w, 10, 8, scale=(1.0, 0.28, 1.0)))
        # Sculpted skin-toned upper eyelid fold cradling the top of the eye
        ulid_skin_pts = [
            (ex - 0.18 * r, -0.76 * r, ez + 0.058 * r),
            (ex - 0.06 * r, -0.822 * r, ez + 0.145 * r),
            (ex + 0.07 * r, -0.818 * r, ez + 0.142 * r),
            (ex + 0.18 * r, -0.75 * r, ez + 0.052 * r),
        ]
        f_dst.append(_add_swept_tube(f"RealUpperLid_{s}", ulid_skin_pts, [0.024 * r, 0.036 * r, 0.036 * r, 0.024 * r], mat_skin, segments=12))
        # Subtle lower eyelid rim catching cheek light
        llid_skin_pts = [
            (ex - 0.165 * r, -0.755 * r, ez - 0.055 * r),
            (ex, -0.812 * r, ez - 0.120 * r),
            (ex + 0.165 * r, -0.745 * r, ez - 0.052 * r),
        ]
        f_dst.append(_add_swept_tube(f"RealLowerLid_{s}", llid_skin_pts, [0.018 * r, 0.026 * r, 0.018 * r], mat_skin, segments=10))
        # Crisp dark upper lash margin
        lash_pts = [
            (ex - 0.175 * r, -0.785 * r, ez + 0.056 * r),
            (ex - 0.04 * r, -0.848 * r, ez + 0.128 * r),
            (ex + 0.06 * r, -0.845 * r, ez + 0.125 * r),
            (ex + 0.175 * r, -0.780 * r, ez + 0.052 * r),
        ]
        detail_parts.append(_add_swept_tube(f"RealLash_{s}", lash_pts, [0.013 * r, 0.022 * r, 0.022 * r, 0.013 * r], lid_mat, segments=10))
        # Natural tapered eyebrow following the sculpted supraorbital ridge
        brow_pts = [
            (ex - s * 0.145 * r, -0.81 * r, hz + 0.268 * r),
            (ex - s * 0.02 * r, -0.828 * r, hz + 0.308 * r),
            (ex + s * 0.155 * r, -0.755 * r, hz + 0.282 * r),
        ]
        detail_parts.append(_add_swept_tube(f"RealBrow_{s}", brow_pts, [0.020 * r, 0.025 * r, 0.012 * r], mat_hair, segments=10))
        if earrings and mat_gold:
            detail_parts.append(add_cylinder(f"Kundala_{s}", (s * 0.96 * r, -0.02 * r, hz - 0.30 * r), r * 0.130, r * 0.048, 22, mat_gold, rotation=(0, math.pi / 2, 0), bevel_width=0.01))

    # --- 5. TILAK, SCULPTED WRAPPED HAIRLINE & OPTIONAL GENTLE ELDER BEARD ---
    if tilak and mat_gold:
        detail_parts.append(add_cube("ForeheadTilak", (0, -0.845 * r, hz + 0.32 * r), (r * 0.062, r * 0.036, r * 0.19), mat_gold, 0.01, 2))
    # Smooth cranial hair cap + tailored soft nape sweep (zero protruding side blobs!)
    detail_parts.append(add_sphere("KidHairCap", (0, 0.16 * r, hz + 0.21 * r), r * 0.92, mat_hair, 44, 30, scale=(1.03, 1.01, 0.94)))
    detail_parts.append(add_sphere("KidHairBack", (0, 0.54 * r, hz - 0.12 * r), r * 0.56, mat_hair, 30, 20, scale=(1.06, 0.72, 1.06)))
    if beard:
        # Refined sculpted elder mustache & compact trimmed sage beard framed cleanly below lower lip
        detail_parts.append(add_sphere("ElderMustacheL", (-0.12 * r, -0.845 * r, hz - 0.255 * r), r * 0.088, mat_hair, 18, 12, scale=(1.42, 0.44, 0.36), rotation=(0, math.radians(-12), math.radians(16))))
        detail_parts.append(add_sphere("ElderMustacheR", (0.12 * r, -0.845 * r, hz - 0.255 * r), r * 0.088, mat_hair, 18, 12, scale=(1.42, 0.44, 0.36), rotation=(0, math.radians(12), math.radians(-14))))
        detail_parts.append(add_sphere("ElderBeard", (0, -0.52 * r, hz - 0.62 * r), r * 0.30, mat_hair, 26, 18, scale=(1.08, 0.72, 0.80)))

    # --- 6. SHORT CUTE NECK (+ CONNECTED ANATOMICAL TORSO & ARMS) ---
    neck_z = hz - 0.84 * r
    skin_parts.append(add_cylinder("NeckCore", (0, 0.02 * r, neck_z), r * 0.36, r * 0.58, 24, mat_skin, bevel_width=0.015))

    if include_torso:
        for s in (-1, 1):
            skin_parts.append(add_sphere(f"Trap_{s}", (s * 0.38, 0.04, tz + 2.16), 0.22 * athletic_build, mat_skin, 18, 12, scale=(1.15, 0.75, 0.62)))
            skin_parts.append(add_sphere(f"Pec_{s}", (s * 0.24 * athletic_build, -0.18, tz + 1.92), 0.28 * athletic_build, mat_skin, 20, 14, scale=(1.08, 0.52, 0.74)))
            shoulder_pt = (s * 0.56 * athletic_build, -0.02, tz + 2.02)
            skin_parts.append(add_sphere(f"Deltoid_{s}", shoulder_pt, 0.21 * athletic_build, mat_skin, 20, 14, scale=(0.95, 0.90, 1.02)))
            if arm_pose == "divine":
                elbow_pt = (s * 0.72 * athletic_build, -0.14, tz + 1.56)
                skin_parts.append(_add_limb_segment(f"UpperArm_{s}", shoulder_pt, elbow_pt, 0.145 * athletic_build, 0.125 * athletic_build, mat_skin))
                skin_parts.append(add_sphere(f"Elbow_{s}", elbow_pt, 0.125 * athletic_build, mat_skin, 16, 12))
                if s == 1:
                    wrist_pt = (s * 0.80 * athletic_build, -0.38, tz + 1.98)
                    skin_parts.append(_add_limb_segment(f"Forearm_{s}", elbow_pt, wrist_pt, 0.120 * athletic_build, 0.095 * athletic_build, mat_skin))
                    _add_sculpted_hand(skin_parts, f"Hand_{s}", wrist_pt, s, mat_skin, scale=athletic_build * 1.06, pose="blessing")
                else:
                    wrist_pt = (s * 0.52 * athletic_build, -0.44, tz + 1.46)
                    skin_parts.append(_add_limb_segment(f"Forearm_{s}", elbow_pt, wrist_pt, 0.120 * athletic_build, 0.095 * athletic_build, mat_skin))
                    _add_sculpted_hand(skin_parts, f"Hand_{s}", wrist_pt, s, mat_skin, scale=athletic_build, pose="grip")
            elif arm_pose == "archer":
                if s == -1:
                    elbow_pt = (-0.70 * athletic_build, -0.16, tz + 1.68)
                    wrist_pt = (-0.76 * athletic_build, -0.40, tz + 1.62)
                else:
                    elbow_pt = (0.72 * athletic_build, -0.10, tz + 1.58)
                    wrist_pt = (0.64 * athletic_build, -0.32, tz + 1.46)
                skin_parts.append(_add_limb_segment(f"UpperArm_{s}", shoulder_pt, elbow_pt, 0.145 * athletic_build, 0.128 * athletic_build, mat_skin))
                skin_parts.append(add_sphere(f"Elbow_{s}", elbow_pt, 0.128 * athletic_build, mat_skin, 16, 12))
                skin_parts.append(_add_limb_segment(f"Forearm_{s}", elbow_pt, wrist_pt, 0.122 * athletic_build, 0.098 * athletic_build, mat_skin))
                _add_sculpted_hand(skin_parts, f"Hand_{s}", wrist_pt, s, mat_skin, scale=athletic_build, pose="grip")
            else:
                elbow_pt = (s * 0.72 * athletic_build, -0.10, tz + 1.56)
                wrist_pt = (s * 0.74 * athletic_build, -0.26, tz + 1.24)
                skin_parts.append(_add_limb_segment(f"UpperArm_{s}", shoulder_pt, elbow_pt, 0.150 * athletic_build, 0.132 * athletic_build, mat_skin))
                skin_parts.append(add_sphere(f"Elbow_{s}", elbow_pt, 0.132 * athletic_build, mat_skin, 16, 12))
                skin_parts.append(_add_limb_segment(f"Forearm_{s}", elbow_pt, wrist_pt, 0.126 * athletic_build, 0.100 * athletic_build, mat_skin))
                _add_sculpted_hand(skin_parts, f"Hand_{s}", wrist_pt, s, mat_skin, scale=athletic_build, pose="grip")
        skin_parts.append(add_sphere("TorsoUpper", (0, 0.0, tz + 1.84), 0.50 * athletic_build, mat_skin, 24, 16, scale=(1.06, 0.64, 1.02)))
        skin_parts.append(add_sphere("TorsoMid", (0, -0.02, tz + 1.44), 0.42 * athletic_build, mat_skin, 24, 16, scale=(0.96, 0.62, 0.95)))


def _add_pleated_dhoti(parts, tz, radius_bot, height, mat_robe, mat_gold, flutes=20):
    """Sculpted pleated dhoti / ceremonial skirt with vertical drapery folds & gold zari border."""
    parts.append(add_cylinder("DhotiCore", (0, 0, tz + height * 0.5), radius_bot, height, 32, mat_robe, bevel_width=0.04))
    for i in range(flutes):
        ang = (2.0 * math.pi * i) / flutes
        fx = math.cos(ang) * (radius_bot - 0.03)
        fy = math.sin(ang) * (radius_bot - 0.03)
        parts.append(add_cylinder(f"Pleat_{i}", (fx, fy, tz + height * 0.5), 0.075, height * 0.96, 12, mat_robe, bevel_width=0.015))
    parts.append(add_cylinder("ZariHem", (0, 0, tz + 0.10), radius_bot + 0.06, 0.14, 32, mat_gold, bevel_width=0.025))
    parts.append(add_cylinder("WaistGirdle", (0, 0, tz + height + 0.04), radius_bot * 0.96, 0.22, 32, mat_gold, bevel_width=0.03))
    build_rivet_ring("BeltGem", (0, 0), radius_bot * 0.98, tz + height + 0.04, 16, 0.05, mat_gold, parts)


def _add_ornate_mukuta_and_halo(parts, hz, r, mat_gold, halo_r=0.96, crest_mat=None):
    """Multi-tiered carved Kirita Mukuta crown with forehead diadem jewel, lotus petals, micro-beads & 24-ray Prabhamandala halo."""
    parts.append(add_cylinder("CrownBand1", (0, 0, hz + 0.60 * r), r * 0.86, r * 0.24, 28, mat_gold, bevel_width=0.025))
    # Central forehead diadem crest jewel
    parts.append(add_sphere("CrownDiadem", (0, -0.88 * r, hz + 0.64 * r), r * 0.16, mat_gold, 16, 12, scale=(0.85, 0.55, 1.35)))
    # 12 scalloped lotus petals around the crown brow
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_sphere(f"CrownPetal_{i}", (math.cos(ang) * r * 0.85, math.sin(ang) * r * 0.85, hz + 0.74 * r), r * 0.11, mat_gold, 10, 8, scale=(0.85, 0.85, 1.45)))
    build_rivet_ring("CrownBead1", (0, 0), r * 0.88, hz + 0.54 * r, 20, r * 0.055, mat_gold, parts)
    parts.append(add_cylinder("CrownTier2", (0, 0, hz + 0.96 * r), r * 0.66, r * 0.36, 24, mat_gold, bevel_width=0.025))
    build_rivet_ring("CrownBead2", (0, 0), r * 0.68, hz + 0.96 * r, 16, r * 0.050, mat_gold, parts)
    parts.append(add_cylinder("CrownTier3", (0, 0, hz + 1.30 * r), r * 0.44, r * 0.34, 20, mat_gold, bevel_width=0.02))
    parts.append(add_sphere("CrownKalasha", (0, 0, hz + 1.56 * r), r * 0.20, mat_gold, 20, 14, scale=(1.0, 1.0, 1.35)))
    if crest_mat:
        parts.append(add_sphere("PeacockFeather", (0.34 * r, -0.10 * r, hz + 1.48 * r), r * 0.34, crest_mat, 20, 14, scale=(0.58, 0.28, 1.35), rotation=(0, math.radians(-18), 0)))
    # Carved 24-ray Prabhamandala radiant halo
    parts.append(add_cylinder("HaloRing", (0, 0.46, hz + 0.14), halo_r, 0.08, 40, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    for i in range(24):
        ang = (2.0 * math.pi * i) / 24.0
        rx = math.cos(ang) * (halo_r + 0.06)
        rz = hz + 0.14 + math.sin(ang) * (halo_r + 0.06)
        parts.append(add_sphere(f"HaloRay_{i}", (rx, 0.46, rz), 0.075, mat_gold, 10, 8, scale=(1.2, 0.55, 1.2)))


def build_rivet_ring(prefix, center, radius, z, count, rivet_r, mat, parts):
    for i in range(count):
        ang = (2.0 * math.pi * i) / count
        x = center[0] + math.cos(ang) * radius
        y = center[1] + math.sin(ang) * radius
        parts.append(add_sphere(f"{prefix}_{i}", (x, y, z), rivet_r, mat, segments=12, rings=8))


def build_character(spec):
    mat_primary = make_material("PrimaryArmor", spec["primary_hex"], roughness=0.38, metallic=0.2)
    mat_accent = make_material("AccentMetal", spec["accent_hex"], roughness=0.28, metallic=0.65)
    mat_dark = make_material("Underframe", spec["dark_hex"], roughness=0.52, metallic=0.35)
    mat_base = make_material("Pedestal", "#3A3F4B", roughness=0.65, metallic=0.05)

    parts = []
    base_style = spec.get("base_style", "hex_pedestal")
    visor_style = spec.get("visor_style", "cyclops")
    crest_style = spec.get("crest_style", "twin_antenna")

    # 1. Display Pedestal (bottom sits at z=0)
    sides = 6 if base_style == "hex_pedestal" else (8 if base_style == "oct_pedestal" else 48)
    parts.append(add_cylinder("BaseLower", (0, 0, 0.14), 1.38, 0.28, sides, mat_base, bevel_width=0.03))
    parts.append(add_cylinder("BaseUpper", (0, 0, 0.34), 1.18, 0.16, sides, mat_dark, bevel_width=0.025))
    parts.append(add_cylinder("BaseTrimRing", (0, 0, 0.29), 1.24, 0.05, sides, mat_accent, bevel_width=0.008))
    build_rivet_ring("BaseRivet", (0, 0), 0.96, 0.42, 8 if sides <= 8 else 12, 0.032, mat_accent, parts)

    top_z = 0.42

    # 2. Legs & Reinforced Boots (grounded into pedestal top)
    for side in (-1, 1):
        sx = side * 0.40
        tag = "L" if side < 0 else "R"
        # Boot sole + armored toe + ankle collar
        parts.append(add_cube(f"FootSole_{tag}", (sx, -0.10, top_z + 0.14), (0.50, 0.80, 0.28), mat_dark, 0.04))
        parts.append(add_cube(f"FootArmor_{tag}", (sx, -0.16, top_z + 0.26), (0.44, 0.62, 0.24), mat_primary, 0.05))
        parts.append(add_cube(f"ToeCap_{tag}", (sx, -0.44, top_z + 0.22), (0.36, 0.18, 0.16), mat_accent, 0.03))
        parts.append(add_cylinder(f"AnkleRing_{tag}", (sx, 0.0, top_z + 0.40), 0.21, 0.12, 20, mat_dark))
        # Shin armor & knee guard
        parts.append(add_cylinder(f"Shin_{tag}", (sx, 0.02, top_z + 0.72), 0.22, 0.56, 12, mat_primary, bevel_width=0.03))
        parts.append(add_cube(f"KneePad_{tag}", (sx, -0.22, top_z + 0.94), (0.28, 0.16, 0.24), mat_accent, 0.04))
        parts.append(add_cylinder(f"KneeBolt_{tag}", (sx, -0.22, top_z + 0.94), 0.07, 0.34, 14, mat_dark, rotation=(0, math.pi / 2, 0)))
        # Thigh
        parts.append(add_cylinder(f"Thigh_{tag}", (sx, 0.02, top_z + 1.18), 0.20, 0.42, 16, mat_dark))

    # 3. Pelvis, Armored Belt & Pouches
    parts.append(add_cube("Pelvis", (0, 0, top_z + 1.44), (1.02, 0.68, 0.36), mat_primary, 0.06))
    parts.append(add_cube("Belt", (0, 0, top_z + 1.63), (1.10, 0.74, 0.16), mat_dark, 0.03))
    parts.append(add_cube("BeltBuckle", (0, -0.39, top_z + 1.63), (0.30, 0.10, 0.20), mat_accent, 0.025))
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        parts.append(add_cube(f"HipPlate_{tag}", (side * 0.57, 0.0, top_z + 1.48), (0.14, 0.52, 0.38), mat_primary, 0.04))
        parts.append(add_cube(f"BeltPouch_{tag}", (side * 0.34, -0.39, top_z + 1.63), (0.18, 0.10, 0.16), mat_accent, 0.02))
        parts.append(add_cube(f"RearPouch_{tag}", (side * 0.32, 0.38, top_z + 1.63), (0.20, 0.10, 0.18), mat_primary, 0.02))

    # 4. Torso, Layered Chest Plate & Reactor Core
    parts.append(add_cube("TorsoCore", (0, 0, top_z + 2.15), (1.28, 0.90, 0.96), mat_primary, 0.10, 4))
    parts.append(add_cube("ChestPlate", (0, -0.45, top_z + 2.22), (1.06, 0.18, 0.72), mat_primary, 0.06))
    # Chest bevel ribs
    for side in (-1, 1):
        parts.append(add_cube(f"ChestRib_{side}", (side * 0.36, -0.53, top_z + 2.22), (0.14, 0.08, 0.48), mat_dark, 0.02))
        parts.append(add_sphere(f"ChestRivetTop_{side}", (side * 0.44, -0.54, top_z + 2.50), 0.035, mat_accent, 12, 8))
        parts.append(add_sphere(f"ChestRivetBot_{side}", (side * 0.44, -0.54, top_z + 1.94), 0.035, mat_accent, 12, 8))

    # Reactor emblem
    parts.append(add_cylinder("CoreHousing", (0, -0.55, top_z + 2.24), 0.24, 0.12, 8, mat_dark, rotation=(math.pi / 2, 0, 0)))
    parts.append(add_cylinder("CoreGlowRing", (0, -0.60, top_z + 2.24), 0.16, 0.08, 24, mat_accent, rotation=(math.pi / 2, 0, 0)))
    parts.append(add_sphere("CoreJewel", (0, -0.63, top_z + 2.24), 0.09, mat_primary, 18, 12))

    # Collar / gorget
    parts.append(add_cylinder("NeckCollar", (0, 0, top_z + 2.68), 0.50, 0.20, 24, mat_dark, bevel_width=0.03))
    parts.append(add_cylinder("CollarTrim", (0, 0, top_z + 2.74), 0.54, 0.06, 24, mat_accent, bevel_width=0.01))

    # 5. Arms, Pauldrons & Clenched Hands
    for side in (-1, 1):
        sx = side * 0.88
        tag = "L" if side < 0 else "R"
        # Layered shoulder pauldron
        parts.append(add_sphere(f"ShoulderBall_{tag}", (sx - side * 0.06, 0, top_z + 2.40), 0.28, mat_dark, 20, 14))
        parts.append(add_cube(f"Pauldron_{tag}", (sx + side * 0.04, 0, top_z + 2.50), (0.48, 0.62, 0.44), mat_primary, 0.08))
        parts.append(add_cube(f"PauldronTrim_{tag}", (sx + side * 0.08, 0, top_z + 2.66), (0.38, 0.46, 0.12), mat_accent, 0.03))
        parts.append(add_sphere(f"PauldronRivetF_{tag}", (sx + side * 0.22, -0.20, top_z + 2.42), 0.04, mat_accent, 12, 8))
        parts.append(add_sphere(f"PauldronRivetB_{tag}", (sx + side * 0.22, 0.20, top_z + 2.42), 0.04, mat_accent, 12, 8))
        # Upper arm, elbow joint, forearm gauntlet
        parts.append(add_cylinder(f"UpperArm_{tag}", (sx + side * 0.05, 0, top_z + 2.12), 0.16, 0.40, 16, mat_dark))
        parts.append(add_cylinder(f"Elbow_{tag}", (sx + side * 0.07, 0, top_z + 1.88), 0.17, 0.18, 16, mat_accent, rotation=(0, math.pi / 2, 0)))
        parts.append(add_cube(f"Gauntlet_{tag}", (sx + side * 0.08, -0.04, top_z + 1.58), (0.34, 0.38, 0.48), mat_primary, 0.06))
        parts.append(add_cube(f"GauntletPlate_{tag}", (sx + side * 0.25, -0.04, top_z + 1.58), (0.08, 0.24, 0.34), mat_accent, 0.02))
        # Fist / hand
        parts.append(add_sphere(f"Fist_{tag}", (sx + side * 0.08, -0.05, top_z + 1.24), 0.19, mat_dark, 18, 12))

    # 6. Detailed Backpack (Power Core + Thrusters + Vents)
    parts.append(add_cube("BackpackBody", (0, 0.62, top_z + 2.18), (0.98, 0.42, 0.88), mat_dark, 0.07))
    parts.append(add_cube("BackpackPlate", (0, 0.82, top_z + 2.24), (0.72, 0.12, 0.56), mat_primary, 0.04))
    parts.append(add_cylinder("BackCellCenter", (0, 0.88, top_z + 2.24), 0.16, 0.18, 16, mat_accent, rotation=(math.pi / 2, 0, 0)))
    for side in (-1, 1):
        parts.append(add_cylinder(f"Thruster_{side}", (side * 0.30, 0.68, top_z + 1.66), 0.16, 0.28, 20, mat_accent))
        parts.append(add_cylinder(f"ThrusterLip_{side}", (side * 0.30, 0.68, top_z + 1.54), 0.19, 0.06, 20, mat_dark))
        parts.append(add_cylinder(f"BackPipe_{side}", (side * 0.46, 0.56, top_z + 2.38), 0.08, 0.62, 16, mat_accent))

    # 7. Head & Helmet (Oversized Chibi Hero Proportion)
    head_z = top_z + 3.38
    parts.append(add_cube("HeadShell", (0, 0, head_z), (1.36, 1.22, 1.12), mat_primary, 0.24, 5))
    parts.append(add_cube("FaceRecess", (0, -0.56, head_z - 0.02), (1.02, 0.22, 0.62), mat_dark, 0.08, 3))
    parts.append(add_cube("ChinGuard", (0, -0.54, head_z - 0.40), (0.76, 0.28, 0.22), mat_primary, 0.05))
    parts.append(add_cube("BrowPlate", (0, -0.52, head_z + 0.42), (1.12, 0.30, 0.22), mat_accent, 0.05))

    # Ear pods
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        parts.append(add_cylinder(f"EarPod_{tag}", (side * 0.72, 0.02, head_z), 0.28, 0.24, 24, mat_dark, rotation=(0, math.pi / 2, 0)))
        parts.append(add_cylinder(f"EarCap_{tag}", (side * 0.84, 0.02, head_z), 0.17, 0.08, 20, mat_accent, rotation=(0, math.pi / 2, 0)))

    # Visor variations
    if visor_style == "cyclops":
        parts.append(add_cylinder("VisorLens", (0, -0.68, head_z), 0.20, 0.12, 24, mat_accent, rotation=(math.pi / 2, 0, 0)))
        parts.append(add_sphere("VisorPupil", (0, -0.73, head_z), 0.09, mat_primary, 16, 12))
    elif visor_style == "goggles":
        for side in (-1, 1):
            parts.append(add_cylinder(f"Goggle_{side}", (side * 0.26, -0.68, head_z), 0.19, 0.16, 24, mat_accent, rotation=(math.pi / 2, 0, 0)))
            parts.append(add_sphere(f"GoggleLens_{side}", (side * 0.26, -0.74, head_z), 0.11, mat_primary, 16, 12))
    elif visor_style == "slit":
        parts.append(add_cube("VisorSlit", (0, -0.68, head_z + 0.02), (0.78, 0.10, 0.16), mat_accent, 0.03))
    else:  # dome
        parts.append(add_sphere("VisorDome", (0, -0.52, head_z), 0.44, mat_accent, 28, 18, scale=(1.12, 0.52, 0.72)))

    # Crest / Antenna variations
    if crest_style == "twin_antenna":
        for side in (-1, 1):
            parts.append(add_cylinder(f"Antenna_{side}", (side * 0.76, 0.02, head_z + 0.52), 0.05, 0.68, 14, mat_accent))
            parts.append(add_sphere(f"AntennaTip_{side}", (side * 0.76, 0.02, head_z + 0.88), 0.085, mat_primary, 14, 10))
    elif crest_style == "fin":
        parts.append(add_cube("HeadFin", (0, 0.08, head_z + 0.76), (0.14, 0.90, 0.44), mat_accent, 0.04))
    elif crest_style == "crown":
        for side in (-1, 0, 1):
            h = 0.44 if side == 0 else 0.30
            parts.append(add_cube(f"CrownSpike_{side}", (side * 0.32, -0.18, head_z + 0.68 + (0.06 if side == 0 else 0)), (0.16, 0.18, h), mat_accent, 0.03))
    elif crest_style == "dish":
        parts.append(add_cylinder("DishStem", (0.58, 0.16, head_z + 0.64), 0.06, 0.36, 14, mat_dark))
        parts.append(add_cylinder("DishCup", (0.58, 0.08, head_z + 0.88), 0.24, 0.08, 24, mat_accent, rotation=(math.radians(55), 0, 0)))

    # Helmet top hatch detail
    parts.append(add_cube("HelmetTopRidge", (0, 0.04, head_z + 0.58), (0.52, 0.76, 0.12), mat_dark, 0.03))

    # Optional iconic round shield for hero archetypes
    if spec.get("archetype") == "superhero_original":
        parts.append(add_cylinder("HeroShieldOuter", (-1.18, -0.18, top_z + 1.85), 0.72, 0.12, 36, mat_primary, rotation=(0, math.pi / 2, 0), bevel_width=0.03))
        parts.append(add_cylinder("HeroShieldRing", (-1.24, -0.18, top_z + 1.85), 0.50, 0.08, 36, mat_accent, rotation=(0, math.pi / 2, 0), bevel_width=0.02))
        parts.append(add_cylinder("HeroShieldCore", (-1.29, -0.18, top_z + 1.85), 0.24, 0.08, 24, mat_dark, rotation=(0, math.pi / 2, 0), bevel_width=0.015))
        parts.append(add_cylinder("HeroShieldStar", (-1.33, -0.18, top_z + 1.85), 0.14, 0.06, 5, mat_accent, rotation=(0, math.pi / 2, 0), bevel_width=0.008))
    return parts


def build_phone_stand(spec):
    mat_primary = make_material("StandBody", spec.get("primary_hex", "#2B3A4A"), roughness=0.40, metallic=0.12)
    mat_accent = make_material("StandAccent", spec.get("accent_hex", "#E6A13C"), roughness=0.30, metallic=0.55)
    mat_dark = make_material("StandGrip", spec.get("dark_hex", "#1F242D"), roughness=0.55, metallic=0.15)
    parts = []
    # Weighted chamfered base
    parts.append(add_cube("StandBase", (0, 0, 0.20), (2.4, 2.8, 0.40), mat_primary, 0.08, 3))
    parts.append(add_cube("BaseTrim", (0, 0, 0.42), (2.2, 2.6, 0.08), mat_accent, 0.02, 2))
    # Angled backrest (65 deg tilt)
    parts.append(add_cube("BackrestMain", (0, 0.55, 1.85), (2.1, 0.34, 3.1), mat_primary, 0.07, 3, rotation=(math.radians(-22), 0, 0)))
    parts.append(add_cube("BackrestPad", (0, 0.38, 1.85), (1.7, 0.10, 2.5), mat_dark, 0.03, 2, rotation=(math.radians(-22), 0, 0)))
    # Side buttresses
    for side in (-1, 1):
        parts.append(add_cube(f"Buttress_{side}", (side * 0.85, 0.72, 1.15), (0.34, 1.10, 1.75), mat_primary, 0.06, 3))
        parts.append(add_cube(f"FrontLip_{side}", (side * 0.68, -0.82, 0.62), (0.62, 0.36, 0.52), mat_accent, 0.05, 3))
    # Center charging cable channel bridge
    parts.append(add_cube("CableArch", (0, -0.78, 0.48), (0.76, 0.30, 0.18), mat_dark, 0.03, 2))
    return parts


def build_cable_clip(spec):
    mat_primary = make_material("ClipBody", spec.get("primary_hex", "#2E3440"), roughness=0.42, metallic=0.15)
    mat_accent = make_material("ClipTrim", spec.get("accent_hex", "#4C9F70"), roughness=0.35, metallic=0.35)
    parts = []
    # Main bar
    parts.append(add_cube("ClipBase", (0, 0, 0.22), (3.8, 1.10, 0.44), mat_primary, 0.07, 3))
    parts.append(add_cube("ClipAccentBar", (0, -0.52, 0.22), (3.5, 0.10, 0.20), mat_accent, 0.02, 2))
    # 5 posts forming 4 snug cable channels
    for i in range(5):
        x = -1.56 + i * 0.78
        parts.append(add_cube(f"Post_{i}", (x, 0, 0.72), (0.34, 0.96, 0.76), mat_primary, 0.06, 3))
        parts.append(add_cylinder(f"RetainerCap_{i}", (x, 0, 1.12), 0.24, 0.92, 16, mat_accent, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
    return parts


def build_planter(spec):
    mat_primary = make_material("PlanterCeramic", spec.get("primary_hex", "#D8CFC4"), roughness=0.58, metallic=0.05)
    mat_accent = make_material("PlanterRim", spec.get("accent_hex", "#C67D52"), roughness=0.45, metallic=0.15)
    mat_dark = make_material("DripTray", spec.get("dark_hex", "#3B3F46"), roughness=0.55, metallic=0.10)
    parts = []
    # Drip tray
    parts.append(add_cylinder("DripTray", (0, 0, 0.14), 1.62, 0.28, 48, mat_dark, bevel_width=0.04))
    parts.append(add_cylinder("PotBottom", (0, 0, 0.42), 1.38, 0.34, 48, mat_primary, bevel_width=0.04))
    # Fluted ceramic ribs around perimeter (18 ribs)
    for i in range(18):
        ang = (2.0 * math.pi * i) / 18.0
        x = math.cos(ang) * 1.34
        y = math.sin(ang) * 1.34
        parts.append(add_cylinder(f"Rib_{i}", (x, y, 1.55), 0.22, 2.25, 16, mat_primary, bevel_width=0.03))
    # Inner solid wall & upper collar rim
    parts.append(add_cylinder("InnerCore", (0, 0, 1.50), 1.24, 2.15, 36, mat_primary, bevel_width=0.03))
    parts.append(add_cylinder("TopRim", (0, 0, 2.68), 1.52, 0.20, 48, mat_accent, bevel_width=0.04))
    parts.append(add_cylinder("SoilWell", (0, 0, 2.64), 1.16, 0.24, 36, mat_dark, bevel_width=0.02))
    return parts


def build_sundial(spec):
    mat_primary = make_material("DialStone", spec.get("primary_hex", "#384657"), roughness=0.50, metallic=0.25)
    mat_accent = make_material("DialBrass", spec.get("accent_hex", "#D9A441"), roughness=0.26, metallic=0.72)
    mat_dark = make_material("DialBase", spec.get("dark_hex", "#222730"), roughness=0.55, metallic=0.20)
    parts = []
    # Stepped compass base
    parts.append(add_cylinder("CompassBase", (0, 0, 0.20), 1.85, 0.40, 12, mat_dark, bevel_width=0.04))
    parts.append(add_cylinder("DialPlate", (0, 0, 0.50), 1.62, 0.24, 48, mat_primary, bevel_width=0.04))
    parts.append(add_cylinder("BrassRing", (0, 0, 0.63), 1.50, 0.08, 48, mat_accent, bevel_width=0.015))
    # 12 raised hour markers around dial
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        x = math.cos(ang) * 1.26
        y = math.sin(ang) * 1.26
        parts.append(add_cube(f"HourMark_{i}", (x, y, 0.68), (0.14, 0.34, 0.12), mat_accent, 0.02, 2, rotation=(0, 0, ang + math.pi / 2)))
    # Center hub + angled gnomon shadow vane
    parts.append(add_cylinder("CenterHub", (0, 0, 0.72), 0.32, 0.22, 24, mat_accent, bevel_width=0.03))
    parts.append(add_cube("GnomonVane", (0, 0.22, 1.65), (0.14, 1.35, 1.95), mat_accent, 0.03, 2, rotation=(math.radians(28), 0, 0)))
    parts.append(add_cube("GnomonSpine", (0, 0.55, 1.30), (0.24, 0.28, 1.35), mat_dark, 0.03, 2))
    return parts


def build_shadow_lamp(spec):
    mat_primary = make_material("ShadeShell", spec.get("primary_hex", "#1F2633"), roughness=0.45, metallic=0.18)
    mat_accent = make_material("LampGold", spec.get("accent_hex", "#F2B649"), roughness=0.28, metallic=0.65)
    mat_dark = make_material("LampBase", spec.get("dark_hex", "#2B313C"), roughness=0.52, metallic=0.20)
    parts = []
    # Tea-light pedestal base
    parts.append(add_cylinder("LampFoot", (0, 0, 0.22), 1.48, 0.44, 8, mat_dark, bevel_width=0.04))
    parts.append(add_cylinder("LampGlowRing", (0, 0, 0.46), 1.24, 0.10, 24, mat_accent, bevel_width=0.02))
    # 8 structural lantern ribs + geometric silhouette fretwork bands
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        x = math.cos(ang) * 1.18
        y = math.sin(ang) * 1.18
        parts.append(add_cube(f"LanternRib_{i}", (x, y, 1.85), (0.20, 0.20, 2.75), mat_primary, 0.03, 2, rotation=(0, 0, ang)))
        # Diagonal shadow fretwork bar
        ang_mid = ang + math.pi / 8.0
        mx = math.cos(ang_mid) * 1.14
        my = math.sin(ang_mid) * 1.14
        parts.append(add_cube(f"FretDiagA_{i}", (mx, my, 1.45), (0.10, 0.92, 0.16), mat_primary, 0.02, 2, rotation=(0, math.radians(32), ang_mid)))
        parts.append(add_cube(f"FretDiagB_{i}", (mx, my, 2.25), (0.10, 0.92, 0.16), mat_primary, 0.02, 2, rotation=(0, math.radians(-32), ang_mid)))
    # Mid band + crown ring
    parts.append(add_cylinder("MidRing", (0, 0, 1.85), 1.26, 0.18, 8, mat_accent, bevel_width=0.025))
    parts.append(add_cylinder("TopCrown", (0, 0, 3.22), 1.36, 0.26, 8, mat_primary, bevel_width=0.04))
    parts.append(add_cylinder("TopTrim", (0, 0, 3.38), 1.12, 0.10, 8, mat_accent, bevel_width=0.02))
    return parts


def build_newyear_trophy(spec):
    mat_primary = make_material("TrophyNavy", spec.get("primary_hex", "#1E2D44"), roughness=0.35, metallic=0.25)
    mat_accent = make_material("TrophyGold", spec.get("accent_hex", "#E8B931"), roughness=0.22, metallic=0.78)
    mat_dark = make_material("TrophyPlinth", spec.get("dark_hex", "#1C2026"), roughness=0.50, metallic=0.15)
    parts = []
    # Tiered trophy plinth
    parts.append(add_cube("PlinthBot", (0, 0, 0.24), (2.2, 1.6, 0.48), mat_dark, 0.06, 3))
    parts.append(add_cube("PlinthMid", (0, 0, 0.62), (1.8, 1.3, 0.34), mat_primary, 0.05, 3))
    parts.append(add_cube("PlinthPlaque", (0, -0.66, 0.62), (1.25, 0.08, 0.22), mat_accent, 0.02, 2))
    # Fluted trophy column + faceted geometric star
    parts.append(add_cylinder("Column", (0, 0, 1.22), 0.38, 0.92, 8, mat_accent, bevel_width=0.03))
    parts.append(add_cylinder("StarDisc", (0, 0, 2.32), 0.96, 0.30, 5, mat_accent, rotation=(math.pi / 2, 0, math.radians(18)), bevel_width=0.04))
    parts.append(add_cylinder("StarCore", (0, 0, 2.32), 0.48, 0.38, 10, mat_primary, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
    # Side celebration fins
    for side in (-1, 1):
        parts.append(add_cube(f"Wing_{side}", (side * 0.95, 0, 1.55), (0.28, 0.22, 1.25), mat_primary, 0.04, 2, rotation=(0, side * math.radians(-18), 0)))
    return parts


def build_hex_pot(spec):
    mat_primary = make_material("HexMatte", spec.get("primary_hex", "#3D6B59"), roughness=0.52, metallic=0.08)
    mat_accent = make_material("HexBrass", spec.get("accent_hex", "#DDA15E"), roughness=0.30, metallic=0.55)
    mat_dark = make_material("HexTray", spec.get("dark_hex", "#262B31"), roughness=0.55, metallic=0.10)
    parts = []
    # Self-watering reservoir tray + side fill spout
    parts.append(add_cylinder("WaterTray", (0, 0, 0.24), 1.65, 0.48, 6, mat_dark, bevel_width=0.05))
    parts.append(add_cylinder("FillSpout", (1.42, 0, 0.46), 0.30, 0.56, 6, mat_accent, rotation=(0, math.radians(24), 0), bevel_width=0.03))
    # Tiered hexagonal outer walls with chamfered accent collar
    parts.append(add_cylinder("HexBodyLower", (0, 0, 1.15), 1.48, 1.38, 6, mat_primary, bevel_width=0.06))
    parts.append(add_cylinder("HexBand", (0, 0, 1.88), 1.54, 0.14, 6, mat_accent, bevel_width=0.025))
    parts.append(add_cylinder("HexBodyUpper", (0, 0, 2.38), 1.42, 0.88, 6, mat_primary, bevel_width=0.05))
    parts.append(add_cylinder("InnerRecess", (0, 0, 2.74), 1.12, 0.20, 6, mat_dark, bevel_width=0.02))
    # 6 vertical corner accent pillars for extra detail & grip
    for i in range(6):
        ang = (2.0 * math.pi * i) / 6.0
        parts.append(add_cylinder(f"HexPillar_{i}", (math.cos(ang) * 1.42, math.sin(ang) * 1.42, 1.62), 0.12, 2.15, 14, mat_accent, bevel_width=0.02))
    return parts


def build_wall_hook(spec):
    mat_primary = make_material("HookBody", spec.get("primary_hex", "#2A3647"), roughness=0.40, metallic=0.20)
    mat_accent = make_material("HookTip", spec.get("accent_hex", "#E6A13C"), roughness=0.28, metallic=0.60)
    mat_dark = make_material("HookPlate", spec.get("dark_hex", "#1D222B"), roughness=0.50, metallic=0.15)
    parts = []
    # Chamfered wall mounting backplate with twin screw bosses
    parts.append(add_cube("BackPlate", (0, 0.55, 1.65), (1.45, 0.34, 3.10), mat_dark, 0.08, 3))
    parts.append(add_cube("FrontFace", (0, 0.38, 1.65), (1.15, 0.14, 2.75), mat_primary, 0.05, 3))
    for z_boss in (2.68, 0.62):
        parts.append(add_cylinder(f"ScrewBoss_{z_boss}", (0, 0.28, z_boss), 0.24, 0.16, 20, mat_accent, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    # Main load-bearing hook arm + upturned retention tip + lower coat/key peg
    parts.append(add_cube("HookArm", (0, -0.35, 1.45), (0.62, 1.55, 0.44), mat_primary, 0.08, 3))
    parts.append(add_cube("HookUpturn", (0, -0.96, 1.95), (0.60, 0.38, 1.15), mat_primary, 0.08, 3, rotation=(math.radians(16), 0, 0)))
    parts.append(add_sphere("HookTipCap", (0, -1.10, 2.48), 0.32, mat_accent, 20, 14))
    parts.append(add_cylinder("LowerKeyPeg", (0, -0.18, 0.92), 0.18, 0.78, 18, mat_accent, rotation=(math.radians(72), 0, 0), bevel_width=0.02))
    return parts


def build_spiral_pot(spec):
    mat_primary = make_material("SpiralClay", spec.get("primary_hex", "#C86D51"), roughness=0.55, metallic=0.06)
    mat_accent = make_material("SpiralGold", spec.get("accent_hex", "#E9C46A"), roughness=0.32, metallic=0.45)
    mat_dark = make_material("SpiralBase", spec.get("dark_hex", "#2B2D42"), roughness=0.52, metallic=0.10)
    parts = []
    parts.append(add_cylinder("SpiralFoot", (0, 0, 0.18), 1.38, 0.36, 36, mat_dark, bevel_width=0.04))
    # Stacked rotated 10-sided rings creating a crisp helical twist silhouette
    for i in range(11):
        z = 0.48 + i * 0.23
        r = 1.24 + 0.16 * math.sin((i / 10.0) * math.pi)
        rot_z = math.radians(i * 11.0)
        parts.append(add_cylinder(f"TwistLayer_{i}", (0, 0, z), r, 0.26, 10, mat_primary, rotation=(0, 0, rot_z), bevel_width=0.03))
    parts.append(add_cylinder("SpiralRim", (0, 0, 2.94), 1.32, 0.18, 36, mat_accent, bevel_width=0.04))
    parts.append(add_cylinder("SpiralWell", (0, 0, 2.90), 1.04, 0.22, 24, mat_dark, bevel_width=0.02))
    return parts


def build_shadow_caddy(spec):
    mat_primary = make_material("CaddySlate", spec.get("primary_hex", "#253243"), roughness=0.44, metallic=0.22)
    mat_accent = make_material("CaddyCopper", spec.get("accent_hex", "#E09F3E"), roughness=0.28, metallic=0.68)
    mat_dark = make_material("CaddyBase", spec.get("dark_hex", "#1B2028"), roughness=0.55, metallic=0.15)
    parts = []
    # Stepped circular coaster base + crescent shadow fin array
    parts.append(add_cylinder("CaddyPlinth", (0, 0, 0.20), 1.82, 0.40, 36, mat_dark, bevel_width=0.04))
    parts.append(add_cylinder("CaddyTrim", (0, 0, 0.43), 1.66, 0.08, 36, mat_accent, bevel_width=0.015))
    # 10 radial vertical shadow fins around rear 220-degree arc
    for i in range(10):
        ang = math.radians(-20 + i * 24)
        x = math.cos(ang) * 1.28
        y = math.sin(ang) * 1.28
        h = 1.15 + 0.95 * math.sin((i / 9.0) * math.pi)
        parts.append(add_cube(f"ShadowFin_{i}", (x, y, 0.46 + h * 0.5), (0.14, 0.52, h), mat_primary, 0.025, 2, rotation=(0, 0, ang)))
    # Front pen cup / tea-light cradle
    parts.append(add_cylinder("FrontCup", (0, -0.42, 0.95), 0.78, 1.04, 24, mat_primary, bevel_width=0.04))
    parts.append(add_cylinder("FrontCupRim", (0, -0.42, 1.48), 0.82, 0.10, 24, mat_accent, bevel_width=0.02))
    parts.append(add_cylinder("FrontCupWell", (0, -0.42, 1.45), 0.62, 0.14, 24, mat_dark, bevel_width=0.015))
    return parts


def build_sundial_slim(spec):
    """Simplified ultra-thin, low-filament sundial (prints fast & cheaply at home)."""
    mat_primary = make_material("SlimDial", spec.get("primary_hex", "#2A3647"), roughness=0.45, metallic=0.22)
    mat_accent = make_material("SlimBrass", spec.get("accent_hex", "#E6A13C"), roughness=0.28, metallic=0.65)
    parts = []
    # Ultra-thin flat dial disc (low filament usage!)
    parts.append(add_cylinder("SlimPlate", (0, 0, 0.08), 1.65, 0.16, 48, mat_primary, bevel_width=0.02))
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_cube(f"SlimTick_{i}", (math.cos(ang) * 1.32, math.sin(ang) * 1.32, 0.18), (0.08, 0.24, 0.06), mat_accent, 0.01, 2, rotation=(0, 0, ang + math.pi / 2)))
    # Minimalist thin gnomon fin
    parts.append(add_cube("SlimGnomon", (0, 0.12, 0.95), (0.09, 1.15, 1.65), mat_accent, 0.02, 2, rotation=(math.radians(30), 0, 0)))
    return parts


def build_organic_vase(spec):
    """Fluid organic wave-ribbed sculptural vase / desk pot."""
    mat_primary = make_material("OrgCeramic", spec.get("primary_hex", "#D9C5B2"), roughness=0.52, metallic=0.06)
    mat_accent = make_material("OrgRim", spec.get("accent_hex", "#B07D62"), roughness=0.42, metallic=0.18)
    parts = []
    # Smooth organic stacked undulating rings with gentle sinusoidal swell
    for i in range(16):
        t = i / 15.0
        z = 0.14 + i * 0.19
        r = 1.05 + 0.42 * math.sin(t * math.pi) + 0.12 * math.sin(t * math.pi * 3.0)
        rot_z = math.radians(i * 9.0)
        parts.append(add_cylinder(f"WaveRing_{i}", (0, 0, z), r, 0.24, 24, mat_primary, rotation=(0, 0, rot_z), bevel_width=0.04))
    parts.append(add_cylinder("OrganicLip", (0, 0, 3.16), 1.08, 0.16, 36, mat_accent, bevel_width=0.04))
    return parts


def build_organic_lotus(spec):
    """Organic blooming lotus bowl / jewelry & tea-light dish."""
    mat_primary = make_material("LotusPetal", spec.get("primary_hex", "#E8B4B8"), roughness=0.48, metallic=0.08)
    mat_accent = make_material("LotusCore", spec.get("accent_hex", "#E6A13C"), roughness=0.30, metallic=0.55)
    parts = []
    parts.append(add_cylinder("LotusBase", (0, 0, 0.14), 1.05, 0.28, 36, mat_accent, bevel_width=0.04))
    # Outer ring of 12 curved lotus petals + inner ring of 8 petals
    for ring, (count, rad, tilt, scale_p, z_off) in enumerate([(12, 1.15, 52, (0.48, 0.95, 0.18), 0.56), (8, 0.78, 36, (0.38, 0.74, 0.16), 0.72)]):
        for i in range(count):
            ang = (2.0 * math.pi * i) / count + (ring * math.pi / count)
            x = math.cos(ang) * rad
            y = math.sin(ang) * rad
            parts.append(
                add_sphere(
                    f"Petal_{ring}_{i}",
                    (x, y, z_off),
                    0.55,
                    mat_primary,
                    segments=16,
                    rings=10,
                    scale=scale_p,
                )
            )
            parts[-1].rotation_euler = Euler((math.radians(tilt), 0, ang - math.pi / 2), "XYZ")
            bpy.context.view_layer.objects.active = parts[-1]
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    parts.append(add_sphere("LotusCenter", (0, 0, 0.42), 0.45, mat_accent, 20, 12, scale=(1, 1, 0.55)))
    return parts


def build_cricket_player(spec):
    """High-poly realistic cricket batter figurine (~160k-210k tris) with sculpted human face behind open helmet grill, ribbed pads & English willow bat."""
    mat_jersey = make_material("Jersey", spec.get("primary_hex", "#1D4ED8"), roughness=0.45, metallic=0.06)
    mat_accent = make_material("JerseyTrim", spec.get("accent_hex", "#FACC15"), roughness=0.32, metallic=0.28)
    mat_pad = make_material("PadsWhite", "#ECEFF4", roughness=0.48, metallic=0.04)
    mat_bat = make_material("WillowBat", "#D4A373", roughness=0.52, metallic=0.04)
    mat_base = make_material("PitchBase", spec.get("dark_hex", "#1E2F23"), roughness=0.62, metallic=0.06)
    mat_skin = make_material("PlayerSkin", spec.get("skin_hex", "#C68B59"), roughness=0.42, metallic=0.02, subsurface=0.14)
    mat_hair = make_material("PlayerHair", "#1A1614", roughness=0.58, metallic=0.04)
    mat_eye = make_material("PlayerEye", "#F8FAFC", roughness=0.18, metallic=0.0)
    mat_iris = make_material("PlayerIris", "#231914", roughness=0.15, metallic=0.05)

    parts = []
    # Engraved stadium pitch pedestal
    parts.append(add_cylinder("PitchBase", (0, 0, 0.16), 1.46, 0.32, 24, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("PitchTrim", (0, 0, 0.34), 1.28, 0.08, 24, mat_accent, bevel_width=0.015))
    top_z = 0.38

    # Silky-smooth Bal-Roop Chubby Kid Head & Neck (raised helmet reveals sparkling eyes & warm smile!)
    hz = top_z + 2.94
    skin_hex, blush_hex, lip_hex, hair_hex, _ = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("PlayerSkin", spec.get("skin_hex", skin_hex), roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("PlayerBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("PlayerLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("PlayerHair", "#1E1613", roughness=0.52, metallic=0.04)
    skin_parts = []
    detail_parts = []
    _add_sculpted_human_anatomy(
        skin_parts,
        detail_parts,
        top_z,
        hz,
        head_r=0.54,
        mat_skin=mat_skin,
        mat_hair=mat_hair,
        mat_eye=mat_eye,
        mat_iris=mat_iris,
        mat_gold=None,
        beard=False,
        tilak=False,
        earrings=False,
        athletic_build=1.0,
        arm_pose="heroic",
        include_torso=False,
        mat_blush=mat_blush,
        mat_lip=mat_lip,
        chubby_kid=True,
    )
    parts.append(_voxel_sculpt_fuse(skin_parts, "CricketPlayerNeckSculpt", mat_skin, voxel_size=0.020, smooth_iters=2))
    parts.extend(detail_parts)

    # Legs with ribbed batting pads, knee rolls & spiked cricket boots
    for side in (-1, 1):
        sx = side * 0.36
        parts.append(add_cube(f"Boot_{side}", (sx, -0.10, top_z + 0.14), (0.42, 0.72, 0.28), mat_pad, 0.05, 3))
        parts.append(add_cylinder(f"PadCore_{side}", (sx, -0.06, top_z + 0.70), 0.24, 0.92, 20, mat_pad, bevel_width=0.04))
        for r_i in range(4):
            parts.append(add_cylinder(f"PadRib_{side}_{r_i}", (sx, -0.24, top_z + 0.44 + r_i * 0.20), 0.07, 0.36, 14, mat_pad, rotation=(0, math.pi / 2, 0), bevel_width=0.015))
        parts.append(add_sphere(f"PadKnee_{side}", (sx, -0.26, top_z + 1.06), 0.18, mat_accent, 18, 12, scale=(1.15, 0.62, 0.88)))

    # Sculpted athletic jersey torso & sleeves fused organically (zero skin clipping!)
    jersey_parts = [
        add_sphere("JerseyChest", (0, 0.0, top_z + 1.88), 0.56, mat_jersey, 28, 18, scale=(1.08, 0.72, 1.02)),
        add_sphere("JerseyWaist", (0, 0.0, top_z + 1.42), 0.48, mat_jersey, 24, 16, scale=(1.02, 0.68, 0.92)),
    ]
    for side in (-1, 1):
        jersey_parts.append(add_sphere(f"JerseyShoulder_{side}", (side * 0.58, 0.0, top_z + 2.04), 0.23, mat_jersey, 20, 14))
        sleeve_end = (side * 0.72, -0.06, top_z + 1.72)
        jersey_parts.append(_add_limb_segment(f"JerseySleeve_{side}", (side * 0.58, 0.0, top_z + 2.04), sleeve_end, 0.19, 0.155, mat_jersey, segments=18))
    parts.append(_voxel_sculpt_fuse(jersey_parts, "CricketJerseySculpt", mat_jersey, voxel_size=0.017, smooth_iters=3))
    parts.append(add_cube("JerseyStripe", (0, -0.44, top_z + 1.86), (0.84, 0.08, 0.18), mat_accent, 0.025, 2))
    parts.append(add_cylinder("JerseyCollar", (0, 0, top_z + 2.34), 0.34, 0.14, 24, mat_accent, bevel_width=0.02))

    # Connected forearms & gloves — classic batting stance gripping the English willow bat handle cleanly!
    # Left arm (-1) crosses forward to lower grip; right arm (+1) grips upper handle (zero floating glove!)
    grip_hi = (0.34, -0.46, top_z + 1.56)
    grip_lo = (0.28, -0.46, top_z + 1.36)
    l_elbow = (-0.72, -0.10, top_z + 1.66)
    r_elbow = (0.74, -0.10, top_z + 1.68)
    parts.append(_add_limb_segment("ForearmSkin_L", (-0.72, -0.06, top_z + 1.72), l_elbow, 0.14, 0.125, mat_skin))
    parts.append(_add_limb_segment("ForearmSkin_L2", l_elbow, grip_lo, 0.125, 0.105, mat_skin))
    parts.append(_add_limb_segment("ForearmSkin_R", (0.72, -0.06, top_z + 1.72), r_elbow, 0.14, 0.125, mat_skin))
    parts.append(_add_limb_segment("ForearmSkin_R2", r_elbow, grip_hi, 0.125, 0.105, mat_skin))
    parts.append(add_sphere("Glove_L", grip_lo, 0.145, mat_pad, 20, 14, scale=(1.05, 1.15, 0.92)))
    parts.append(add_sphere("Glove_R", grip_hi, 0.145, mat_pad, 20, 14, scale=(1.05, 1.15, 0.92)))
    # Padded wrist cuffs connecting forearms flush into gloves
    parts.append(add_cylinder("GloveCuff_L", (-0.06, -0.34, top_z + 1.44), 0.115, 0.14, 16, mat_accent, rotation=(math.radians(78), 0, math.radians(-58))))
    parts.append(add_cylinder("GloveCuff_R", (0.52, -0.32, top_z + 1.60), 0.115, 0.14, 16, mat_accent, rotation=(math.radians(74), 0, math.radians(52))))

    # Contoured English willow cricket bat held firmly by BOTH gloved hands
    parts.append(add_cylinder("BatHandle", (0.31, -0.46, top_z + 1.54), 0.062, 0.68, 18, mat_base, rotation=(0, math.radians(-10), 0), bevel_width=0.01))
    for g_i in range(6):
        t = g_i / 5.0
        parts.append(add_cylinder(f"BatGrip_{g_i}", (0.27 + t * 0.07, -0.46, top_z + 1.30 + t * 0.44), 0.072, 0.036, 16, mat_accent, rotation=(0, math.radians(-10), 0)))
    parts.append(add_cube("BatShoulder", (0.40, -0.46, top_z + 1.16), (0.26, 0.13, 0.22), mat_bat, 0.04, 2, rotation=(0, math.radians(-10), 0)))
    parts.append(add_cube("BatBlade", (0.46, -0.46, top_z + 0.64), (0.34, 0.14, 1.16), mat_bat, 0.04, 3, rotation=(0, math.radians(-10), 0)))
    parts.append(add_cube("BatSpine", (0.46, -0.37, top_z + 0.64), (0.14, 0.09, 1.04), mat_bat, 0.025, 3, rotation=(0, math.radians(-10), 0)))

    # High-sitting open-face cricket helmet + wider curved grill anchored into BOTH ear guards (frames chubby kid face cleanly!)
    parts.append(add_sphere("HelmetShell", (0, 0.12, hz + 0.44), 0.72, mat_jersey, 36, 24, scale=(1.05, 1.04, 0.72)))
    parts.append(add_cube("HelmetPeak", (0, -0.58, hz + 0.42), (0.94, 0.36, 0.075), mat_accent, 0.025, 2, rotation=(math.radians(6), 0, 0)))
    for side in (-1, 1):
        parts.append(add_cube(f"HelmetGuard_{side}", (side * 0.68, -0.06, hz - 0.12), (0.11, 0.42, 0.56), mat_jersey, 0.025, 2))
    for gz in (-0.22, -0.37):
        arc_pts = [
            (-0.68, -0.14, hz + gz),
            (-0.60, -0.48, hz + gz),
            (-0.30, -0.71, hz + gz),
            (0.0, -0.76, hz + gz),
            (0.30, -0.71, hz + gz),
            (0.60, -0.48, hz + gz),
            (0.68, -0.14, hz + gz),
        ]
        parts.append(_add_swept_tube(f"GrillBar_{gz:.2f}", arc_pts, [0.018] * len(arc_pts), mat_pad, segments=10))
    for vx, vy in [(0.0, -0.76), (-0.38, -0.66), (0.38, -0.66)]:
        top_z_g = hz + 0.40 if vx == 0.0 else hz - 0.18
        parts.append(_add_limb_segment(f"GrillV_{vx:.2f}", (vx, vy, hz - 0.38), (vx, vy + (0.16 if vx == 0 else 0), top_z_g), 0.015, 0.015, mat_pad, segments=8))
    return parts


def build_torii_lantern(spec):
    """Miniature Japanese Torii Gate & Zen bonsai tray plinth."""
    mat_vermilion = make_material("ToriiRed", spec.get("primary_hex", "#C13B2A"), roughness=0.42, metallic=0.10)
    mat_accent = make_material("ToriiDark", spec.get("accent_hex", "#1F242D"), roughness=0.48, metallic=0.18)
    mat_base = make_material("StoneBase", spec.get("dark_hex", "#4A525A"), roughness=0.68, metallic=0.05)
    parts = []
    parts.append(add_cube("ZenBase", (0, 0, 0.16), (3.1, 1.35, 0.32), mat_base, 0.06, 3))
    # Twin Torii pillars + stone plinth collars
    for side in (-1, 1):
        parts.append(add_cylinder(f"PillarFoot_{side}", (side * 0.92, 0, 0.48), 0.24, 0.36, 16, mat_accent, bevel_width=0.03))
        parts.append(add_cylinder(f"Pillar_{side}", (side * 0.92, 0, 1.65), 0.16, 2.35, 20, mat_vermilion, bevel_width=0.02))
    # Lower tie beam (Nuki) + Upper lintel (Kasagi) + center plaque
    parts.append(add_cube("NukiBeam", (0, 0, 2.28), (2.65, 0.22, 0.20), mat_vermilion, 0.03, 2))
    parts.append(add_cube("CenterPlaque", (0, 0, 2.52), (0.34, 0.18, 0.44), mat_accent, 0.02, 2))
    parts.append(add_cube("KasagiLower", (0, 0, 2.76), (3.15, 0.34, 0.20), mat_vermilion, 0.04, 2))
    parts.append(add_cube("KasagiCap", (0, 0, 2.94), (3.45, 0.42, 0.16), mat_accent, 0.04, 2))
    return parts


def build_gyro_fidget(spec):
    """Print-in-place style concentric gyroscopic fidget rings with radial clearance."""
    mat_primary = make_material("GyroRingA", spec.get("primary_hex", "#2B4C7E"), roughness=0.35, metallic=0.30)
    mat_accent = make_material("GyroRingB", spec.get("accent_hex", "#E6A13C"), roughness=0.28, metallic=0.65)
    parts = []
    # 4 concentric chamfered rings + center spinner core
    radii = [1.80, 1.38, 0.98, 0.60]
    for idx, r in enumerate(radii):
        mat = mat_primary if idx % 2 == 0 else mat_accent
        bpy.ops.mesh.primitive_torus_add(
            major_radius=r, minor_radius=0.14, major_segments=48, minor_segments=16, location=(0, 0, 0.24)
        )
        obj = bpy.context.active_object
        obj.name = f"GyroRing_{idx}"
        obj.scale = (1.0, 1.0, 1.65)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        assign_mat(obj, mat)
        set_smooth(obj, True)
        parts.append(obj)
    parts.append(add_sphere("GyroCore", (0, 0, 0.24), 0.32, mat_accent, 24, 16))
    return parts


def build_temple_diya(spec):
    """Indian Heritage Lotus Pedestal & Festive Tea-Light Diya Lamp."""
    mat_brass = make_material("HeritageBrass", spec.get("accent_hex", "#D9A441"), roughness=0.26, metallic=0.72)
    mat_terracotta = make_material("HeritageClay", spec.get("primary_hex", "#B55D3C"), roughness=0.48, metallic=0.12)
    mat_base = make_material("HeritagePlinth", spec.get("dark_hex", "#2B2420"), roughness=0.52, metallic=0.15)
    parts = []
    # Stepped lotus pedestal base
    parts.append(add_cylinder("DiyaFoot", (0, 0, 0.16), 1.45, 0.32, 12, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("DiyaStem", (0, 0, 0.56), 0.55, 0.56, 24, mat_brass, bevel_width=0.03))
    parts.append(add_cylinder("DiyaBowl", (0, 0, 1.02), 1.28, 0.44, 36, mat_terracotta, bevel_width=0.06))
    parts.append(add_cylinder("DiyaWell", (0, 0, 1.18), 0.96, 0.22, 36, mat_brass, bevel_width=0.02))
    # 12 decorative scalloped lotus petals around rim + pointed diya spout
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_sphere(f"DiyaPetal_{i}", (math.cos(ang) * 1.28, math.sin(ang) * 1.28, 1.06), 0.26, mat_brass, 14, 10, scale=(0.8, 1.2, 0.6)))
    parts.append(add_cube("DiyaSpout", (0, -1.42, 1.10), (0.48, 0.68, 0.26), mat_brass, 0.05, 2))
    return parts


def build_castle_tower(spec):
    """Modular tabletop castle watchtower with battlements & arched doorway."""
    mat_stone = make_material("CastleStone", spec.get("primary_hex", "#6B7280"), roughness=0.68, metallic=0.05)
    mat_roof = make_material("CastleRoof", spec.get("accent_hex", "#2B4C7E"), roughness=0.45, metallic=0.12)
    mat_trim = make_material("CastleTrim", spec.get("dark_hex", "#374151"), roughness=0.62, metallic=0.08)
    parts = []
    parts.append(add_cylinder("TowerPlinth", (0, 0, 0.22), 1.48, 0.44, 12, mat_trim, bevel_width=0.04))
    parts.append(add_cylinder("TowerShaft", (0, 0, 1.55), 1.18, 2.35, 16, mat_stone, bevel_width=0.04))
    parts.append(add_cube("TowerDoor", (0, -1.14, 0.85), (0.58, 0.22, 0.88), mat_trim, 0.05, 2))
    parts.append(add_cylinder("ParapetRing", (0, 0, 2.84), 1.36, 0.34, 16, mat_stone, bevel_width=0.04))
    # 8 crenellation merlons around top battlement
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        parts.append(add_cube(f"Merlon_{i}", (math.cos(ang) * 1.18, math.sin(ang) * 1.18, 3.16), (0.38, 0.34, 0.36), mat_stone, 0.03, 2, rotation=(0, 0, ang)))
    parts.append(add_cylinder("InnerRoof", (0, 0, 3.12), 0.92, 0.22, 16, mat_roof, bevel_width=0.03))
    return parts


def build_pan_flute(spec):
    """Pocket 5-tube pentatonic pan flute with stepped closed-end acoustic pipes & binding bar."""
    mat_primary = make_material("FluteBody", spec.get("primary_hex", "#B55D3C"), roughness=0.42, metallic=0.12)
    mat_accent = make_material("FluteBand", spec.get("accent_hex", "#D9A441"), roughness=0.28, metallic=0.62)
    mat_dark = make_material("FluteMouth", spec.get("dark_hex", "#262B31"), roughness=0.45, metallic=0.20)
    parts = []
    # 5 stepped pentatonic pipe heights (C5-D5-E5-G5-A5 ratio feel)
    heights = [3.10, 2.72, 2.38, 2.02, 1.72]
    top_z = 3.10
    for i, h in enumerate(heights):
        x = (i - 2) * 0.56
        zc = top_z - h * 0.5
        # Outer pipe body + bottom closed plug + top lip collar
        parts.append(add_cylinder(f"Pipe_{i}", (x, 0, zc), 0.24, h, 24, mat_primary, bevel_width=0.025))
        parts.append(add_cylinder(f"PipeCap_{i}", (x, 0, top_z - h + 0.08), 0.26, 0.16, 24, mat_dark, bevel_width=0.02))
        parts.append(add_cylinder(f"PipeLip_{i}", (x, 0, top_z + 0.03), 0.26, 0.08, 24, mat_accent, bevel_width=0.015))
    # Twin decorative binding rails across all 5 tubes
    parts.append(add_cube("BindTop", (0, 0, top_z - 0.52), (2.92, 0.58, 0.24), mat_accent, 0.04, 2))
    parts.append(add_cube("BindMid", (0, 0, top_z - 1.28), (2.92, 0.56, 0.20), mat_dark, 0.04, 2))
    # Flat bottom display foot for vertical support-free printing
    parts.append(add_cube("FluteStandFoot", (-0.56, 0, 0.12), (1.72, 0.72, 0.24), mat_dark, 0.04, 2))
    return parts


def build_acoustic_horn(spec):
    """Passive acoustic smartphone gramophone amplifier dock (zero batteries)."""
    mat_primary = make_material("HornBody", spec.get("primary_hex", "#2B3A4A"), roughness=0.40, metallic=0.18)
    mat_accent = make_material("HornBell", spec.get("accent_hex", "#D9A441"), roughness=0.26, metallic=0.70)
    mat_dark = make_material("HornDock", spec.get("dark_hex", "#1B2028"), roughness=0.52, metallic=0.15)
    parts = []
    # Weighted acoustic dock base with phone slot
    parts.append(add_cube("DockBase", (0, 0.35, 0.32), (2.50, 1.85, 0.64), mat_dark, 0.08, 3))
    parts.append(add_cube("DockCradleBack", (0, 0.92, 0.96), (2.30, 0.36, 0.88), mat_primary, 0.06, 3))
    parts.append(add_cube("DockCradleFront", (0, 0.12, 0.78), (2.30, 0.26, 0.42), mat_accent, 0.05, 3))
    # Flaring stepped gramophone horn bell projecting forward
    bell_steps = [
        (0.0, 0.55, 0.44, 0.46),
        (-0.42, 0.72, 0.62, 0.50),
        (-0.88, 0.95, 0.88, 0.52),
        (-1.34, 1.18, 1.18, 0.50),
    ]
    for i, (y, z, r, d) in enumerate(bell_steps):
        mat = mat_accent if i == len(bell_steps) - 1 else mat_primary
        parts.append(add_cylinder(f"HornSeg_{i}", (0, y, z), r, d, 32, mat, rotation=(math.radians(74), 0, 0), bevel_width=0.04))
    parts.append(add_cylinder("HornRim", (0, -1.56, 1.26), 1.26, 0.14, 36, mat_accent, rotation=(math.radians(74), 0, 0), bevel_width=0.03))
    return parts


def build_kalimba_body(spec):
    """Palm-sized mini thumb-kalimba acoustic resonator box with bridge & sound-hole rim."""
    mat_primary = make_material("KalimbaWood", spec.get("primary_hex", "#7C4D32"), roughness=0.48, metallic=0.10)
    mat_accent = make_material("KalimbaBrass", spec.get("accent_hex", "#E6A13C"), roughness=0.28, metallic=0.68)
    mat_dark = make_material("KalimbaBridge", spec.get("dark_hex", "#231F20"), roughness=0.45, metallic=0.25)
    parts = []
    # Ergonomic rounded palm soundbox
    parts.append(add_cube("SoundBox", (0, 0, 0.42), (2.40, 2.95, 0.84), mat_primary, 0.22, 4))
    parts.append(add_cube("TopDeck", (0, 0, 0.82), (2.15, 2.68, 0.12), mat_primary, 0.04, 2))
    # Front acoustic sound-hole bezel
    parts.append(add_cylinder("SoundHoleRing", (0, -0.35, 0.88), 0.56, 0.12, 32, mat_accent, bevel_width=0.025))
    parts.append(add_cylinder("SoundHoleInner", (0, -0.35, 0.86), 0.42, 0.14, 28, mat_dark, bevel_width=0.015))
    # Upper tine bridge bar, saddle & 7 decorative tine slots
    parts.append(add_cube("BridgeBase", (0, 0.86, 0.94), (1.88, 0.34, 0.20), mat_dark, 0.03, 2))
    parts.append(add_cylinder("SaddleRod", (0, 0.56, 0.94), 0.08, 1.84, 16, mat_accent, rotation=(0, math.pi / 2, 0), bevel_width=0.015))
    for i in range(7):
        x = (i - 3) * 0.24
        tine_len = 0.95 - abs(i - 3) * 0.12
        parts.append(add_cube(f"TineGuide_{i}", (x, 0.86 - tine_len * 0.45, 1.04), (0.12, tine_len, 0.05), mat_accent, 0.01, 1))
    return parts


def build_flexi_dragon(spec):
    """Complex micro-detailed articulated-style Mech-Dragon printable toy (12 spine segments, wings & horned head)."""
    mat_primary = make_material("DragonArmor", spec.get("primary_hex", "#8B1E24"), roughness=0.36, metallic=0.28)
    mat_accent = make_material("DragonGold", spec.get("accent_hex", "#E6A13C"), roughness=0.26, metallic=0.72)
    mat_dark = make_material("DragonUnder", spec.get("dark_hex", "#1C2028"), roughness=0.48, metallic=0.30)
    parts = []

    # 12 curved S-shaped articulated body segments tapering toward tail
    num_segs = 12
    for i in range(num_segs):
        t = i / (num_segs - 1)
        y = -2.2 + i * 0.62
        x = math.sin(t * math.pi * 1.45) * 0.68
        scale_w = 0.78 * (1.0 - 0.62 * t)
        scale_h = 0.62 * (1.0 - 0.58 * t)
        z = scale_h * 0.52 + 0.06
        # Armored dorsal scale block + interlocking hinge pin + twin dorsal spines
        parts.append(add_cube(f"SegBody_{i}", (x, y, z), (scale_w, 0.52, scale_h), mat_primary, 0.08 * (1 - 0.4 * t), 3))
        parts.append(add_cube(f"SegBelly_{i}", (x, y, z * 0.42), (scale_w * 0.86, 0.46, scale_h * 0.36), mat_dark, 0.04, 2))
        parts.append(add_cube(f"SegSpine_{i}", (x, y, z + scale_h * 0.58), (0.12 * (1 - 0.3 * t), 0.30, 0.38 * (1 - 0.5 * t)), mat_accent, 0.02, 2, rotation=(math.radians(-22), 0, 0)))
        if i < num_segs - 1:
            parts.append(add_cylinder(f"HingePin_{i}", (x, y + 0.31, z * 0.85), 0.14 * (1 - 0.4 * t), scale_w * 0.72, 16, mat_dark, rotation=(0, math.pi / 2, 0), bevel_width=0.015))
        # Side armor rivets on chest/torso segments
        if i < 6:
            for side in (-1, 1):
                parts.append(add_sphere(f"SegRivet_{i}_{side}", (x + side * (scale_w * 0.48), y, z + 0.04), 0.055, mat_accent, 12, 8))

    # Tail blade tip
    tx = math.sin(1.45 * math.pi) * 0.68
    parts.append(add_cube("TailBlade", (tx, -2.2 + num_segs * 0.62, 0.24), (0.48, 0.62, 0.14), mat_accent, 0.03, 2, rotation=(0, 0, math.radians(45))))

    # 4 Clawed legs anchored firmly to build plate
    for idx, (ly, sx_off) in enumerate([(-1.25, 0.62), (0.65, 0.52)]):
        for side in (-1, 1):
            lx = side * sx_off
            parts.append(add_cube(f"LegUpper_{idx}_{side}", (lx, ly, 0.32), (0.28, 0.36, 0.42), mat_dark, 0.05, 2))
            parts.append(add_cube(f"Foot_{idx}_{side}", (lx + side * 0.12, ly - 0.08, 0.12), (0.36, 0.48, 0.22), mat_primary, 0.04, 2))
            for claw in (-0.11, 0.0, 0.11):
                parts.append(add_cube(f"Claw_{idx}_{side}_{claw}", (lx + side * 0.12 + claw, ly - 0.34, 0.09), (0.07, 0.18, 0.12), mat_accent, 0.015, 1))

    # Swept mechanical layered wings (left & right)
    for side in (-1, 1):
        parts.append(add_cube(f"WingRoot_{side}", (side * 0.55, -0.95, 0.72), (0.32, 0.42, 0.28), mat_dark, 0.04, 2))
        for w in range(4):
            wx = side * (0.95 + w * 0.44)
            wy = -0.82 + w * 0.28
            wz = 0.88 + w * 0.18
            parts.append(add_cube(f"WingFeather_{side}_{w}", (wx, wy, wz), (0.58, 0.28, 0.12), mat_primary if w % 2 == 0 else mat_accent, 0.025, 2, rotation=(math.radians(12), side * math.radians(-18), side * math.radians(-22))))

    # Sculpted horned dragon head (snout, jaw, twin horns, glowing eyes, cheek fins)
    hx, hy, hz = 0.0, -2.82, 0.62
    parts.append(add_cube("DragonSkull", (hx, hy, hz), (0.86, 0.88, 0.64), mat_primary, 0.12, 3))
    parts.append(add_cube("DragonSnout", (hx, hy - 0.56, hz - 0.06), (0.56, 0.58, 0.40), mat_primary, 0.08, 3))
    parts.append(add_cube("DragonJaw", (hx, hy - 0.48, hz - 0.28), (0.48, 0.54, 0.18), mat_dark, 0.04, 2))
    parts.append(add_cube("SnoutCrest", (hx, hy - 0.58, hz + 0.16), (0.16, 0.48, 0.14), mat_accent, 0.025, 2))
    for side in (-1, 1):
        parts.append(add_sphere(f"DragonEye_{side}", (side * 0.34, hy - 0.32, hz + 0.10), 0.11, mat_accent, 16, 12))
        parts.append(add_cylinder(f"DragonHorn_{side}", (side * 0.34, hy + 0.24, hz + 0.48), 0.09, 0.82, 16, mat_accent, rotation=(math.radians(-42), side * math.radians(18), 0), bevel_width=0.02))
        parts.append(add_cube(f"CheekFin_{side}", (side * 0.46, hy + 0.08, hz - 0.06), (0.14, 0.44, 0.18), mat_accent, 0.025, 2))
    return parts


def build_cinematic_legend(spec):
    """Ultra-detailed cinematic collector figurine with layered cape plates, dual shoulder cannons, energy blade & rune plinth."""
    # Start with full high-detail character core
    parts = build_character(spec)
    mat_primary = make_material("LegendArmor", spec.get("primary_hex", "#1E293B"), roughness=0.34, metallic=0.35)
    mat_accent = make_material("LegendGold", spec.get("accent_hex", "#E6A13C"), roughness=0.22, metallic=0.78)
    mat_dark = make_material("LegendCape", spec.get("dark_hex", "#11161F"), roughness=0.52, metallic=0.22)
    top_z = 0.42

    # 1. Flowing 5-panel sculpted armored cape behind shoulders
    for i in range(-2, 3):
        cx = i * 0.34
        cz = top_z + 1.48 - abs(i) * 0.06
        cy = 0.86 + abs(i) * 0.06
        parts.append(add_cube(f"CapePanel_{i}", (cx, cy, cz), (0.36, 0.14, 2.15), mat_dark if i % 2 == 0 else mat_primary, 0.035, 2, rotation=(math.radians(14), 0, math.radians(i * -6))))
        parts.append(add_cube(f"CapeTrim_{i}", (cx, cy + 0.16, top_z + 0.46), (0.34, 0.10, 0.18), mat_accent, 0.02, 2, rotation=(math.radians(14), 0, math.radians(i * -6))))

    # 2. Twin over-shoulder tactical wing-fins + vents
    for side in (-1, 1):
        parts.append(add_cube(f"ShoulderWing_{side}", (side * 1.15, 0.38, top_z + 3.02), (0.18, 0.62, 1.18), mat_accent, 0.03, 2, rotation=(math.radians(-18), side * math.radians(-24), 0)))
        parts.append(add_cylinder(f"ShoulderPod_{side}", (side * 0.96, 0.14, top_z + 2.86), 0.16, 0.48, 18, mat_dark, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))

    # 3. Heroic right-hand energy broadblade + left-hand crest buckler
    parts.append(add_cylinder("BladeHilt", (0.98, -0.32, top_z + 1.24), 0.08, 0.48, 14, mat_dark, rotation=(math.radians(78), 0, 0), bevel_width=0.015))
    parts.append(add_cube("BladeGuard", (0.98, -0.52, top_z + 1.28), (0.44, 0.12, 0.16), mat_accent, 0.025, 2))
    parts.append(add_cube("BladeEdge", (0.98, -1.24, top_z + 1.44), (0.10, 1.38, 0.28), mat_accent, 0.025, 2, rotation=(math.radians(-12), 0, 0)))
    parts.append(add_cylinder("BucklerPlate", (-1.18, -0.18, top_z + 1.72), 0.62, 0.12, 8, mat_primary, rotation=(0, math.pi / 2, 0), bevel_width=0.03))
    parts.append(add_cylinder("BucklerCrest", (-1.25, -0.18, top_z + 1.72), 0.34, 0.09, 6, mat_accent, rotation=(0, math.pi / 2, 0), bevel_width=0.02))

    # 4. Extra tiered rune plinth ring around base
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_cube(f"RuneBlock_{i}", (math.cos(ang) * 1.34, math.sin(ang) * 1.34, 0.16), (0.18, 0.12, 0.24), mat_accent, 0.02, 2, rotation=(0, 0, ang)))
    return parts


def _add_lotus_plinth(parts, mat_base, mat_gold):
    """Shared double-tier carved Padma (lotus) pedestal base for Indian heritage figurines."""
    parts.append(add_cylinder("LotusBaseBot", (0, 0, 0.16), 1.48, 0.32, 16, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("LotusBaseTop", (0, 0, 0.36), 1.26, 0.16, 32, mat_gold, bevel_width=0.025))
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        parts.append(add_sphere(f"PlinthPetalL_{i}", (math.cos(ang) * 1.26, math.sin(ang) * 1.26, 0.30), 0.21, mat_gold, 12, 8, scale=(0.72, 1.15, 0.50)))
        ang2 = ang + (math.pi / 16.0)
        parts.append(add_sphere(f"PlinthPetalU_{i}", (math.cos(ang2) * 1.08, math.sin(ang2) * 1.08, 0.40), 0.16, mat_gold, 10, 8, scale=(0.72, 1.05, 0.45)))
    return 0.44


def build_epic_archer(spec):
    """Adorable Bal-Roop (Chubby-Kid Face) Ramayana & Mahabharata Archer statue with golden Prabhavali arch, conical Mukuta, Vanamala garland & swept Kodanda bow."""
    skin_hex, blush_hex, lip_hex, hair_hex, is_elder = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("ArcherSkin", skin_hex, roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("ArcherBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("ArcherLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("ArcherHair", hair_hex, roughness=0.50, metallic=0.04)
    mat_bronze = make_temple_material("CholaBronze", "#C99658", "#2B1B0E", roughness=0.32, metallic=0.68)
    mat_robe = make_temple_material("TempleRobe", spec.get("primary_hex", "#B45309"), "#1E120A", roughness=0.40, metallic=0.32)
    mat_gold = make_temple_material("TempleGold", spec.get("accent_hex", "#EAB308"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("TemplePlinth", spec.get("dark_hex", "#2A1F18"), "#0D0906", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.14, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.84
    skin_parts = []
    detail_parts = []
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.52,
        mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_skin, mat_iris=mat_hair,
        mat_gold=mat_gold, beard=is_elder, tilak=True, earrings=True,
        athletic_build=1.02, arm_pose="archer", temple_sculpt=False,
        mat_blush=mat_blush, mat_lip=mat_lip, chubby_kid=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_skin, mat_gold, foot_y=-0.68, mat_nail=mat_skin)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicArcherBodySculpt", mat_skin, voxel_size=0.015, smooth_iters=2))
    parts.extend(detail_parts)

    # Sacred Vanamala garland + Yajnopavita thread + Kaustubha jewel + Keyura armlets
    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(_add_limb_segment("SacredThread", (-0.34, -0.26, tz + 2.24), (0.36, -0.32, tz + 1.32), 0.026, 0.026, mat_gold, segments=10))
    parts.append(add_sphere("KaustubhaJewel", (0, -0.38, tz + 2.02), 0.09, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("HaraBeads", (0, -0.04), 0.39, tz + 2.24, 22, 0.046, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Keyura_{side}", (side * 0.65, -0.10, tz + 1.88), 0.165, 0.10, 20, mat_gold, bevel_width=0.02))
        wrist_z = tz + 1.62 if side == -1 else tz + 1.46
        wrist_x = -0.76 if side == -1 else 0.64
        wrist_y = -0.40 if side == -1 else -0.32
        parts.append(add_cylinder(f"Kankana_{side}", (wrist_x, wrist_y, wrist_z), 0.135, 0.085, 20, mat_gold, bevel_width=0.02))

    # Carved quiver with fletched arrows seated behind right shoulder
    parts.append(add_cylinder("Quiver", (0.32, 0.44, tz + 1.88), 0.155, 1.06, 20, mat_dark, rotation=(math.radians(10), math.radians(-16), 0), bevel_width=0.02))
    for a in (-0.05, 0.0, 0.05):
        parts.append(add_cylinder(f"Arrow_{a}", (0.40 + a, 0.48, tz + 2.34), 0.028, 0.44, 12, mat_gold, rotation=(math.radians(10), math.radians(-16), 0)))

    # Continuous smooth swept recurve Kodanda / Gandiva Bow seated directly inside left hand grip!
    bx = -0.78
    bow_pts = [
        (bx, 0.08, tz + 2.86),
        (bx, -0.10, tz + 2.66),
        (bx, -0.26, tz + 2.34),
        (bx, -0.40, tz + 1.98),
        (bx, -0.43, tz + 1.62),
        (bx, -0.40, tz + 1.26),
        (bx, -0.26, tz + 0.90),
        (bx, -0.10, tz + 0.58),
        (bx, 0.08, tz + 0.38),
    ]
    bow_rads = [0.036, 0.050, 0.058, 0.064, 0.072, 0.064, 0.058, 0.050, 0.036]
    parts.append(_add_swept_tube("KodandaBow", bow_pts, bow_rads, mat_gold, segments=14))
    # Ornate bow grip wrap & carved lotus tip caps + continuous taut bowstring
    parts.append(add_cylinder("BowGripWrap", (bx, -0.43, tz + 1.62), 0.088, 0.24, 18, mat_robe, bevel_width=0.015))
    parts.append(add_sphere("BowTipTop", bow_pts[0], 0.062, mat_gold, 12, 10))
    parts.append(add_sphere("BowTipBot", bow_pts[-1], 0.062, mat_gold, 12, 10))
    parts.append(_add_limb_segment("BowString", bow_pts[0], bow_pts[-1], 0.018, 0.018, mat_gold, segments=8))

    _build_conical_kirita_mukuta(parts, hz + 0.14, 0.56, mat_gold)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.35, mat_bronze, mat_gold)
    return parts


def build_epic_mace(spec):
    """Adorable Bal-Roop (Chubby-Kid Face) Gada Warrior statue (Bal Hanuman / Bhima / Balarama) with golden Prabhavali arch, conical Mukuta & fluted Gada mace."""
    skin_hex, blush_hex, lip_hex, hair_hex, is_elder = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("MaceSkin", skin_hex, roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("MaceBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("MaceLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("MaceHair", hair_hex, roughness=0.50, metallic=0.04)
    mat_bronze = make_temple_material("MaceBronze", "#D29356", "#2B180B", roughness=0.32, metallic=0.68)
    mat_robe = make_temple_material("MaceRobe", spec.get("primary_hex", "#C2410C"), "#1E1008", roughness=0.40, metallic=0.32)
    mat_gold = make_temple_material("MaceGold", spec.get("accent_hex", "#F59E0B"), "#3B2206", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("MaceBase", spec.get("dark_hex", "#291810"), "#0D0805", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.14, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.86
    skin_parts = []
    detail_parts = []
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.54,
        mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_skin, mat_iris=mat_hair,
        mat_gold=mat_gold, beard=is_elder, tilak=True, earrings=True,
        athletic_build=1.12, arm_pose="heroic", temple_sculpt=False,
        mat_blush=mat_blush, mat_lip=mat_lip, chubby_kid=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_skin, mat_gold, foot_y=-0.68, mat_nail=mat_skin)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicMaceBodySculpt", mat_skin, voxel_size=0.015, smooth_iters=2))
    parts.extend(detail_parts)

    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_cylinder("SacredThread", (-0.04, -0.36, tz + 1.80), 0.028, 1.20, 12, mat_gold, rotation=(0, math.radians(-30), 0)))
    parts.append(add_sphere("MaceMedallion", (0, -0.42, tz + 2.04), 0.10, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("MaceGarland", (0, -0.06), 0.46, tz + 2.22, 22, 0.052, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Keyura_{side}", (side * 0.80, -0.04, tz + 1.94), 0.20, 0.12, 20, mat_gold, bevel_width=0.02))
        parts.append(add_cylinder(f"Wrist_{side}", (side * 0.82, -0.18, tz + 1.24), 0.18, 0.10, 20, mat_gold, bevel_width=0.02))

    # Fluted Gada Mace aligned directly through the right gripping hand down to the lotus plinth!
    gx, gy = 0.84, -0.29
    parts.append(_add_limb_segment("GadaShaft", (gx, gy, tz + 0.48), (gx, gy, tz + 2.02), 0.072, 0.062, mat_gold, segments=18))
    parts.append(add_sphere("GadaHead", (gx, gy, tz + 0.44), 0.38, mat_gold, 28, 18))
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_sphere(f"GadaFlute_{i}", (gx + math.cos(ang) * 0.32, gy + math.sin(ang) * 0.32, tz + 0.44), 0.10, mat_gold, 12, 10, scale=(0.78, 0.78, 2.15)))
    parts.append(add_cylinder("GadaCollar", (gx, gy, tz + 0.86), 0.20, 0.14, 20, mat_robe, bevel_width=0.02))
    parts.append(_add_lathe_profile("GadaPommel", [(0.11, 0.0), (0.14, 0.08), (0.08, 0.18), (0.0, 0.26)], mat_gold, segments=18, location=(gx, gy, tz + 2.00)))

    _build_conical_kirita_mukuta(parts, hz + 0.14, 0.58, mat_gold)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.35, mat_bronze, mat_gold)
    return parts


def build_epic_divine(spec):
    """Adorable Bal-Roop (Chubby-Kid Face) divine statue (Bal Krishna / Sita / Radha / Draupadi / Sages) with Prabhavali arch, Abhaya Mudra & Vanamala."""
    skin_hex, blush_hex, lip_hex, hair_hex, is_elder = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("DivSkin", skin_hex, roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("DivBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("DivLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("DivHair", hair_hex, roughness=0.50, metallic=0.04)
    mat_bronze = make_temple_material("DivBronze", "#CFA066", "#2A1C10", roughness=0.30, metallic=0.66)
    mat_robe = make_temple_material("DivRobe", spec.get("primary_hex", "#1D4ED8"), "#0F172A", roughness=0.38, metallic=0.32)
    mat_gold = make_temple_material("DivGold", spec.get("accent_hex", "#FACC15"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("DivBase", spec.get("dark_hex", "#1E293B"), "#0A0E14", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.20, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.84
    skin_parts = []
    detail_parts = []
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.52,
        mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_skin, mat_iris=mat_hair,
        mat_gold=mat_gold, beard=is_elder, tilak=True, earrings=True,
        athletic_build=0.96, arm_pose="divine", temple_sculpt=False,
        mat_blush=mat_blush, mat_lip=mat_lip, chubby_kid=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_skin, mat_gold, foot_y=-0.68, mat_nail=mat_skin)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicDivineBodySculpt", mat_skin, voxel_size=0.015, smooth_iters=2))
    parts.extend(detail_parts)

    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_sphere("DivMedallion", (0, -0.38, tz + 2.04), 0.095, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("DivNecklace", (0, -0.04), 0.40, tz + 2.24, 22, 0.048, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Bangle_{side}", (side * 0.58, -0.36, tz + 1.46), 0.14, 0.09, 18, mat_gold, bevel_width=0.015))
    parts.append(add_cylinder("CeremonialFlute", (0.10, -0.46, tz + 1.48), 0.050, 1.56, 18, mat_gold, rotation=(0, math.radians(78), math.radians(-8)), bevel_width=0.015))

    _build_conical_kirita_mukuta(parts, hz + 0.14, 0.56, mat_gold, crest_mat=mat_robe)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.35, mat_bronze, mat_gold)
    return parts


def build_epic_artifact(spec):
    """Sacred Ramayana & Mahabharata desk artifact miniature (Chakra / Gada / Temple Shikhara on Lotus Plinth)."""
    mat_primary = make_material("ArtBody", spec.get("primary_hex", "#B45309"), roughness=0.38, metallic=0.25)
    mat_gold = make_material("ArtGold", spec.get("accent_hex", "#F59E0B"), roughness=0.22, metallic=0.78)
    mat_dark = make_material("ArtBase", spec.get("dark_hex", "#231914"), roughness=0.52, metallic=0.15)
    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    # Stepped Nagara Temple Shikhara / Sacred Crest Spire
    for tier in range(6):
        s = 1.15 - tier * 0.15
        z = tz + 0.24 + tier * 0.42
        parts.append(add_cube(f"ShikharaTier_{tier}", (0, 0, z), (s * 1.4, s * 1.4, 0.44), mat_primary if tier % 2 == 0 else mat_gold, 0.05, 2))
    # Amalaka ribbed crown disc + Kalash finial seated flush into top tier
    parts.append(add_cylinder("Amalaka", (0, 0, tz + 2.60), 0.48, 0.28, 16, mat_gold, bevel_width=0.04))
    parts.append(add_sphere("KalashUrn", (0, 0, tz + 2.88), 0.26, mat_gold, 20, 14))
    parts.append(add_cylinder("KalashSpire", (0, 0, tz + 3.18), 0.08, 0.34, 12, mat_gold, bevel_width=0.015))
    return parts


def build_fullbody_mythic(spec):
    """Adorable Bal-Roop (Chubby-Kid Face) 4-arm & 2-arm Hindu deity statue with golden Prabhavali arch, conical Mukuta, Vanamala, silky-smooth sparkling eyes & Modak/Trishul."""
    skin_hex, blush_hex, lip_hex, hair_hex, is_elder = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("MythSkin", skin_hex, roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("MythBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("MythLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("MythHair", hair_hex, roughness=0.50, metallic=0.04)
    mat_bronze = make_temple_material("MythBronze", "#CC985A", "#2A1B0E", roughness=0.31, metallic=0.68)
    mat_robe = make_temple_material("MythRobe", spec.get("primary_hex", "#B45309"), "#1D1109", roughness=0.38, metallic=0.32)
    mat_gold = make_temple_material("MythGold", spec.get("accent_hex", "#F59E0B"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("MythBase", spec.get("dark_hex", "#1E1815"), "#0B0806", roughness=0.48, metallic=0.28)
    mat_ivory = make_temple_material("MythIvory", "#F4ECE0", "#8A7660", roughness=0.26, metallic=0.04)
    gloss_eye = make_material("GanGlossIris", "#161110", roughness=0.05, metallic=0.04)
    sparkle_w = make_material("GanSparkle", "#FFFFFF", roughness=0.04, metallic=0.0)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    slug = spec.get("id", "").lower()
    is_ganesha = "ganesh" in slug or "vinayak" in slug
    is_shiva = "shiva" in slug or "nataraj" in slug or "mahadev" in slug or "rudra" in slug
    is_four_arm = is_ganesha or is_shiva or any(k in slug for k in ("durga", "lakshmi", "saraswati", "vishnu", "narayana", "kali", "brahma"))

    _build_flared_sculpted_dhoti(parts, tz, height=1.22, mat_robe=mat_robe, mat_gold=mat_gold)
    hz = tz + 2.88
    skin_parts = []
    detail_parts = []

    if is_ganesha:
        # Refined realistic Bal-Ganesha sculpture: layered iris/pupil/eyelids + organic ringed S-trunk + golden Modak!
        gan_iris = make_material("GanIrisWarm", "#4B2B18", roughness=0.06, metallic=0.04)
        gan_pupil = make_material("GanPupilBlack", "#0C0908", roughness=0.03, metallic=0.02)
        gan_lid = make_material("GanLidDark", "#1F1613", roughness=0.40, metallic=0.02)
        detail_parts.append(add_sphere("GaneshaHead", (0, 0.0, hz), 0.62, mat_skin, 64, 48, scale=(1.06, 1.0, 0.98)))
        for s in (-1, 1):
            detail_parts.append(add_sphere(f"GaneshaCheek_{s}", (s * 0.36, -0.34, hz - 0.14), 0.24, mat_skin, 32, 22, scale=(1.04, 0.80, 0.86)))
            detail_parts.append(add_sphere(f"GaneshaBlush_{s}", (s * 0.44, -0.52, hz - 0.14), 0.10, mat_blush, 20, 14, scale=(1.18, 0.11, 0.66), rotation=(0, s * math.radians(-10), s * math.radians(24))))
            detail_parts.append(add_sphere(f"GaneshaEar_{s}", (s * 0.70, 0.06, hz - 0.02), 0.42, mat_skin, 32, 22, scale=(0.24, 0.74, 1.15), rotation=(0, s * math.radians(-16), s * math.radians(14))))
            detail_parts.append(add_sphere(f"GaneshaEarIn_{s}", (s * 0.71, -0.02, hz - 0.02), 0.28, mat_blush, 24, 18, scale=(0.20, 0.62, 0.95), rotation=(0, s * math.radians(-16), s * math.radians(14))))
            # Layered realistic eye (sclera + warm iris + pupil + dual catchlight + sculpted eyelids!)
            ex, ez = s * 0.26, hz + 0.11
            detail_parts.append(add_sphere(f"GaneshaEyeW_{s}", (ex, -0.515, ez), 0.116, mat_ivory, 28, 20, scale=(1.08, 0.46, 0.94)))
            detail_parts.append(add_sphere(f"GaneshaIris_{s}", (ex, -0.558, ez), 0.082, gan_iris, 24, 18, scale=(0.98, 0.28, 1.02)))
            detail_parts.append(add_sphere(f"GaneshaPupil_{s}", (ex, -0.574, ez), 0.048, gan_pupil, 20, 14, scale=(0.98, 0.24, 1.00)))
            detail_parts.append(add_sphere(f"GaneshaSparkle_{s}", (ex - 0.026, -0.588, ez + 0.030), 0.022, sparkle_w, 12, 8))
            detail_parts.append(add_sphere(f"GaneshaSparkleSm_{s}", (ex + 0.024, -0.586, ez - 0.024), 0.011, sparkle_w, 10, 8))
            detail_parts.append(_add_swept_tube(f"GanULid_{s}", [(ex - 0.11, -0.50, ez + 0.04), (ex, -0.545, ez + 0.10), (ex + 0.11, -0.50, ez + 0.04)], [0.020, 0.032, 0.020], mat_skin, segments=10))
            detail_parts.append(_add_swept_tube(f"GanLash_{s}", [(ex - 0.11, -0.525, ez + 0.035), (ex, -0.568, ez + 0.088), (ex + 0.11, -0.525, ez + 0.035)], [0.010, 0.017, 0.010], gan_lid, segments=10))
            detail_parts.append(_add_limb_segment(f"Tusk_{s}", (s * 0.19, -0.46, hz - 0.18), (s * 0.24, -0.68, hz - (0.36 if s == -1 else 0.25)), 0.052, 0.018, mat_ivory, segments=14))
        detail_parts.append(add_cube("GaneshaTilak", (0, -0.60, hz + 0.28), (0.048, 0.032, 0.16), mat_gold, 0.01, 2))
        # Continuous smooth S-curved tapering Bal-Ganesha trunk with subtle organic skin folds holding golden Modak!
        trunk_pts = [
            (0.0, -0.36, hz - 0.04),
            (0.0, -0.56, hz - 0.16),
            (0.0, -0.68, hz - 0.32),
            (-0.02, -0.71, hz - 0.50),
            (-0.09, -0.68, hz - 0.64),
            (-0.19, -0.60, hz - 0.68),
            (-0.26, -0.50, hz - 0.59),
        ]
        trunk_rads = [0.20, 0.168, 0.142, 0.120, 0.098, 0.080, 0.064]
        detail_parts.append(_add_swept_tube("GaneshaTrunk", trunk_pts, trunk_rads, mat_skin, segments=26))
        for ri, (rx, ry, rz, rr) in enumerate([(0.0, -0.60, hz - 0.21, 0.156), (0.0, -0.69, hz - 0.34, 0.132), (-0.01, -0.71, hz - 0.45, 0.116)]):
            detail_parts.append(add_sphere(f"TrunkFold_{ri}", (rx, ry, rz), rr, mat_skin, 20, 12, scale=(1.04, 0.88, 0.28)))
        detail_parts.append(add_sphere("GaneshaModak", (-0.24, -0.52, hz - 0.52), 0.092, mat_gold, 20, 16, scale=(1.0, 1.0, 1.25)))
        skin_parts.append(add_sphere("GaneshaBelly", (0, -0.10, tz + 1.54), 0.60, mat_skin, 28, 18, scale=(1.08, 0.86, 0.96)))
        skin_parts.append(add_sphere("GaneshaChest", (0, 0.0, tz + 2.02), 0.50, mat_skin, 24, 16, scale=(1.08, 0.72, 0.88)))
        for s in (-1, 1):
            sh_pt = (s * 0.52, -0.02, tz + 2.04)
            el_pt = (s * 0.74, -0.10, tz + 1.62)
            wr_pt = (s * 0.64, -0.34, tz + 1.82) if s == 1 else (s * 0.58, -0.38, tz + 1.48)
            skin_parts.append(add_sphere(f"GaneshaDeltoid_{s}", sh_pt, 0.20, mat_skin, 18, 12))
            skin_parts.append(_add_limb_segment(f"ArmUpperF_{s}", sh_pt, el_pt, 0.145, 0.125, mat_skin))
            skin_parts.append(add_sphere(f"ArmElbowF_{s}", el_pt, 0.125, mat_skin, 14, 10))
            skin_parts.append(_add_limb_segment(f"ArmForeF_{s}", el_pt, wr_pt, 0.120, 0.095, mat_skin))
            _add_sculpted_hand(skin_parts, f"HandF_{s}", wr_pt, s, mat_skin, scale=1.0, pose="blessing" if s == 1 else "grip", detail_parts=detail_parts, mat_nail=mat_skin)
            detail_parts.append(add_cylinder(f"BangleF_{s}", wr_pt, 0.128, 0.075, 16, mat_gold))
    else:
        _add_sculpted_human_anatomy(
            skin_parts, detail_parts, tz, hz, head_r=0.52,
            mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_skin, mat_iris=mat_hair,
            mat_gold=mat_gold, beard=is_elder, tilak=True, earrings=True,
            athletic_build=1.02, arm_pose="divine", temple_sculpt=False,
            mat_blush=mat_blush, mat_lip=mat_lip, chubby_kid=True,
        )

    if is_four_arm:
        for s in (-1, 1):
            sh_r = (s * 0.44, 0.12, tz + 2.08)
            el_r = (s * 0.88, 0.10, tz + 2.24)
            wr_r = (s * 0.96, -0.02, tz + 2.66)
            skin_parts.append(add_sphere(f"RearShoulder_{s}", sh_r, 0.16, mat_skin, 14, 10))
            skin_parts.append(_add_limb_segment(f"UpperDivArm_{s}", sh_r, el_r, 0.125, 0.108, mat_skin))
            skin_parts.append(add_sphere(f"UpperDivElbow_{s}", el_r, 0.112, mat_skin, 14, 10))
            skin_parts.append(_add_limb_segment(f"UpperDivFore_{s}", el_r, wr_r, 0.105, 0.088, mat_skin))
            _add_sculpted_hand(skin_parts, f"UpperHand_{s}", wr_r, s, mat_skin, scale=0.92, pose="blessing", detail_parts=detail_parts, mat_nail=mat_skin)
            detail_parts.append(add_cylinder(f"UpperBangle_{s}", wr_r, 0.118, 0.075, 16, mat_gold))
            if is_ganesha:
                if s == 1:
                    detail_parts.append(_add_lathe_profile("SacredLotusBud", [(0.04, 0.0), (0.14, 0.10), (0.11, 0.22), (0.0, 0.30)], mat_gold, segments=12, location=(s * 0.96, -0.04, tz + 2.84)))
                else:
                    detail_parts.append(add_cylinder("SacredChakra", (s * 0.96, -0.04, tz + 2.94), 0.16, 0.055, 16, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))

    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_skin, mat_gold, foot_y=-0.68, mat_nail=mat_skin)
    parts.append(_voxel_sculpt_fuse(skin_parts, "FullBodyMythicBodySculpt", mat_skin, voxel_size=0.015, smooth_iters=2))
    parts.extend(detail_parts)

    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_cylinder("SacredThread", (-0.04, -0.36, tz + 1.84), 0.026, 1.22, 12, mat_gold, rotation=(0, math.radians(-30), 0)))
    parts.append(add_sphere("Kaustubha", (0, -0.40, tz + 2.08), 0.095, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("MythNecklace", (0, -0.04), 0.42, tz + 2.28, 22, 0.048, mat_gold, parts)
    if is_shiva or "murugan" in slug or "kartikeya" in slug or "durga" in slug:
        parts.append(add_cylinder("TrishulShaft", (-0.98, -0.18, tz + 1.82), 0.052, 2.75, 16, mat_gold, bevel_width=0.01))
        parts.append(add_cylinder("TrishulCenter", (-0.98, -0.18, tz + 3.32), 0.052, 0.44, 14, mat_gold, bevel_width=0.01))
        for sp in (-1, 1):
            parts.append(add_cylinder(f"TrishulProng_{sp}", (-0.98 + sp * 0.22, -0.18, tz + 3.22), 0.040, 0.38, 12, mat_gold, rotation=(0, sp * math.radians(18), 0)))
        parts.append(add_cube("TrishulCross", (-0.98, -0.18, tz + 3.04), (0.48, 0.08, 0.09), mat_gold, 0.02, 2))
    _build_conical_kirita_mukuta(parts, hz + 0.14, 0.56, mat_gold, crest_mat=mat_robe)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.35, mat_bronze, mat_gold)
    return parts


def build_fullbody_warrior(spec):
    """Full-body realistic armored warrior statue (~145k-195k tris) with sculpted human face, articulated 5-finger hands + fingernails, full armored legs, greaves, flowing cape & weapon."""
    mat_armor = make_material("WarArmor", spec.get("primary_hex", "#334155"), roughness=0.34, metallic=0.42)
    mat_gold = make_material("WarGold", spec.get("accent_hex", "#EAB308"), roughness=0.22, metallic=0.78)
    mat_dark = make_material("WarUnder", spec.get("dark_hex", "#0F172A"), roughness=0.52, metallic=0.22)
    mat_skin = make_material("WarSkin", spec.get("skin_hex", "#D4A373"), roughness=0.40, metallic=0.02, subsurface=0.14)
    mat_nail = make_material("WarNail", "#F3DEC8", roughness=0.22, metallic=0.04)
    mat_hair = make_material("WarHair", "#181412", roughness=0.54, metallic=0.05)
    mat_eye = make_material("WarEye", "#F8FAFC", roughness=0.16, metallic=0.0)
    mat_iris = make_material("WarIris", "#1E293B", roughness=0.14, metallic=0.05)

    parts = []
    parts.append(add_cylinder("WarPlinth", (0, 0, 0.16), 1.44, 0.32, 16, mat_dark, bevel_width=0.04))
    parts.append(add_cylinder("WarPlinthTrim", (0, 0, 0.34), 1.24, 0.08, 24, mat_gold, bevel_width=0.02))
    tz = 0.38

    for s in (-1, 1):
        lx = s * 0.34
        parts.append(add_cube(f"WarBoot_{s}", (lx, -0.08, tz + 0.16), (0.38, 0.68, 0.30), mat_dark, 0.05, 3))
        parts.append(add_cylinder(f"WarGreave_{s}", (lx, -0.02, tz + 0.64), 0.21, 0.78, 20, mat_armor, bevel_width=0.03))
        parts.append(add_sphere(f"WarKnee_{s}", (lx, -0.20, tz + 1.02), 0.16, mat_gold, 16, 12, scale=(1.1, 0.65, 1.05)))
        parts.append(add_cylinder(f"WarThigh_{s}", (lx * 0.96, 0.0, tz + 1.38), 0.23, 0.62, 20, mat_dark, bevel_width=0.03))
        parts.append(add_cube(f"WarTasset_{s}", (lx * 1.15, -0.18, tz + 1.42), (0.38, 0.12, 0.48), mat_armor, 0.03, 2, rotation=(math.radians(-12), 0, s * math.radians(10))))

    hz = tz + 3.16
    skin_hex, blush_hex, lip_hex, hair_hex, _ = _chubby_skin_palette(spec.get("id", ""))
    mat_skin = make_material("WarSkin", spec.get("skin_hex", skin_hex), roughness=0.46, metallic=0.0, subsurface=0.22)
    mat_blush = make_material("WarBlush", blush_hex, roughness=0.58, metallic=0.0, subsurface=0.18)
    mat_lip = make_material("WarLip", lip_hex, roughness=0.42, metallic=0.0)
    mat_hair = make_material("WarHair", "#1E1613", roughness=0.50, metallic=0.04)
    skin_parts = []
    detail_parts = []
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz + 0.35, hz, head_r=0.48,
        mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_eye, mat_iris=mat_iris,
        mat_gold=mat_gold, beard=False, tilak=False, earrings=False,
        athletic_build=1.0, arm_pose="heroic", include_torso=False,
        mat_blush=mat_blush, mat_lip=mat_lip, chubby_kid=True,
    )
    # Vector-connected warrior arms (shoulder -> elbow -> wrist -> hand) — ZERO floating elbows!
    for s in (-1, 1):
        sh_w = (s * 0.58, -0.02, tz + 2.48)
        el_w = (s * 0.76, -0.08, tz + 2.02)
        wr_w = (s * 0.74, -0.34, tz + 1.66) if s == 1 else (s * 0.68, -0.22, tz + 1.56)
        skin_parts.append(_add_limb_segment(f"WarForearm_{s}", el_w, wr_w, 0.125, 0.098, mat_skin))
        _add_sculpted_hand(skin_parts, f"WarHand_{s}", wr_w, s, mat_skin, scale=1.0, pose="grip", detail_parts=detail_parts, mat_nail=mat_skin)
    parts.append(_voxel_sculpt_fuse(skin_parts, "FullBodyWarriorAnatomy", mat_skin, voxel_size=0.0155, smooth_iters=2))
    parts.extend(detail_parts)

    # Layered warrior cuirass, shoulder sode plates, armored tassets & belt studs
    parts.append(add_cylinder("WarBelt", (0, 0, tz + 1.66), 0.56, 0.22, 24, mat_gold, bevel_width=0.03))
    build_rivet_ring("WarBeltStud", (0, 0), 0.57, tz + 1.66, 12, 0.04, mat_dark, parts)
    parts.append(add_cube("WarCuirass", (0, 0, tz + 2.20), (1.06, 0.66, 0.98), mat_armor, 0.14, 3))
    # Layered horizontal lamellar armor ribs across chest
    for li in range(3):
        parts.append(add_cube(f"Lamella_{li}", (0, -0.32, tz + 1.94 + li * 0.20), (0.94 - li * 0.04, 0.12, 0.14), mat_armor if li % 2 else mat_dark, 0.025, 2))
    parts.append(add_cube("WarChestCrest", (0, -0.38, tz + 2.34), (0.34, 0.08, 0.34), mat_gold, 0.025, 2, rotation=(0, math.radians(45), 0)))
    for s in (-1, 1):
        sh_w = (s * 0.58, -0.02, tz + 2.48)
        el_w = (s * 0.76, -0.08, tz + 2.02)
        parts.append(add_sphere(f"WarPauldron_{s}", (s * 0.64, 0.0, tz + 2.54), 0.26, mat_armor, 20, 14, scale=(1.15, 0.98, 0.72)))
        parts.append(add_cube(f"WarSode_{s}", (s * 0.76, 0.0, tz + 2.34), (0.14, 0.48, 0.44), mat_armor, 0.03, 2, rotation=(0, s * math.radians(16), 0)))
        parts.append(add_cube(f"WarSodeTrim_{s}", (s * 0.80, 0.0, tz + 2.18), (0.16, 0.50, 0.07), mat_gold, 0.015, 2, rotation=(0, s * math.radians(16), 0)))
        parts.append(_add_limb_segment(f"WarUpperArm_{s}", sh_w, el_w, 0.165, 0.140, mat_dark, segments=16))
        parts.append(add_sphere(f"WarElbow_{s}", el_w, 0.145, mat_armor, 16, 12))
    for ci in (-1, 0, 1):
        parts.append(add_cube(f"WarCape_{ci}", (ci * 0.34, 0.44, tz + 1.56), (0.38, 0.10, 1.92), mat_dark, 0.03, 2, rotation=(math.radians(10), 0, math.radians(ci * -5))))

    # Sleek Katana / Broadblade extending cleanly forward-right from the gripping hand!
    hx_w, hy_w, hz_w = 0.74, -0.34, tz + 1.66
    parts.append(_add_limb_segment("WeaponHilt", (hx_w - 0.06, hy_w + 0.22, hz_w - 0.08), (hx_w + 0.06, hy_w - 0.20, hz_w + 0.05), 0.048, 0.048, mat_dark, segments=14))
    parts.append(add_sphere("WeaponPommel", (hx_w - 0.07, hy_w + 0.24, hz_w - 0.09), 0.068, mat_gold, 14, 10))
    parts.append(add_cylinder("WeaponGuard", (hx_w + 0.07, hy_w - 0.22, hz_w + 0.06), 0.17, 0.055, 16, mat_gold, rotation=(math.radians(74), 0, math.radians(-16)), bevel_width=0.015))
    # Continuous tapered katana blade extending forward & subtly upward
    blade_pts = [
        (hx_w + 0.08, hy_w - 0.24, hz_w + 0.07),
        (hx_w + 0.22, hy_w - 0.72, hz_w + 0.26),
        (hx_w + 0.34, hy_w - 1.16, hz_w + 0.50),
        (hx_w + 0.44, hy_w - 1.48, hz_w + 0.72),
    ]
    blade_bm = bmesh.new()
    b_rings = []
    for bi, (bp, bw, bt) in enumerate(zip(blade_pts, [0.095, 0.088, 0.068, 0.012], [0.028, 0.024, 0.018, 0.008])):
        v = Vector(bp)
        b_rings.append([
            blade_bm.verts.new(v + Vector((0, 0, bw))),
            blade_bm.verts.new(v + Vector((bt, 0, 0))),
            blade_bm.verts.new(v + Vector((0, 0, -bw))),
            blade_bm.verts.new(v + Vector((-bt, 0, 0))),
        ])
    for i in range(len(b_rings) - 1):
        r0, r1 = b_rings[i], b_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            blade_bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    c_start = blade_bm.verts.new(Vector(blade_pts[0]))
    c_end = blade_bm.verts.new(Vector(blade_pts[-1]) + Vector((0, -0.10, 0.06)))
    for k in range(4):
        kn = (k + 1) % 4
        blade_bm.faces.new((b_rings[0][kn], b_rings[0][k], c_start))
        blade_bm.faces.new((b_rings[-1][k], b_rings[-1][kn], c_end))
    parts.append(_finalize_bmesh_obj("WeaponBlade", blade_bm, mat_gold, smooth=False))

    # Sculpted Samurai Kabuto / Warrior Helm (raised cleanly above realistic eyes & brows!)
    parts.append(add_sphere("HelmCrown", (0, 0.09, hz + 0.36), 0.61, mat_armor, 36, 24, scale=(1.02, 1.03, 0.72)))
    # Curved shikoro neck guard skirting back & sides
    for s in (-1, 1):
        parts.append(add_cube(f"HelmFlap_{s}", (s * 0.54, 0.16, hz + 0.00), (0.12, 0.60, 0.46), mat_armor, 0.025, 2, rotation=(math.radians(-14), s * math.radians(-18), 0)))
        # Sweeping golden kuwagata crescent horns
        horn_pts = [
            (s * 0.09, -0.53, hz + 0.45),
            (s * 0.32, -0.55, hz + 0.67),
            (s * 0.50, -0.50, hz + 0.93),
            (s * 0.56, -0.42, hz + 1.12),
        ]
        parts.append(_add_swept_tube(f"HelmHorn_{s}", horn_pts, [0.068, 0.058, 0.038, 0.012], mat_gold, segments=10, smooth=False))
    parts.append(add_cube("HelmVisor", (0, -0.54, hz + 0.36), (0.82, 0.26, 0.078), mat_gold, 0.02, 2, rotation=(math.radians(14), 0, 0)))
    parts.append(add_sphere("HelmCrestGem", (0, -0.56, hz + 0.48), 0.12, mat_gold, 16, 12, scale=(1.0, 0.45, 1.0)))
    return parts


def build_micro_diorama(spec):
    """Micro-detailed architectural heritage diorama (pagodas, domes, temples, arches & stepped collector plinth)."""
    mat_stone = make_material("ArchStone", spec.get("primary_hex", "#E2D9C8"), roughness=0.52, metallic=0.06)
    mat_trim = make_material("ArchTrim", spec.get("accent_hex", "#D97706"), roughness=0.28, metallic=0.55)
    mat_base = make_material("ArchBase", spec.get("dark_hex", "#1E293B"), roughness=0.58, metallic=0.12)
    parts = []
    parts.append(add_cube("DioramaBase", (0, 0, 0.18), (3.1, 3.1, 0.36), mat_base, 0.06, 3))
    parts.append(add_cube("DioramaTerrace", (0, 0, 0.46), (2.6, 2.6, 0.22), mat_stone, 0.04, 2))
    for st in range(4):
        parts.append(add_cube(f"Stair_{st}", (0, -1.42 + st * 0.12, 0.10 + st * 0.10), (0.92 - st * 0.06, 0.24, 0.12), mat_trim, 0.015, 2))
    parts.append(add_cube("SanctumBody", (0, 0, 1.18), (1.56, 1.56, 1.24), mat_stone, 0.05, 3))
    parts.append(add_cube("PortalArch", (0, -0.78, 1.06), (0.64, 0.14, 0.88), mat_trim, 0.03, 2))
    for sx in (-0.98, 0.98):
        for sy in (-0.98, 0.98):
            parts.append(add_cylinder(f"CornerMinaret_{sx}_{sy}", (sx, sy, 1.38), 0.16, 1.65, 16, mat_stone, bevel_width=0.02))
            parts.append(add_sphere(f"MinaretDome_{sx}_{sy}", (sx, sy, 2.26), 0.17, mat_trim, 16, 12))
            parts.append(add_cylinder(f"MinaretSpire_{sx}_{sy}", (sx, sy, 2.48), 0.035, 0.26, 10, mat_trim))
    parts.append(add_cylinder("DomeDrum", (0, 0, 1.94), 0.68, 0.34, 28, mat_trim, bevel_width=0.03))
    parts.append(add_sphere("MainDome", (0, 0, 2.42), 0.72, mat_stone, 36, 24, scale=(1.0, 1.0, 1.12)))
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        parts.append(add_sphere(f"DomeRib_{i}", (math.cos(ang) * 0.66, math.sin(ang) * 0.66, 2.42), 0.09, mat_trim, 10, 8, scale=(0.55, 0.55, 4.2)))
    parts.append(add_cylinder("DomeFinial", (0, 0, 3.34), 0.055, 0.42, 14, mat_trim, bevel_width=0.01))
    return parts


def build_mechanical_art(spec):
    """Precision kinetic open-spoked planetary gear sculpture & clockwork astrolabe with continuous meridian ring."""
    mat_gear = make_material("MechGear", spec.get("primary_hex", "#334155"), roughness=0.32, metallic=0.60)
    mat_brass = make_material("MechBrass", spec.get("accent_hex", "#D97706"), roughness=0.26, metallic=0.80)
    mat_base = make_material("MechBase", spec.get("dark_hex", "#0F172A"), roughness=0.46, metallic=0.30)
    parts = []
    # Stepped beveled observatory plinth
    parts.append(_add_lathe_profile("ClockBase", [(1.52, 0.0), (1.50, 0.24), (1.38, 0.34), (1.28, 0.42), (0.0, 0.42)], mat_base, segments=48))
    parts.append(add_cylinder("ClockRing", (0, 0, 0.43), 1.30, 0.07, 48, mat_brass, bevel_width=0.015))
    build_rivet_ring("ClockRivet", (0, 0), 1.18, 0.46, 16, 0.032, mat_brass, parts)

    cz = 1.94
    # Twin stepped brass-trimmed meridian gantry uprights
    for s in (-1, 1):
        parts.append(add_cube(f"GantryFoot_{s}", (s * 1.18, 0, 0.62), (0.34, 0.48, 0.38), mat_brass, 0.03, 2))
        parts.append(add_cube(f"Gantry_{s}", (s * 1.18, 0, 1.30), (0.18, 0.30, 1.34), mat_base, 0.03, 2))
        parts.append(add_cylinder(f"GantryHub_{s}", (s * 1.18, 0, cz), 0.19, 0.36, 20, mat_brass, rotation=(0, math.pi / 2, 0), bevel_width=0.02))

    # Rear-mounted main axle & slim decorative front finial pin (no thick bar blocking the Sun Gear face!)
    parts.append(_add_limb_segment("MainAxleBack", (-1.18, 0.16, cz), (1.18, 0.16, cz), 0.075, 0.075, mat_gear, segments=16))
    parts.append(add_cylinder("SunHub", (0, 0.02, cz), 0.22, 0.34, 24, mat_brass, rotation=(math.pi / 2, 0, 0), bevel_width=0.025))
    parts.append(add_sphere("SunJewel", (0, -0.18, cz), 0.10, mat_gear, 16, 12))

    # Open-spoked Sun Gear (outer ring + 6 radial spokes + 18 crisp involute teeth) — welded closed tube (0 non-manifold edges!)
    sun_r = 0.68
    sun_pts = [(math.cos(2 * math.pi * i / 36) * sun_r, 0.0, cz + math.sin(2 * math.pi * i / 36) * sun_r) for i in range(37)]
    parts.append(_add_swept_tube("SunRim", sun_pts, [0.105] * 37, mat_brass, segments=12, cap_ends=True))
    for i in range(6):
        ang = (2.0 * math.pi * i) / 6.0
        parts.append(_add_limb_segment(f"SunSpoke_{i}", (0, 0, cz), (math.cos(ang) * sun_r, 0, cz + math.sin(ang) * sun_r), 0.048, 0.042, mat_brass, segments=10))
    for i in range(18):
        ang = (2.0 * math.pi * i) / 18.0
        parts.append(add_cube(f"SunTooth_{i}", (math.cos(ang) * 0.80, 0, cz + math.sin(ang) * 0.80), (0.14, 0.19, 0.095), mat_brass, 0.015, 2, rotation=(0, -ang, 0)))

    # Smooth continuous outer Meridian Astrolabe Ring with 24 carved degree ticks
    astro_r = 1.24
    astro_pts = [(math.cos(2 * math.pi * i / 48) * astro_r, 0.0, cz + math.sin(2 * math.pi * i / 48) * astro_r) for i in range(49)]
    parts.append(_add_swept_tube("AstroRing", astro_pts, [0.09] * 49, mat_gear, segments=12, cap_ends=True))
    for i in range(24):
        ang = (2.0 * math.pi * i) / 24.0
        parts.append(add_cube(f"AstroTick_{i}", (math.cos(ang) * 1.24, -0.09, cz + math.sin(ang) * 1.24), (0.04, 0.05, 0.14 if i % 3 == 0 else 0.08), mat_brass, 0.008, 1, rotation=(0, -ang, 0)))

    # 3 open-trimmed planet gears meshing cleanly around Sun Gear (bottom planet clears plinth!)
    for p_i in range(3):
        pang = (2.0 * math.pi * p_i) / 3.0 + math.pi / 6.0
        px, pz = math.cos(pang) * 1.02, cz + math.sin(pang) * 1.02
        parts.append(add_cylinder(f"Planet_{p_i}", (px, -0.10, pz), 0.23, 0.16, 24, mat_gear, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
        parts.append(add_cylinder(f"PlanetHub_{p_i}", (px, -0.16, pz), 0.09, 0.14, 16, mat_brass, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))
        parts.append(_add_limb_segment(f"PlanetArm_{p_i}", (px, 0.02, pz), (px, 0.16, pz), 0.055, 0.055, mat_brass, segments=10))
        for t in range(10):
            tang = (2.0 * math.pi * t) / 10.0
            parts.append(add_cube(f"PTooth_{p_i}_{t}", (px + math.cos(tang) * 0.26, -0.10, pz + math.sin(tang) * 0.26), (0.068, 0.14, 0.058), mat_brass, 0.01, 1, rotation=(0, -tang, 0)))
    return parts


def build_artisan_lamp_vessel(spec):
    """Micro-carved mandala lattice shadow lamp & spiral incense/vessel sculpture with scalloped lotus rim."""
    mat_body = make_material("ArtVessel", spec.get("primary_hex", "#D97706"), roughness=0.38, metallic=0.18)
    mat_gold = make_material("ArtTrim", spec.get("accent_hex", "#FACC15"), roughness=0.25, metallic=0.72)
    mat_base = make_material("ArtBase", spec.get("dark_hex", "#18181B"), roughness=0.52, metallic=0.15)
    parts = []
    parts.append(add_cylinder("VesselBase", (0, 0, 0.18), 1.24, 0.36, 32, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("VesselGoldRing", (0, 0, 0.38), 1.12, 0.10, 32, mat_gold, bevel_width=0.02))
    for tier in range(3):
        zt = 0.78 + tier * 0.72
        rt = 1.04 - abs(tier - 1) * 0.14
        parts.append(add_cylinder(f"LatticeRing_{tier}", (0, 0, zt), rt, 0.12, 32, mat_gold, bevel_width=0.02))
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        parts.append(add_cylinder(f"MandalaRib_{i}", (math.cos(ang) * 0.96, math.sin(ang) * 0.96, 1.50), 0.075, 2.24, 12, mat_body, rotation=(math.sin(ang) * 0.18, -math.cos(ang) * 0.18, 0), bevel_width=0.015))
        parts.append(add_sphere(f"CrownPetal_{i}", (math.cos(ang) * 0.94, math.sin(ang) * 0.94, 2.68), 0.15, mat_gold, 12, 10, scale=(0.65, 1.15, 1.35)))
    parts.append(add_cylinder("InnerDiffuser", (0, 0, 1.48), 0.56, 2.10, 28, mat_body, bevel_width=0.04))
    return parts


def build_desk_organizer_pro(spec):
    """Sculptural pro desk stand / headphone arch / watch & gamepad valet with chamfered ribs & weighted base."""
    mat_body = make_material("ProBody", spec.get("primary_hex", "#1E293B"), roughness=0.38, metallic=0.22)
    mat_accent = make_material("ProAccent", spec.get("accent_hex", "#38BDF8"), roughness=0.26, metallic=0.68)
    mat_base = make_material("ProBase", spec.get("dark_hex", "#0F172A"), roughness=0.50, metallic=0.20)
    parts = []
    parts.append(add_cylinder("ValetBase", (0, 0, 0.18), 1.46, 0.36, 8, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("ValetRim", (0, 0, 0.38), 1.34, 0.10, 8, mat_accent, bevel_width=0.02))
    parts.append(add_cube("SpineBase", (0, 0.22, 1.38), (0.44, 0.32, 2.04), mat_body, 0.05, 3, rotation=(math.radians(-8), 0, 0)))
    for i in range(6):
        parts.append(add_cube(f"SpineRib_{i}", (0, 0.06 + i * 0.02, 0.68 + i * 0.28), (0.52, 0.12, 0.08), mat_accent, 0.015, 2))
    parts.append(add_cube("CradleTop", (0, 0.02, 2.48), (1.36, 0.62, 0.22), mat_body, 0.06, 3))
    for s in (-1, 1):
        parts.append(add_cube(f"CradleWing_{s}", (s * 0.72, 0.02, 2.34), (0.18, 0.58, 0.34), mat_accent, 0.04, 2, rotation=(0, s * math.radians(22), 0)))
    parts.append(add_cube("FrontDock", (0, -0.78, 0.54), (1.12, 0.36, 0.32), mat_body, 0.04, 2))
    parts.append(add_cube("DockTrim", (0, -0.96, 0.62), (0.96, 0.08, 0.14), mat_accent, 0.02, 2))
    return parts


def build_gridfinity_bin(spec):
    """Viral Modular Gridfinity-Style Desk & Drawer Organizer Bin with chamfered magnetic base lip & dividers."""
    mat_bin = make_material("GridBin", spec.get("primary_hex", "#1E293B"), roughness=0.42, metallic=0.14)
    mat_lip = make_material("GridLip", spec.get("accent_hex", "#38BDF8"), roughness=0.30, metallic=0.28)
    mat_base = make_material("GridBase", spec.get("dark_hex", "#0F172A"), roughness=0.52, metallic=0.16)
    parts = []
    # Modular Gridfinity 2x1 interlocking base foot pads
    for sx in (-0.68, 0.68):
        parts.append(add_cube(f"GridFoot_{sx}", (sx, 0, 0.14), (1.18, 1.32, 0.28), mat_base, 0.05, 2))
    # Main ribbed bin shell + stacking top collar
    parts.append(add_cube("BinFloor", (0, 0, 0.36), (2.68, 1.48, 0.22), mat_bin, 0.04, 2))
    for sy in (-0.66, 0.66):
        parts.append(add_cube(f"BinWallY_{sy}", (0, sy, 0.94), (2.68, 0.16, 1.06), mat_bin, 0.03, 2))
    for sx in (-1.26, 0.0, 1.26):
        parts.append(add_cube(f"BinWallX_{sx}", (sx, 0, 0.94), (0.16, 1.48, 1.06), mat_bin, 0.03, 2))
    # Top color-coded stacking lip + front label tab
    parts.append(add_cube("StackLipF", (0, -0.68, 1.50), (2.74, 0.20, 0.12), mat_lip, 0.025, 2))
    parts.append(add_cube("StackLipB", (0, 0.68, 1.50), (2.74, 0.20, 0.12), mat_lip, 0.025, 2))
    parts.append(add_cube("LabelTab", (0, -0.78, 1.18), (1.12, 0.10, 0.34), mat_lip, 0.02, 2))
    return parts


def build_flexi_pet(spec):
    """Viral Cute Articulated Print-in-Place Flexi Pet (Axolotl) with feathered gill stalks, expressive eyes & overlapping dorsal crest."""
    mat_body = make_material("PetBody", spec.get("primary_hex", "#F472B6"), roughness=0.38, metallic=0.10)
    mat_fin = make_material("PetFin", spec.get("accent_hex", "#FACC15"), roughness=0.30, metallic=0.28)
    mat_eye = make_material("PetEye", "#111827", roughness=0.14, metallic=0.08)
    parts = []
    # Cute rounded sculpted head + glossy expressive eyes + subtle smile arc
    parts.append(add_sphere("PetHead", (0, -1.24, 0.62), 0.64, mat_body, 32, 20, scale=(1.14, 1.04, 0.86)))
    smile_pts = [(-0.22, -1.84, 0.56), (-0.11, -1.90, 0.50), (0.0, -1.91, 0.48), (0.11, -1.90, 0.50), (0.22, -1.84, 0.56)]
    parts.append(_add_swept_tube("PetSmile", smile_pts, [0.026] * 5, mat_eye, segments=8))
    for s in (-1, 1):
        parts.append(add_sphere(f"PetEye_{s}", (s * 0.34, -1.76, 0.72), 0.125, mat_eye, 18, 12))
        parts.append(add_sphere(f"PetCheek_{s}", (s * 0.48, -1.64, 0.54), 0.085, mat_fin, 12, 8, scale=(1.2, 0.45, 0.85)))
        # Connected feathered gill stalks radiating cleanly out of the cheeks
        for gi, (gz, gy, ang_y) in enumerate([(0.44, -1.04, -18), (0.64, -1.08, 4), (0.84, -1.14, 24)]):
            root = (s * 0.62, gy, gz)
            tip = (s * 1.06, gy + 0.14, gz + (gi - 1) * 0.18)
            parts.append(_add_limb_segment(f"PetGillStem_{s}_{gi}", root, tip, 0.055, 0.032, mat_body, segments=10))
            parts.append(add_sphere(f"PetGillFrill_{s}_{gi}", (s * 0.94, gy + 0.10, gz + (gi - 1) * 0.13), 0.12, mat_fin, 12, 8, scale=(1.4, 0.42, 0.62), rotation=(0, s * math.radians(-ang_y), 0)))
    # 7 articulated curved body & tail segments + smooth dorsal crest + 4 webbed legs
    for i in range(7):
        frac = i / 6.0
        sy = -0.50 + i * 0.46
        r_seg = 0.56 * (1.0 - frac * 0.66)
        cz_s = max(0.26, r_seg * 0.84)
        parts.append(add_sphere(f"PetSeg_{i}", (0, sy, cz_s), r_seg, mat_body, 22, 14, scale=(1.12, 0.80, 0.86)))
        parts.append(add_cube(f"PetCrest_{i}", (0, sy, cz_s + r_seg * 0.72), (0.09, 0.34, r_seg * 0.52), mat_fin, 0.03, 2, rotation=(math.radians(-18), 0, 0)))
        if i < 6:
            parts.append(add_cylinder(f"PetLink_{i}", (0, sy + 0.23, 0.34), max(0.10, r_seg * 0.36), 0.34, 12, mat_fin, rotation=(math.pi / 2, 0, 0)))
    for ly in (-0.46, 0.46):
        for s in (-1, 1):
            parts.append(_add_limb_segment(f"PetLeg_{s}_{ly}", (s * 0.42, ly, 0.34), (s * 0.72, ly - 0.08, 0.18), 0.14, 0.11, mat_body, segments=12))
            parts.append(add_sphere(f"PetFoot_{s}_{ly}", (s * 0.76, ly - 0.12, 0.16), 0.18, mat_fin, 14, 10, scale=(1.2, 0.9, 0.58)))
    return parts


def build_dice_tower(spec):
    """Viral Tabletop RPG Castle Dice Tower with true open recessed gothic exit arch, corner turrets & watertight walled catch tray."""
    mat_stone = make_material("TowerStone", spec.get("primary_hex", "#475569"), roughness=0.58, metallic=0.10)
    mat_trim = make_material("TowerTrim", spec.get("accent_hex", "#D97706"), roughness=0.28, metallic=0.65)
    mat_base = make_material("TowerBase", spec.get("dark_hex", "#1E293B"), roughness=0.55, metallic=0.12)
    parts = []
    # Solid overlapped walled dice catch tray (zero corner bevel notches!)
    parts.append(add_cube("TrayFloor", (0, -0.35, 0.14), (2.22, 2.94, 0.28), mat_base, 0.04, 2))
    parts.append(add_cube("TrayFrontWall", (0, -1.72, 0.44), (2.22, 0.24, 0.50), mat_stone, 0.03, 2))
    parts.append(add_cube("TrayFrontCap", (0, -1.72, 0.70), (2.26, 0.28, 0.08), mat_trim, 0.015, 2))
    for s in (-1, 1):
        parts.append(add_cube(f"TraySideWall_{s}", (s * 1.00, -0.82, 0.44), (0.24, 1.98, 0.50), mat_stone, 0.03, 2))
        parts.append(add_cube(f"TraySideCap_{s}", (s * 1.00, -0.82, 0.70), (0.28, 2.02, 0.08), mat_trim, 0.015, 2))
        parts.append(add_cube(f"TrayCornerPost_{s}", (s * 1.00, -1.72, 0.48), (0.32, 0.32, 0.62), mat_trim, 0.03, 2))
    # Main octagonal castle tower chute with buttresses, stone bands & crenellated parapet
    parts.append(add_cylinder("TowerBasePlinth", (0, 0.45, 0.44), 1.04, 0.38, 8, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("TowerShaft", (0, 0.45, 1.80), 0.90, 2.86, 8, mat_stone, bevel_width=0.04))
    for s in (-1, 1):
        # Diagonal buttress ribs anchoring shaft cleanly into tray deck
        parts.append(add_cube(f"Buttress_{s}", (s * 0.84, 0.45, 1.18), (0.26, 0.38, 1.72), mat_base, 0.03, 2))
    parts.append(add_cylinder("TowerRing1", (0, 0.45, 1.38), 0.96, 0.14, 8, mat_trim, bevel_width=0.02))
    parts.append(add_cylinder("TowerRing2", (0, 0.45, 2.48), 0.96, 0.14, 8, mat_trim, bevel_width=0.02))
    # Recessed gothic arrow slits on upper facade
    for sx in (-0.34, 0.34):
        parts.append(add_cube(f"ArrowSlit_{sx}", (sx, -0.39, 2.04), (0.12, 0.10, 0.46), mat_base, 0.015, 2))
    parts.append(add_cylinder("TowerParapet", (0, 0.45, 3.18), 1.08, 0.28, 8, mat_stone, bevel_width=0.03))
    parts.append(add_cylinder("TowerParapetTrim", (0, 0.45, 3.04), 1.04, 0.08, 8, mat_trim, bevel_width=0.015))
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        parts.append(add_cube(f"Merlon_{i}", (math.cos(ang) * 0.94, 0.45 + math.sin(ang) * 0.94, 3.46), (0.36, 0.26, 0.36), mat_stone, 0.03, 2, rotation=(0, 0, ang)))
        parts.append(add_cube(f"MerlonCap_{i}", (math.cos(ang) * 0.94, 0.45 + math.sin(ang) * 0.94, 3.66), (0.40, 0.30, 0.08), mat_trim, 0.015, 2, rotation=(0, 0, ang)))
    # TRUE open recessed gothic exit arch framing the dark chute portal (NO solid blocking slab!)
    for s in (-1, 1):
        parts.append(add_cube(f"ArchPillar_{s}", (s * 0.46, -0.44, 0.66), (0.22, 0.32, 0.84), mat_trim, 0.03, 2))
    arch_pts = [(math.cos(math.pi * i / 14) * 0.46, -0.46, 0.98 + math.sin(math.pi * i / 14) * 0.36) for i in range(15)]
    parts.append(_add_swept_tube("ArchFrame", arch_pts, [0.11] * 15, mat_trim, segments=10))
    parts.append(add_cube("ArchKeystone", (0, -0.48, 1.38), (0.20, 0.26, 0.22), mat_trim, 0.025, 2))
    parts.append(add_cube("ArchPortalVoid", (0, -0.34, 0.68), (0.70, 0.14, 0.80), mat_base, 0.01, 1))
    return parts


def build_lithophane_box(spec):
    """Architectural Backlit LED Lightbox & Lithophane Display Frame with layered mountain-sun-wave relief & chamfered brass bezel."""
    mat_frame = make_material("LithoFrame", spec.get("primary_hex", "#18181B"), roughness=0.40, metallic=0.24)
    mat_panel = make_material("LithoGlow", spec.get("accent_hex", "#FDE68A"), roughness=0.38, metallic=0.04)
    mat_trim = make_material("LithoTrim", spec.get("dark_hex", "#D97706"), roughness=0.26, metallic=0.72)
    parts = []
    # Stepped weighted display pedestal
    parts.append(add_cube("LithoBase", (0, 0, 0.18), (2.82, 1.18, 0.36), mat_frame, 0.05, 3))
    parts.append(add_cube("LithoTrimBar", (0, -0.57, 0.22), (2.56, 0.10, 0.12), mat_trim, 0.02, 2))
    # Deep shadow-box frame housing (4 distinct beveled rails enclosing recessed scene)
    parts.append(add_cube("BoxBack", (0, 0.20, 1.56), (2.56, 0.34, 2.42), mat_frame, 0.05, 3))
    for s in (-1, 1):
        parts.append(add_cube(f"FrameSide_{s}", (s * 1.16, -0.02, 1.56), (0.24, 0.64, 2.42), mat_frame, 0.04, 2))
        parts.append(add_cube(f"FrameSideTrim_{s}", (s * 1.04, -0.32, 1.56), (0.07, 0.08, 2.18), mat_trim, 0.015, 2))
    parts.append(add_cube("FrameTop", (0, -0.02, 2.66), (2.64, 0.72, 0.24), mat_frame, 0.04, 2))
    parts.append(add_cube("FrameBot", (0, -0.02, 0.46), (2.56, 0.64, 0.22), mat_frame, 0.04, 2))
    parts.append(add_cube("FrameTopTrim", (0, -0.35, 2.62), (2.40, 0.08, 0.08), mat_trim, 0.015, 2))
    parts.append(add_cube("FrameBotTrim", (0, -0.32, 0.54), (2.16, 0.08, 0.08), mat_trim, 0.015, 2))
    for sx in (-1.12, 1.12):
        for sz in (0.52, 2.60):
            parts.append(add_sphere(f"CornerRivet_{sx}_{sz}", (sx, -0.34, sz), 0.055, mat_trim, 12, 8))
    # Luminous recessed relief panel depicting a layered mountain skyline, glowing rising sun disc & horizon waves!
    parts.append(add_cube("GlowBack", (0, 0.02, 1.56), (2.08, 0.10, 1.98), mat_panel, 0.02, 2))
    parts.append(add_cylinder("SunDisc", (0.28, -0.06, 2.02), 0.34, 0.09, 32, mat_trim, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))
    # Back distant peaks
    for px, pz, pr, ph in [(-0.52, 1.24, 0.62, 0.92), (0.56, 1.20, 0.58, 0.84), (0.04, 1.38, 0.72, 1.18)]:
        parts.append(_add_faceted_crystal(f"PeakBack_{px:.2f}", (px, -0.04, 0.72), (0, 0, 1), ph, pr, mat_frame, sides=4, tip_ratio=0.88))
    # Mid terraced ridge bands
    for wi, (wz, wy, mat_w) in enumerate([(1.06, -0.10, mat_trim), (0.86, -0.14, mat_panel), (0.68, -0.18, mat_frame)]):
        parts.append(add_cube(f"RidgeBand_{wi}", (0, wy, wz), (2.04, 0.08, 0.24), mat_w, 0.03, 2))
    return parts


def build_geometric_bust(spec):
    """Viral Faceted Low-Poly Museum Guardian Lion Sculpture Bust on Architectural Octagonal Pedestal."""
    mat_sculpt = make_material("BustPrimary", spec.get("primary_hex", "#E2E8F0"), roughness=0.38, metallic=0.22)
    mat_gold = make_material("BustAccent", spec.get("accent_hex", "#D6B26E"), roughness=0.26, metallic=0.76)
    mat_base = make_material("BustPlinth", spec.get("dark_hex", "#111827"), roughness=0.48, metallic=0.20)
    parts = []
    # Stepped museum gallery pedestal rotated so flat octagon face aims straight -Y for clean plaque mounting!
    parts.append(_add_lathe_profile("GalleryPlinth", [(1.18, 0.0), (1.18, 0.24), (1.06, 0.34), (1.02, 0.64), (0.88, 0.74), (0.0, 0.74)], mat_base, segments=8, rotation=(0, 0, math.pi / 8.0), smooth=False))
    parts.append(add_cube("PlinthPlaque", (0, -0.97, 0.46), (0.72, 0.08, 0.22), mat_gold, 0.02, 2))
    parts.append(add_cylinder("PlinthCollar", (0, 0, 0.80), 0.72, 0.18, 8, mat_gold, bevel_width=0.02))
    # Broad faceted chest/shoulders tapering cleanly into angled neck
    parts.append(add_cube("BustChest", (0, 0.02, 1.24), (1.34, 0.82, 0.76), mat_sculpt, 0.14, 1))
    parts.append(add_cube("BustNeck", (0, -0.02, 1.72), (0.76, 0.64, 0.56), mat_sculpt, 0.10, 1))
    # Faceted lion cranium, angular brow ridge, sculpted tapered muzzle, chin & ears
    parts.append(add_sphere("BustHead", (0, -0.10, 2.26), 0.56, mat_sculpt, 8, 6, scale=(0.94, 1.06, 1.04)))
    set_smooth(parts[-1], False)
    parts.append(add_cube("BustBrow", (0, -0.52, 2.42), (0.72, 0.32, 0.18), mat_sculpt, 0.04, 1))
    parts.append(add_cube("BustBridge", (0, -0.66, 2.24), (0.34, 0.42, 0.24), mat_sculpt, 0.04, 1, rotation=(math.radians(16), 0, 0)))
    parts.append(add_cube("BustNose", (0, -0.88, 2.18), (0.24, 0.14, 0.14), mat_gold, 0.025, 1))
    parts.append(add_cube("BustJaw", (0, -0.58, 1.98), (0.42, 0.46, 0.22), mat_sculpt, 0.04, 1))
    for s in (-1, 1):
        parts.append(add_cube(f"BustEye_{s}", (s * 0.24, -0.62, 2.34), (0.14, 0.08, 0.08), mat_gold, 0.01, 1, rotation=(0, 0, s * math.radians(-14))))
        parts.append(_add_faceted_crystal(f"BustEar_{s}", (s * 0.36, 0.08, 2.68), (s * 0.35, -0.15, 0.92), 0.36, 0.16, mat_sculpt, sides=4, tip_ratio=0.72))
    # Dramatic layered radiating faceted mane shards sweeping backward around head & chest!
    for i in range(13):
        ang = math.radians(-30 + i * 20)
        base_pt = Vector((math.cos(ang) * 0.48, 0.16, 2.24 + math.sin(ang) * 0.50))
        out_dir = Vector((math.cos(ang) * 0.85, 0.65, math.sin(ang) * 0.85)).normalized()
        parts.append(_add_faceted_crystal(f"ManeOuter_{i}", base_pt, out_dir, 0.62 + 0.10 * (i % 2), 0.20, mat_gold if i % 2 == 0 else mat_sculpt, sides=5, tip_ratio=0.68))
    return parts


def build_keychain_clicker(spec):
    """Viral Mechanical Keyboard-Style ASMR Clicker Fidget & Bag Charm with beveled keycap & lanyard loop."""
    mat_cap = make_material("ClickCap", spec.get("primary_hex", "#22D3EE"), roughness=0.30, metallic=0.22)
    mat_body = make_material("ClickBody", spec.get("dark_hex", "#18181B"), roughness=0.44, metallic=0.25)
    mat_trim = make_material("ClickTrim", spec.get("accent_hex", "#FACC15"), roughness=0.26, metallic=0.68)
    parts = []
    # Dual-switch pocket EDC fidget housing + tactile beveled keycaps
    parts.append(add_cube("ClickerBase", (0, 0, 0.56), (2.45, 1.38, 1.12), mat_body, 0.12, 3))
    parts.append(add_cube("ClickerBezel", (0, 0, 1.14), (2.52, 1.44, 0.14), mat_trim, 0.03, 2))
    for sx in (-0.58, 0.58):
        parts.append(add_cube(f"SwitchStem_{sx}", (sx, 0, 1.34), (0.86, 0.86, 0.32), mat_trim, 0.04, 2))
        parts.append(add_cube(f"KeyCap_{sx}", (sx, 0, 1.72), (1.02, 1.02, 0.52), mat_cap, 0.10, 3))
        parts.append(add_sphere(f"CapDish_{sx}", (sx, 0, 1.98), 0.24, mat_trim, 14, 10, scale=(1.2, 1.2, 0.25)))
    # Keychain lanyard ring loop on right side
    parts.append(add_cylinder("KeyLoop", (1.42, 0, 0.62), 0.28, 0.18, 20, mat_trim, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
    return parts


def build_dragon_egg(spec):
    """Viral Dragon-Scale Mystery Egg with 8 tight staggered rings of sharp diamond faceted scales & clawed pedestal."""
    mat_scale = make_material("EggScale", spec.get("primary_hex", "#047857"), roughness=0.28, metallic=0.45)
    mat_gold = make_material("EggTrim", spec.get("accent_hex", "#F59E0B"), roughness=0.26, metallic=0.76)
    mat_base = make_material("EggStand", spec.get("dark_hex", "#111827"), roughness=0.46, metallic=0.24)
    parts = []
    # Ornate clawed chalice display stand
    parts.append(_add_lathe_profile("EggStand", [(1.14, 0.0), (1.12, 0.20), (0.98, 0.32), (0.86, 0.40), (0.0, 0.40)], mat_base, segments=32))
    parts.append(add_cylinder("EggStandRing", (0, 0, 0.42), 0.92, 0.09, 32, mat_gold, bevel_width=0.02))
    for i in range(6):
        ang = (2.0 * math.pi * i) / 6.0
        claw_pts = [
            (math.cos(ang) * 0.86, math.sin(ang) * 0.86, 0.38),
            (math.cos(ang) * 0.98, math.sin(ang) * 0.98, 0.72),
            (math.cos(ang) * 0.94, math.sin(ang) * 0.94, 0.98),
        ]
        parts.append(_add_swept_tube(f"StandClaw_{i}", claw_pts, [0.09, 0.068, 0.025], mat_gold, segments=10, smooth=False))
    # Ovoid lathed dragon egg core
    egg_prof = []
    for k in range(21):
        t = k / 20.0
        z = 0.36 + t * 2.58
        ang = t * math.pi
        r = 1.00 * math.sin(ang) * (1.0 - 0.22 * t)
        egg_prof.append((r, z))
    parts.append(_add_lathe_profile("EggCore", egg_prof, mat_scale, segments=36))
    # 8 tight staggered rings of sharp faceted diamond scales from bottom cup to apex!
    tiers = [
        (0.62, 0.78, 14, 0.28, 0.46),
        (0.94, 0.92, 16, 0.29, 0.48),
        (1.26, 0.97, 16, 0.29, 0.50),
        (1.58, 0.95, 16, 0.28, 0.48),
        (1.90, 0.88, 14, 0.27, 0.46),
        (2.20, 0.75, 12, 0.25, 0.42),
        (2.48, 0.56, 10, 0.22, 0.38),
        (2.72, 0.34, 8, 0.18, 0.32),
    ]
    for ti, (zt, rt, count, sw, sl) in enumerate(tiers):
        for i in range(count):
            ang = (2.0 * math.pi * i) / count + (ti % 2) * (math.pi / count)
            n = Vector((math.cos(ang), math.sin(ang), 0.18 + 0.06 * ti)).normalized()
            pos = Vector((math.cos(ang) * rt, math.sin(ang) * rt, zt))
            up_d = Vector((-math.cos(ang) * 0.18, -math.sin(ang) * 0.18, 1.0)).normalized()
            parts.append(_add_pointed_scale(f"Scale_{ti}_{i}", pos, n, up_d, sw, sl, 0.16, mat_gold if (ti + i) % 4 == 0 else mat_scale))
    parts.append(_add_faceted_crystal("EggCrownTip", (0, 0, 2.86), (0, 0, 1), 0.34, 0.14, mat_gold, sides=6, tip_ratio=0.65))
    return parts


def build_spiral_cone(spec):
    """Viral Impossible Optical Illusion Spiral Cone Passthrough Fidget (nested helical ribs on bevelled base)."""
    mat_outer = make_material("ConeOuter", spec.get("primary_hex", "#2563EB"), roughness=0.28, metallic=0.35)
    mat_inner = make_material("ConeInner", spec.get("accent_hex", "#22D3EE"), roughness=0.24, metallic=0.45)
    mat_base = make_material("ConeBase", spec.get("dark_hex", "#0F172A"), roughness=0.45, metallic=0.25)
    parts = []
    parts.append(add_cylinder("ConePlinth", (0, 0, 0.16), 1.32, 0.32, 32, mat_base, bevel_width=0.04))
    # 22 stacked helical twisted star-profile slices creating the famous impossible spiral cone illusion
    for i in range(22):
        frac = i / 21.0
        z = 0.38 + frac * 2.45
        r_out = 1.18 * (1.0 - frac * 0.84)
        rot_z = frac * math.pi * 2.4
        parts.append(add_cylinder(f"HelixSlice_{i}", (0, 0, z), r_out, 0.16, 6, mat_outer if i % 2 == 0 else mat_inner, rotation=(0, 0, rot_z), bevel_width=0.02))
        parts.append(add_cylinder(f"HelixRib_{i}", (0, 0, z), r_out * 0.88, 0.18, 6, mat_inner if i % 2 == 0 else mat_outer, rotation=(0, 0, rot_z + math.pi / 6.0), bevel_width=0.02))
    parts.append(add_sphere("ConeApex", (0, 0, 2.94), 0.18, mat_inner, 16, 12))
    return parts


def build_book_nook(spec):
    """Viral Fantasy Bookshelf Insert Book Nook with slender gothic pointed archway, paneled stone walls, stairs & hanging lantern."""
    mat_wall = make_material("NookStone", spec.get("primary_hex", "#334155"), roughness=0.52, metallic=0.14)
    mat_gold = make_material("NookGold", spec.get("accent_hex", "#F59E0B"), roughness=0.28, metallic=0.72)
    mat_dark = make_material("NookShadow", spec.get("dark_hex", "#0F172A"), roughness=0.58, metallic=0.12)
    parts = []
    # Architectural bookshelf enclosure with beveled cornice trim & recessed side paneling
    parts.append(add_cube("NookFloor", (0, 0, 0.14), (1.92, 2.48, 0.28), mat_dark, 0.04, 2))
    parts.append(add_cube("NookRoof", (0, 0, 3.22), (1.98, 2.54, 0.22), mat_wall, 0.04, 2))
    parts.append(add_cube("NookCornice", (0, 0, 3.36), (2.08, 2.62, 0.10), mat_gold, 0.025, 2))
    parts.append(add_cube("NookBack", (0, 1.14, 1.68), (1.88, 0.24, 3.04), mat_dark, 0.04, 2))
    for s in (-1, 1):
        parts.append(add_cube(f"NookSide_{s}", (s * 0.85, 0, 1.68), (0.22, 2.46, 3.04), mat_wall, 0.04, 2))
        # Outer gothic relief ribs & horizontal stone string-course on exterior walls
        for ry in (-0.82, 0.0, 0.82):
            parts.append(add_cube(f"ExtPil_{s}_{ry}", (s * 0.96, ry, 1.68), (0.08, 0.16, 2.94), mat_dark, 0.02, 2))
        parts.append(add_cube(f"ExtCourse_{s}", (s * 0.97, 0, 1.12), (0.08, 2.44, 0.10), mat_gold, 0.015, 2))
        # Slender fluted front gothic column with plinth & capital
        parts.append(add_cube(f"ColPlinth_{s}", (s * 0.72, -1.16, 0.36), (0.24, 0.24, 0.24), mat_dark, 0.025, 2))
        parts.append(add_cylinder(f"FrontCol_{s}", (s * 0.72, -1.16, 1.38), 0.088, 1.92, 16, mat_gold, bevel_width=0.015))
        parts.append(add_cube(f"ColCap_{s}", (s * 0.72, -1.16, 2.34), (0.24, 0.24, 0.16), mat_gold, 0.02, 2))
        # Interior alley side pilasters & miniature recessed shelf ledges
        for ay in (-0.42, 0.38):
            parts.append(add_cylinder(f"InnerPil_{s}_{ay}", (s * 0.68, ay, 1.56), 0.085, 2.66, 12, mat_wall))
        for sz in (0.95, 1.52, 2.08):
            parts.append(add_cube(f"ShelfLedge_{s}_{sz}", (s * 0.68, -0.02, sz), (0.14, 0.66, 0.07), mat_gold, 0.015, 2))
    # Graceful pointed gothic front archway spanning twin capitals
    l_arch = [(-0.72, -1.16, 2.36), (-0.64, -1.16, 2.68), (-0.36, -1.16, 2.94), (0.0, -1.16, 3.12)]
    r_arch = [(0.72, -1.16, 2.36), (0.64, -1.16, 2.68), (0.36, -1.16, 2.94), (0.0, -1.16, 3.12)]
    parts.append(_add_swept_tube("GothicArchL", l_arch, [0.095, 0.088, 0.082, 0.09], mat_gold, segments=10))
    parts.append(_add_swept_tube("GothicArchR", r_arch, [0.095, 0.088, 0.082, 0.09], mat_gold, segments=10))
    parts.append(_add_faceted_crystal("ArchKeystone", (0, -1.20, 3.06), (0, -0.2, 1), 0.28, 0.11, mat_gold, sides=4, tip_ratio=0.65))
    # Stepped cobblestone alley stairs leading to glowing arched back portal
    for st in range(5):
        parts.append(add_cube(f"AlleyStep_{st}", (0, -0.78 + st * 0.36, 0.30 + st * 0.15), (1.36, 0.42, 0.16), mat_wall, 0.02, 2))
    parts.append(add_cylinder("BackPortal", (0, 0.96, 1.72), 0.52, 0.16, 24, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
    parts.append(add_cylinder("BackPortalInner", (0, 0.92, 1.72), 0.36, 0.14, 24, mat_wall, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    # Hanging brass lantern on slender rod anchored to ceiling
    parts.append(_add_limb_segment("LanternChain", (0, -0.54, 3.16), (0, -0.54, 2.54), 0.028, 0.028, mat_dark, segments=8))
    parts.append(add_cylinder("LanternCap", (0, -0.54, 2.54), 0.18, 0.10, 6, mat_dark, bevel_width=0.015))
    parts.append(add_cylinder("HangingLantern", (0, -0.54, 2.34), 0.14, 0.30, 6, mat_gold, bevel_width=0.02))
    parts.append(add_cylinder("LanternBot", (0, -0.54, 2.18), 0.17, 0.08, 6, mat_dark, bevel_width=0.015))
    return parts


def build_annoying_box(spec):
    """Viral 'Annoying' Bolt-Lock Gift & Card Puzzle Box studded with 16 hex bolts & sculpted gift bow."""
    mat_box = make_material("GiftBox", spec.get("primary_hex", "#DC2626"), roughness=0.36, metallic=0.18)
    mat_bow = make_material("GiftBow", spec.get("accent_hex", "#FACC15"), roughness=0.26, metallic=0.68)
    mat_bolt = make_material("GiftBolt", spec.get("dark_hex", "#1E293B"), roughness=0.34, metallic=0.62)
    parts = []
    # Main chamfered puzzle cube body + flanged lid seam
    parts.append(add_cube("BoxBody", (0, 0, 1.02), (2.20, 2.20, 2.04), mat_box, 0.09, 3))
    parts.append(add_cube("BoxLid", (0, 0, 2.14), (2.36, 2.36, 0.34), mat_box, 0.07, 3))
    # Crossed gift ribbon bands
    parts.append(add_cube("RibbonX", (0, 0, 1.18), (2.42, 0.42, 2.32), mat_bow, 0.03, 2))
    parts.append(add_cube("RibbonY", (0, 0, 1.18), (0.42, 2.42, 2.32), mat_bow, 0.03, 2))
    # 12 oversized perimeter hex-head locking bolts around the lid flange
    for sx in (-0.84, 0.0, 0.84):
        for sy in (-0.84, 0.84):
            if sx == 0 and sy == 0:
                continue
            parts.append(add_cylinder(f"BoltTop_{sx}_{sy}", (sx, sy, 2.36), 0.14, 0.18, 6, mat_bolt, bevel_width=0.02))
    for sy in (-0.42, 0.42):
        for sx in (-0.84, 0.84):
            parts.append(add_cylinder(f"BoltSide_{sx}_{sy}", (sx, sy, 2.36), 0.14, 0.18, 6, mat_bolt, bevel_width=0.02))
    # Sculpted 4-loop ribbon bow on top
    parts.append(add_sphere("BowKnot", (0, 0, 2.44), 0.24, mat_bow, 16, 12))
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0 + math.pi / 4.0
        parts.append(add_sphere(f"BowLoop_{i}", (math.cos(ang) * 0.42, math.sin(ang) * 0.42, 2.52), 0.26, mat_bow, 16, 12, scale=(1.25, 0.72, 0.85), rotation=(0, 0, ang)))
    return parts


def build_rugged_case(spec):
    """Viral Parametric Rugged Ribbed Storage Toolbox with reinforced corner bumpers, dual latches & handle."""
    mat_shell = make_material("RuggedShell", spec.get("primary_hex", "#1E293B"), roughness=0.44, metallic=0.16)
    mat_latch = make_material("RuggedLatch", spec.get("accent_hex", "#F97316"), roughness=0.34, metallic=0.25)
    mat_bumper = make_material("RuggedBumper", spec.get("dark_hex", "#0F172A"), roughness=0.58, metallic=0.12)
    parts = []
    # Main ribbed pelican-style shell + lid
    parts.append(add_cube("CaseLower", (0, 0, 0.54), (2.90, 2.10, 1.08), mat_shell, 0.10, 3))
    parts.append(add_cube("CaseUpper", (0, 0, 1.24), (2.96, 2.16, 0.42), mat_shell, 0.09, 3))
    parts.append(add_cube("CaseGasket", (0, 0, 1.04), (2.98, 2.18, 0.10), mat_latch, 0.02, 2))
    # 5 structural reinforcement ribs on lid & front
    for rx in (-0.96, -0.48, 0.0, 0.48, 0.96):
        parts.append(add_cube(f"LidRib_{rx}", (rx, 0, 1.48), (0.14, 1.88, 0.12), mat_bumper, 0.025, 2))
    # 4 heavy-duty corner bumpers
    for sx in (-1.38, 1.38):
        for sy in (-0.98, 0.98):
            parts.append(add_cube(f"Corner_{sx}_{sy}", (sx, sy, 0.78), (0.34, 0.34, 1.48), mat_bumper, 0.06, 2))
    # Dual front snap-latches + ergonomic carry handle
    for lx in (-0.76, 0.76):
        parts.append(add_cube(f"Latch_{lx}", (lx, -1.12, 0.94), (0.34, 0.18, 0.56), mat_latch, 0.035, 2))
    parts.append(add_cube("HandleBar", (0, -1.34, 0.72), (1.02, 0.14, 0.18), mat_bumper, 0.04, 2))
    for hx in (-0.44, 0.44):
        parts.append(add_cube(f"HandleArm_{hx}", (hx, -1.18, 0.72), (0.16, 0.32, 0.18), mat_bumper, 0.03, 2))
    return parts


def build_honeycomb_wall(spec):
    """Viral Modular Honeycomb Storage Wall (HSW) desk/wall hex-grid tile with interlocking peg hooks."""
    mat_hex = make_material("HSWGrid", spec.get("primary_hex", "#1E293B"), roughness=0.42, metallic=0.18)
    mat_hook = make_material("HSWHook", spec.get("accent_hex", "#22D3EE"), roughness=0.30, metallic=0.32)
    mat_base = make_material("HSWBase", spec.get("dark_hex", "#0F172A"), roughness=0.50, metallic=0.15)
    parts = []
    # Desk-standing angled base plinth
    parts.append(add_cube("HSWFoot", (0, 0, 0.16), (3.15, 1.05, 0.32), mat_base, 0.05, 3))
    # 3x3 staggered honeycomb hex cells standing upright
    hex_coords = [
        (-0.92, 0.88), (0.0, 0.88), (0.92, 0.88),
        (-0.46, 1.66), (0.46, 1.66),
        (-0.92, 2.44), (0.0, 2.44), (0.92, 2.44),
    ]
    for hi, (hx, hz) in enumerate(hex_coords):
        parts.append(add_cylinder(f"HexOuter_{hi}", (hx, 0, hz), 0.50, 0.34, 6, mat_hex, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
        parts.append(add_cylinder(f"HexRim_{hi}", (hx, -0.14, hz), 0.32, 0.14, 6, mat_hook if hi % 2 == 0 else mat_base, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    # 3 snap-in tool pegs projecting forward
    for px, pz in [(-0.92, 0.88), (0.0, 2.44), (0.92, 0.88)]:
        parts.append(add_cylinder(f"ToolPeg_{px}", (px, -0.44, pz), 0.10, 0.58, 12, mat_hook, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))
        parts.append(add_sphere(f"PegTip_{px}", (px, -0.74, pz + 0.06), 0.12, mat_hook, 12, 10))
    return parts


def build_infinity_cube(spec):
    """Viral Articulated Geometric Infinity Fidget Cube with 8 chamfered sub-cubes, recessed faces & hinge knuckles."""
    mat_a = make_material("InfCubeA", spec.get("primary_hex", "#6D28D9"), roughness=0.32, metallic=0.35)
    mat_b = make_material("InfCubeB", spec.get("accent_hex", "#22D3EE"), roughness=0.28, metallic=0.45)
    mat_hinge = make_material("InfHinge", spec.get("dark_hex", "#0F172A"), roughness=0.42, metallic=0.55)
    parts = []
    # 2x2x2 folded infinity cube cluster with visible chamfered sub-cubes & hinge barrels
    idx = 0
    for ix in (-0.64, 0.64):
        for iy in (-0.64, 0.64):
            for iz in (0.62, 1.88):
                parts.append(add_cube(f"SubCube_{idx}", (ix, iy, iz), (1.16, 1.16, 1.16), mat_a if idx % 2 == 0 else mat_b, 0.12, 3))
                parts.append(add_cube(f"SubInlay_{idx}", (ix * 1.03, iy * 1.03, iz), (0.72, 0.72, 0.72), mat_b if idx % 2 == 0 else mat_a, 0.05, 2))
                idx += 1
    # 8 precision print-in-place hinge barrels linking sub-cubes
    for hx in (-0.64, 0.64):
        for hz in (0.62, 1.88):
            parts.append(add_cylinder(f"HingeY_{hx}_{hz}", (hx, 0, hz), 0.14, 0.42, 16, mat_hinge, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    for hy in (-0.64, 0.64):
        parts.append(add_cylinder(f"HingeZ_{hy}", (0, hy, 1.25), 0.15, 0.48, 16, mat_hinge, rotation=(0, math.pi / 2, 0), bevel_width=0.02))
    return parts


def build_moon_lamp(spec):
    """Evergreen Viral Cratered Lunar Globe & Celestial Moon LED Lamp on a 3-prong architectural display cradle."""
    mat_moon = make_material("MoonSurface", spec.get("primary_hex", "#E7E5E4"), roughness=0.58, metallic=0.04)
    mat_crater = make_material("MoonCrater", spec.get("accent_hex", "#D6B26E"), roughness=0.62, metallic=0.10)
    mat_stand = make_material("MoonStand", spec.get("dark_hex", "#3E2723"), roughness=0.52, metallic=0.12)
    parts = []
    # 3-prong crossed minimalist cradle stand
    parts.append(add_cylinder("MoonStandRing", (0, 0, 0.22), 0.88, 0.16, 24, mat_stand, bevel_width=0.03))
    for i in range(3):
        ang = (2.0 * math.pi * i) / 3.0
        parts.append(add_cube(f"MoonProng_{i}", (math.cos(ang) * 0.72, math.sin(ang) * 0.72, 0.56), (0.16, 0.22, 0.88), mat_stand, 0.03, 2, rotation=(math.sin(ang) * 0.28, -math.cos(ang) * 0.28, ang)))
    # Sculpted lunar globe with 24 embossed impact crater rims across the surface
    mz = 1.66
    parts.append(add_sphere("LunarGlobe", (0, 0, mz), 1.18, mat_moon, 48, 32))
    golden_angle = math.pi * (3.0 - math.sqrt(5.0))
    for ci in range(24):
        y_u = 1.0 - (ci / 23.0) * 1.65 - 0.15
        y_u = max(-0.85, min(0.85, y_u))
        rad_at = math.sqrt(max(0.0, 1.0 - y_u * y_u))
        theta = golden_angle * ci
        cx, cy, cz_c = math.cos(theta) * rad_at * 1.14, math.sin(theta) * rad_at * 1.14, mz + y_u * 1.14
        cr = 0.12 + (ci % 4) * 0.045
        parts.append(add_sphere(f"Crater_{ci}", (cx, cy, cz_c), cr, mat_crater if ci % 3 == 0 else mat_moon, 14, 10, scale=(1.0, 1.0, 0.45)))
    return parts


def build_holiday_sleigh(spec):
    """Stylized holiday sleigh diorama with curved runners, gift crates & snow plinth."""
    mat_red = make_material("SleighRed", spec.get("primary_hex", "#B91C1C"), roughness=0.38, metallic=0.18)
    mat_gold = make_material("SleighGold", spec.get("accent_hex", "#EAB308"), roughness=0.25, metallic=0.72)
    mat_snow = make_material("SnowBase", spec.get("dark_hex", "#E5E7EB"), roughness=0.65, metallic=0.04)
    parts = []
    # Snow plinth
    parts.append(add_cube("SnowPlinth", (0, 0, 0.16), (2.4, 3.4, 0.32), mat_snow, 0.10, 3))
    # Twin golden sleigh runners + vertical struts
    for side in (-1, 1):
        sx = side * 0.72
        parts.append(add_cube(f"Runner_{side}", (sx, 0, 0.42), (0.14, 2.75, 0.14), mat_gold, 0.03, 2))
        parts.append(add_cube(f"RunnerCurl_{side}", (sx, -1.42, 0.62), (0.14, 0.42, 0.42), mat_gold, 0.04, 2, rotation=(math.radians(35), 0, 0)))
        for sy in (-0.75, 0.75):
            parts.append(add_cylinder(f"Strut_{side}_{sy}", (sx, sy, 0.68), 0.07, 0.42, 12, mat_gold))
    # Sleigh body + high backrest + side rails
    parts.append(add_cube("SleighFloor", (0, 0.05, 0.96), (1.58, 2.15, 0.24), mat_red, 0.06, 3))
    parts.append(add_cube("SleighBack", (0, 1.02, 1.56), (1.58, 0.24, 1.08), mat_red, 0.06, 3, rotation=(math.radians(14), 0, 0)))
    parts.append(add_cube("SleighDash", (0, -0.96, 1.32), (1.52, 0.22, 0.62), mat_red, 0.06, 3, rotation=(math.radians(-18), 0, 0)))
    for side in (-1, 1):
        parts.append(add_cube(f"SleighWall_{side}", (side * 0.74, 0.05, 1.28), (0.16, 1.95, 0.56), mat_red, 0.04, 2))
        parts.append(add_cube(f"SleighTrim_{side}", (side * 0.76, 0.05, 1.56), (0.18, 1.98, 0.10), mat_gold, 0.02, 2))
    # Stacked festive gift crates inside sleigh
    parts.append(add_cube("GiftBoxA", (-0.28, 0.25, 1.42), (0.58, 0.58, 0.58), mat_gold, 0.04, 2))
    parts.append(add_cube("GiftBoxB", (0.32, 0.18, 1.36), (0.52, 0.52, 0.48), mat_snow, 0.04, 2))
    parts.append(add_cube("GiftBoxC", (0.02, 0.42, 1.78), (0.44, 0.44, 0.44), mat_red, 0.04, 2))
    return parts


def build_botanical_bonsai(spec):
    """Sculptural Japanese Bonsai Tree in a fluted ceramic pot with nebari roots, gnarled S-curve trunk, stone moss mound & cloud foliage pads."""
    mat_foliage = make_material("BonsaiFoliage", spec.get("primary_hex", "#2E6F40"), roughness=0.56, metallic=0.05)
    mat_pot = make_material("BonsaiPot", spec.get("accent_hex", "#B45309"), roughness=0.38, metallic=0.22)
    mat_bark = make_material("BonsaiBark", spec.get("dark_hex", "#3E2C22"), roughness=0.72, metallic=0.05)
    mat_moss = make_material("BonsaiMoss", "#4D7C4A", roughness=0.78, metallic=0.02)
    mat_stone = make_material("BonsaiStone", "#64748B", roughness=0.72, metallic=0.05)
    parts = []

    # 1. Carved Tokoname-style ceramic bonsai pot on 4 corner feet
    for fx in (-1.04, 1.04):
        for fy in (-0.68, 0.68):
            parts.append(add_cube(f"PotFoot_{fx}_{fy}", (fx, fy, 0.10), (0.34, 0.28, 0.20), mat_bark, 0.04, 2))
    parts.append(add_cube("PotBase", (0, 0, 0.26), (2.56, 1.76, 0.18), mat_pot, 0.05, 3))
    parts.append(add_cube("PotBody", (0, 0, 0.56), (2.78, 1.96, 0.48), mat_pot, 0.09, 3))
    # Subtle fluted vertical ceramic ribs along front & back pot walls
    for rx in (-1.05, -0.70, -0.35, 0.0, 0.35, 0.70, 1.05):
        for sy in (-0.98, 0.98):
            parts.append(add_cylinder(f"PotFlute_{rx:.2f}_{sy:.2f}", (rx, sy, 0.56), 0.055, 0.42, 10, mat_pot, bevel_width=0.01))
    parts.append(add_cube("PotRim", (0, 0, 0.84), (2.94, 2.12, 0.14), mat_pot, 0.04, 3))
    parts.append(add_cube("PotBand", (0, 0, 0.74), (2.84, 2.02, 0.06), mat_bark, 0.015, 2))

    # 2. Sculpted moss mound & zen accent stones
    parts.append(add_sphere("MossMound", (-0.10, 0.0, 0.90), 0.88, mat_moss, 24, 14, scale=(1.32, 0.90, 0.26)))
    parts.append(add_sphere("ZenRockA", (0.76, -0.22, 0.98), 0.28, mat_stone, 10, 7, scale=(1.2, 0.9, 0.72)))
    set_smooth(parts[-1], False)
    parts.append(add_sphere("ZenRockB", (-0.82, 0.28, 0.96), 0.20, mat_stone, 9, 6, scale=(1.1, 0.9, 0.65)))
    set_smooth(parts[-1], False)

    # 3. Exposed nebari surface roots anchored cleanly into moss mound
    for ri, (rx, ry) in enumerate([(-0.62, -0.28), (-0.48, 0.34), (0.34, -0.32), (0.28, 0.26), (-0.16, -0.44)]):
        r_pts = [(-0.18, 0.0, 1.16), (rx * 0.6, ry * 0.6, 1.02), (rx, ry, 0.86)]
        parts.append(_add_swept_tube(f"Nebari_{ri}", r_pts, [0.14, 0.10, 0.05], mat_bark, segments=10))

    # 4. Gnarled sculptural S-curve main trunk
    trunk_pts = [
        (-0.20, 0.0, 0.92),
        (-0.32, 0.04, 1.32),
        (-0.10, -0.06, 1.72),
        (0.26, -0.04, 2.08),
        (0.18, 0.06, 2.48),
        (-0.10, 0.02, 2.86),
        (0.06, -0.02, 3.16),
    ]
    trunk_rads = [0.29, 0.24, 0.21, 0.175, 0.145, 0.115, 0.075]
    parts.append(_add_swept_tube("BonsaiTrunk", trunk_pts, trunk_rads, mat_bark, segments=16))

    # 5. Sweeping secondary branches & clustered layered cloud foliage pads (zero floating pads!)
    branches = [
        ([(-0.14, -0.05, 1.68), (-0.64, -0.14, 1.88), (-1.04, -0.10, 1.98)], [0.11, 0.08, 0.05], (1.02, 0.80, 0.34)),
        ([(0.24, -0.04, 2.04), (0.78, -0.12, 2.20), (1.16, -0.06, 2.28)], [0.105, 0.075, 0.048], (0.98, 0.78, 0.32)),
        ([(0.16, 0.06, 2.42), (0.56, 0.36, 2.60), (0.82, 0.42, 2.68)], [0.09, 0.065, 0.042], (0.82, 0.70, 0.28)),
        ([(-0.08, 0.04, 2.74), (-0.54, 0.18, 2.90), (-0.82, 0.12, 2.96)], [0.085, 0.060, 0.040], (0.82, 0.68, 0.28)),
        ([(0.02, -0.02, 3.04), (0.06, -0.02, 3.24)], [0.072, 0.045], (0.96, 0.78, 0.32)),
        ([(0.06, -0.05, 1.90), (-0.28, -0.34, 2.18), (-0.54, -0.46, 2.38)], [0.088, 0.062, 0.042], (0.68, 0.60, 0.26)),
    ]
    for bi, (bpts, brads, pscale) in enumerate(branches):
        parts.append(_add_swept_tube(f"Branch_{bi}", bpts, brads, mat_bark, segments=12))
        tip = Vector(bpts[-1])
        # Multi-lobe organic cloud pad directly anchored around each branch tip
        parts.append(add_sphere(f"CloudMain_{bi}", tuple(tip + Vector((0, 0, 0.10))), 0.48, mat_foliage, 20, 12, scale=pscale))
        for li in range(3):
            lang = (2.0 * math.pi * li) / 3.0 + bi * 0.7
            loff = Vector((math.cos(lang) * pscale[0] * 0.32, math.sin(lang) * pscale[1] * 0.30, 0.06 + (li % 2) * 0.05))
            parts.append(add_sphere(f"CloudLobe_{bi}_{li}", tuple(tip + loff), 0.32, mat_foliage, 16, 10, scale=(pscale[0] * 0.85, pscale[1] * 0.85, pscale[2] * 1.05)))
    return parts


def build_chess_guardian(spec):
    """Museum-grade Staunton Royal Chess Piece Collector Sculpture (king/queen/knight/rook/bishop/pawn variants via spec['id'])."""
    mat_body = make_material("ChessBody", spec.get("primary_hex", "#1E293B"), roughness=0.30, metallic=0.28)
    mat_gold = make_material("ChessGold", spec.get("accent_hex", "#E5B454"), roughness=0.26, metallic=0.78)
    mat_base = make_material("ChessPlinth", spec.get("dark_hex", "#0F172A"), roughness=0.46, metallic=0.22)
    slug = spec.get("id", "").lower()

    if "queen" in slug:
        piece = "queen"
    elif "knight" in slug:
        piece = "knight"
    elif "rook" in slug:
        piece = "rook"
    elif "bishop" in slug:
        piece = "bishop"
    elif "pawn" in slug:
        piece = "pawn"
    else:
        piece = "king"

    parts = []
    # Shared weighted museum octagon plinth & brass collar inlay
    parts.append(add_cylinder("ChessPlinth", (0, 0, 0.14), 1.34, 0.28, 8, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("ChessPlinthRing", (0, 0, 0.30), 1.18, 0.06, 36, mat_gold, bevel_width=0.015))
    build_rivet_ring("ChessPlinthRivets", (0, 0), 1.24, 0.14, 8, 0.036, mat_gold, parts)

    if piece == "king":
        prof = [
            (1.06, 0.32), (1.06, 0.44), (0.94, 0.56), (0.98, 0.64), (0.82, 0.78),
            (0.62, 1.06), (0.48, 1.48), (0.42, 1.88), (0.58, 2.02), (0.72, 2.10),
            (0.64, 2.20), (0.46, 2.28), (0.58, 2.52), (0.72, 2.86), (0.64, 3.04),
            (0.42, 3.16), (0.20, 3.22), (0.0, 3.22),
        ]
        parts.append(_add_lathe_profile("KingBody", prof, mat_body, segments=48))
        for rz, rr in [(0.58, 0.96), (2.10, 0.74), (2.94, 0.70)]:
            parts.append(add_cylinder(f"KingGoldRing_{rz:.2f}", (0, 0, rz), rr, 0.075, 40, mat_gold, bevel_width=0.018))
        # Imperial orb + beveled Maltese cross finial (distinct depths prevent coplanar Z-fighting!)
        parts.append(add_sphere("KingOrb", (0, 0, 3.30), 0.19, mat_gold, 20, 14))
        parts.append(add_cube("KingCrossV", (0, 0, 3.68), (0.14, 0.15, 0.56), mat_gold, 0.025, 2))
        parts.append(add_cube("KingCrossH", (0, 0, 3.74), (0.48, 0.115, 0.14), mat_gold, 0.025, 2))

    elif piece == "queen":
        prof = [
            (1.04, 0.32), (1.04, 0.44), (0.92, 0.56), (0.94, 0.64), (0.76, 0.80),
            (0.56, 1.12), (0.44, 1.56), (0.38, 1.92), (0.56, 2.04), (0.70, 2.12),
            (0.62, 2.22), (0.46, 2.30), (0.62, 2.66), (0.74, 2.94), (0.58, 2.96),
            (0.42, 2.86), (0.28, 3.04), (0.0, 3.12),
        ]
        parts.append(_add_lathe_profile("QueenBody", prof, mat_body, segments=48))
        for rz, rr in [(0.58, 0.94), (2.12, 0.72), (2.88, 0.72)]:
            parts.append(add_cylinder(f"QueenGoldRing_{rz:.2f}", (0, 0, rz), rr, 0.075, 40, mat_gold, bevel_width=0.018))
        # 8-point coronet spikes with pearl tips + central orb finial
        for i in range(8):
            ang = (2.0 * math.pi * i) / 8.0
            px, py = math.cos(ang) * 0.68, math.sin(ang) * 0.68
            parts.append(_add_faceted_crystal(f"Coronet_{i}", (px, py, 2.90), (math.cos(ang) * 0.25, math.sin(ang) * 0.25, 0.96), 0.34, 0.09, mat_gold, sides=5, tip_ratio=0.55))
            parts.append(add_sphere(f"CoronetPearl_{i}", (math.cos(ang) * 0.76, math.sin(ang) * 0.76, 3.24), 0.068, mat_gold, 12, 10))
        parts.append(add_sphere("QueenOrb", (0, 0, 3.20), 0.22, mat_gold, 22, 14))
        parts.append(add_sphere("QueenTip", (0, 0, 3.46), 0.095, mat_gold, 14, 10))

    elif piece == "rook":
        prof = [
            (1.06, 0.32), (1.06, 0.48), (0.94, 0.62), (0.82, 0.84), (0.68, 1.38),
            (0.62, 2.02), (0.72, 2.26), (0.88, 2.46), (0.88, 2.86), (0.60, 2.86),
            (0.60, 2.66), (0.0, 2.66),
        ]
        parts.append(_add_lathe_profile("RookBody", prof, mat_body, segments=48))
        for rz, rr in [(0.60, 0.96), (2.28, 0.76), (2.82, 0.90)]:
            parts.append(add_cylinder(f"RookGoldRing_{rz:.2f}", (0, 0, rz), rr, 0.08, 40, mat_gold, bevel_width=0.018))
        # 6 fortified battlement merlons + recessed arrow slit accents
        for i in range(6):
            ang = (2.0 * math.pi * i) / 6.0
            parts.append(add_cube(f"RookMerlon_{i}", (math.cos(ang) * 0.74, math.sin(ang) * 0.74, 3.06), (0.34, 0.24, 0.38), mat_body, 0.03, 2, rotation=(0, 0, ang)))
            parts.append(add_cube(f"RookCap_{i}", (math.cos(ang) * 0.74, math.sin(ang) * 0.74, 3.28), (0.38, 0.28, 0.075), mat_gold, 0.015, 2, rotation=(0, 0, ang)))
        for i in range(4):
            ang = (2.0 * math.pi * i) / 4.0 + math.pi / 4.0
            parts.append(add_cube(f"RookSlit_{i}", (math.cos(ang) * 0.65, math.sin(ang) * 0.65, 1.56), (0.10, 0.12, 0.44), mat_gold, 0.015, 2, rotation=(0, 0, ang)))

    elif piece == "bishop":
        prof = [
            (1.02, 0.32), (1.02, 0.44), (0.90, 0.56), (0.92, 0.64), (0.72, 0.84),
            (0.54, 1.24), (0.42, 1.72), (0.58, 1.90), (0.68, 1.98), (0.58, 2.08),
            (0.42, 2.18), (0.60, 2.52), (0.62, 2.74), (0.46, 3.02), (0.24, 3.20),
            (0.0, 3.26),
        ]
        parts.append(_add_lathe_profile("BishopBody", prof, mat_body, segments=48))
        for rz, rr in [(0.58, 0.92), (1.98, 0.70)]:
            parts.append(add_cylinder(f"BishopGoldRing_{rz:.2f}", (0, 0, rz), rr, 0.075, 40, mat_gold, bevel_width=0.018))
        # Iconic diagonal gold mitre inlay slash across the bishop cap
        parts.append(add_cube("BishopMitreBand", (0.20, -0.34, 2.78), (0.14, 0.58, 0.54), mat_gold, 0.025, 2, rotation=(math.radians(-26), math.radians(32), 0)))
        parts.append(add_sphere("BishopFinial", (0, 0, 3.36), 0.16, mat_gold, 18, 12))

    elif piece == "pawn":
        prof = [
            (0.98, 0.32), (0.98, 0.44), (0.86, 0.58), (0.88, 0.66), (0.68, 0.84),
            (0.52, 1.18), (0.40, 1.62), (0.36, 1.88), (0.56, 2.00), (0.62, 2.08),
            (0.54, 2.16), (0.36, 2.24), (0.0, 2.24),
        ]
        parts.append(_add_lathe_profile("PawnBody", prof, mat_body, segments=48))
        for rz, rr in [(0.60, 0.88), (2.08, 0.64)]:
            parts.append(add_cylinder(f"PawnGoldRing_{rz:.2f}", (0, 0, rz), rr, 0.075, 40, mat_gold, bevel_width=0.018))
        parts.append(add_sphere("PawnHead", (0, 0, 2.66), 0.52, mat_body, 32, 20))
        parts.append(add_cylinder("PawnNeckHalo", (0, 0, 2.20), 0.44, 0.07, 32, mat_gold, bevel_width=0.015))

    else:  # knight — sculpted royal armored warhorse crest on Staunton pedestal
        base_prof = [
            (1.06, 0.32), (1.06, 0.46), (0.94, 0.60), (0.96, 0.68), (0.78, 0.86),
            (0.68, 1.04), (0.76, 1.14), (0.66, 1.24), (0.0, 1.24),
        ]
        parts.append(_add_lathe_profile("KnightBase", base_prof, mat_body, segments=48))
        parts.append(add_cylinder("KnightCollar", (0, 0, 1.14), 0.78, 0.08, 40, mat_gold, bevel_width=0.018))
        # Arched sculpted horse neck & head via smooth swept tube
        neck_pts = [
            (0.0, 0.14, 1.10),
            (0.0, 0.36, 1.56),
            (0.0, 0.38, 2.12),
            (0.0, 0.22, 2.58),
            (0.0, -0.10, 2.74),
            (0.0, -0.52, 2.54),
            (0.0, -0.84, 2.24),
        ]
        neck_rads = [0.56, 0.52, 0.46, 0.42, 0.39, 0.29, 0.20]
        parts.append(_add_swept_tube("KnightNeck", neck_pts, neck_rads, mat_body, segments=20))
        # Sculpted chest breastplate blended cleanly into neck, tapered muzzle bridle & twin pointed ears
        parts.append(add_sphere("KnightChest", (0, -0.06, 1.46), 0.44, mat_body, 22, 14, scale=(0.86, 0.88, 1.18)))
        parts.append(add_cube("KnightBridle", (0, -0.54, 2.48), (0.58, 0.12, 0.12), mat_gold, 0.025, 2, rotation=(math.radians(38), 0, 0)))
        parts.append(add_cube("KnightMuzzle", (0, -0.84, 2.24), (0.30, 0.34, 0.24), mat_body, 0.06, 2, rotation=(math.radians(40), 0, 0)))
        for s in (-1, 1):
            parts.append(add_sphere(f"KnightEye_{s}", (s * 0.28, -0.16, 2.66), 0.085, mat_gold, 14, 10))
            parts.append(_add_faceted_crystal(f"KnightEar_{s}", (s * 0.20, 0.24, 2.86), (s * 0.22, -0.18, 0.96), 0.48, 0.12, mat_body, sides=4, tip_ratio=0.72))
        # Layered sculpted golden armored mane crest arching down back of neck
        for mi in range(7):
            t = mi / 6.0
            my = 0.44 + math.sin(t * math.pi) * 0.32
            mz = 2.94 - t * 1.48
            parts.append(add_cube(f"KnightMane_{mi}", (0, my, mz), (0.14, 0.34, 0.26), mat_gold if mi % 2 == 0 else mat_body, 0.025, 2, rotation=(math.radians(-22 - t * 18), 0, 0)))
    return parts


def build_mecha_bust(spec):
    """High-Detail Sci-Fi Mecha Display Bust with articulated armor collar, chamfered optic visor, hydraulic neck pistons & louvered shoulder pods."""
    mat_armor = make_material("MechaArmor", spec.get("primary_hex", "#334155"), roughness=0.34, metallic=0.42)
    mat_accent = make_material("MechaVisor", spec.get("accent_hex", "#38BDF8"), roughness=0.22, metallic=0.68)
    mat_frame = make_material("MechaFrame", spec.get("dark_hex", "#0F172A"), roughness=0.48, metallic=0.36)
    parts = []

    # Heavy beveled display plinth with brass/cyan nameplate & corner bolts
    parts.append(add_cube("MechaPlinthBot", (0, 0, 0.18), (2.36, 1.72, 0.36), mat_frame, 0.06, 3))
    parts.append(add_cube("MechaPlinthMid", (0, 0, 0.48), (1.96, 1.38, 0.28), mat_armor, 0.05, 3))
    parts.append(add_cube("MechaPlaque", (0, -0.71, 0.46), (1.16, 0.08, 0.18), mat_accent, 0.02, 2))
    for sx in (-1.0, 1.0):
        for sy in (-0.68, 0.68):
            parts.append(add_cylinder(f"PlinthBolt_{sx}_{sy}", (sx, sy, 0.38), 0.065, 0.08, 6, mat_accent, bevel_width=0.01))

    # Layered Armored Chest Core, Sternum Vent & Articulated Collar
    parts.append(add_cube("BustCore", (0, 0.04, 1.16), (1.84, 1.16, 1.12), mat_frame, 0.12, 3))
    parts.append(add_cube("ChestPlateF", (0, -0.48, 1.24), (1.42, 0.30, 0.88), mat_armor, 0.08, 3, rotation=(math.radians(-10), 0, 0)))
    parts.append(add_cylinder("ReactorBezel", (0, -0.64, 1.22), 0.24, 0.14, 8, mat_frame, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    parts.append(add_cylinder("ReactorCore", (0, -0.70, 1.22), 0.15, 0.10, 24, mat_accent, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))
    # Rear dorsal spine pack
    parts.append(add_cube("BackPack", (0, 0.62, 1.22), (1.12, 0.42, 0.92), mat_armor, 0.06, 3))
    # High armored gorget collar framing the hydraulic neck
    parts.append(add_cube("CollarBack", (0, 0.32, 1.84), (1.18, 0.44, 0.36), mat_armor, 0.06, 2, rotation=(math.radians(18), 0, 0)))
    for s in (-1, 1):
        parts.append(add_cube(f"CollarSide_{s}", (s * 0.58, -0.06, 1.78), (0.28, 0.82, 0.30), mat_armor, 0.04, 2, rotation=(0, s * math.radians(-18), 0)))
        # Shoulder armor pods with 3 louvered exhaust vent slats
        parts.append(add_cube(f"ShoulderPod_{s}", (s * 1.18, 0.02, 1.38), (0.72, 0.96, 0.82), mat_armor, 0.09, 3, rotation=(0, s * math.radians(14), 0)))
        parts.append(add_cube(f"ShoulderTrim_{s}", (s * 1.24, 0.02, 1.78), (0.58, 0.78, 0.12), mat_accent, 0.025, 2, rotation=(0, s * math.radians(14), 0)))
        for vi in range(3):
            parts.append(add_cube(f"Vent_{s}_{vi}", (s * 1.54, -0.04, 1.18 + vi * 0.18), (0.08, 0.54, 0.08), mat_frame, 0.015, 1, rotation=(0, s * math.radians(14), 0)))

    # Neck Spine Core + Twin Angled Hydraulic Pistons
    parts.append(add_cylinder("NeckSpine", (0, 0.04, 1.98), 0.28, 0.58, 16, mat_frame, bevel_width=0.02))
    for s in (-1, 1):
        parts.append(_add_limb_segment(f"PistonL_{s}", (s * 0.42, -0.14, 1.66), (s * 0.28, -0.08, 2.22), 0.072, 0.056, mat_accent, segments=12))
        parts.append(_add_limb_segment(f"PistonR_{s}", (s * 0.36, 0.24, 1.68), (s * 0.26, 0.14, 2.20), 0.068, 0.052, mat_frame, segments=12))

    # Angular Sci-Fi Mecha Helmet, Chamfered Optic Visor, Jaw Vents & Swept V-Fin Telemetry Antennae
    hz = 2.48
    parts.append(add_cube("HelmMain", (0, 0.04, hz), (0.98, 1.12, 0.78), mat_armor, 0.14, 3))
    parts.append(add_cube("HelmCrestRidge", (0, 0.02, hz + 0.44), (0.28, 1.02, 0.22), mat_frame, 0.04, 2))
    parts.append(add_cube("HelmBrow", (0, -0.44, hz + 0.24), (0.88, 0.28, 0.18), mat_armor, 0.04, 2, rotation=(math.radians(14), 0, 0)))
    parts.append(add_cube("OpticVisor", (0, -0.54, hz + 0.02), (0.78, 0.16, 0.22), mat_accent, 0.03, 2))
    parts.append(add_cube("JawMask", (0, -0.46, hz - 0.24), (0.62, 0.28, 0.28), mat_frame, 0.04, 2, rotation=(math.radians(-10), 0, 0)))
    for ji in (-0.16, 0.0, 0.16):
        parts.append(add_cube(f"BreathSlit_{ji}", (ji, -0.60, hz - 0.24), (0.05, 0.06, 0.18), mat_accent, 0.01, 1))
    # Swept telemetry V-fins & ear sensor pods
    parts.append(add_sphere("VFinHub", (0, -0.56, hz + 0.34), 0.11, mat_accent, 14, 10, scale=(1.0, 0.55, 1.1)))
    for s in (-1, 1):
        parts.append(add_cylinder(f"EarPod_{s}", (s * 0.56, 0.04, hz), 0.20, 0.16, 16, mat_frame, rotation=(0, math.pi / 2, 0), bevel_width=0.02))
        parts.append(add_cylinder(f"EarCap_{s}", (s * 0.64, 0.04, hz), 0.12, 0.08, 16, mat_accent, rotation=(0, math.pi / 2, 0), bevel_width=0.015))
        vfin_pts = [(0, -0.56, hz + 0.36), (s * 0.44, -0.50, hz + 0.62), (s * 0.92, -0.34, hz + 0.92)]
        parts.append(_add_swept_tube(f"VFin_{s}", vfin_pts, [0.062, 0.048, 0.018], mat_accent, segments=8, smooth=False))
        # Tall rear telemetry blade antenna
        parts.append(_add_limb_segment(f"TelemetryAnt_{s}", (s * 0.54, 0.24, hz + 0.18), (s * 0.62, 0.46, hz + 0.96), 0.042, 0.018, mat_armor, segments=8))
    return parts


def build_temple_torana_lamp(spec):
    """Ornate Indian Heritage Mandir Bell & Lotus Pillar Tea-Light Lamp with carved twin columns, hanging bell & stepped Padma base."""
    mat_bronze = make_temple_material("MandirBronze", spec.get("primary_hex", "#B45309"), "#231206", roughness=0.32, metallic=0.68)
    mat_gold = make_temple_material("MandirGold", spec.get("accent_hex", "#EAB308"), "#3B2408", roughness=0.24, metallic=0.84)
    mat_stone = make_temple_material("MandirPlinth", spec.get("dark_hex", "#2A1F1A"), "#0D0906", roughness=0.50, metallic=0.26)
    parts = []

    # 1. Stepped Padma (Lotus) plinth & central tea-light diya bowl
    parts.append(_add_lathe_profile("MandirBase", [(1.68, 0.0), (1.68, 0.18), (1.52, 0.28), (1.46, 0.42), (1.28, 0.52), (0.0, 0.52)], mat_stone, segments=16, smooth=False))
    parts.append(add_cylinder("MandirTrimRing", (0, 0, 0.46), 1.48, 0.08, 36, mat_gold, bevel_width=0.02))
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        parts.append(add_sphere(f"BasePetal_{i}", (math.cos(ang) * 1.38, math.sin(ang) * 1.38, 0.34), 0.20, mat_gold, 12, 8, scale=(0.72, 1.15, 0.48)))
    # Central concave hollow diya tea-light cradle (real recessed candle well!)
    diya_prof = [(0.66, 0.50), (0.76, 0.64), (0.68, 0.88), (0.54, 0.88), (0.50, 0.66), (0.0, 0.66)]
    parts.append(_add_lathe_profile("TeaLightBowl", diya_prof, mat_bronze, segments=36))
    rim_pts = [(math.cos(2 * math.pi * i / 36) * 0.61, math.sin(2 * math.pi * i / 36) * 0.61, 0.88) for i in range(37)]
    parts.append(_add_swept_tube("TeaLightRimRing", rim_pts, [0.068] * 37, mat_gold, segments=12, cap_ends=True))

    # 2. Twin carved turned Mandir pillars with filigree rings
    pillar_prof = [
        (0.24, 0.48), (0.24, 0.68), (0.16, 0.82), (0.14, 1.35), (0.20, 1.50),
        (0.14, 1.65), (0.13, 2.28), (0.19, 2.44), (0.15, 2.60), (0.24, 2.74), (0.24, 2.88),
    ]
    for s in (-1, 1):
        px = s * 1.16
        parts.append(_add_lathe_profile(f"MandirPillar_{s}", pillar_prof, mat_bronze, segments=24, location=(px, 0.0, 0.0)))
        for rz in (0.72, 1.50, 2.44, 2.82):
            parts.append(add_cylinder(f"Filigree_{s}_{rz:.2f}", (px, 0.0, rz), 0.22, 0.08, 20, mat_gold, bevel_width=0.018))

    # 3. Carved Makara Torana Architrave, stepped Gopuram lintel & Kalasha apex spire
    parts.append(add_cube("Architrave", (0, 0, 2.94), (2.82, 0.48, 0.22), mat_gold, 0.04, 2))
    parts.append(add_cube("GopuramStep1", (0, 0, 3.16), (2.34, 0.42, 0.22), mat_bronze, 0.04, 2))
    parts.append(add_cube("GopuramStep2", (0, 0, 3.36), (1.72, 0.36, 0.18), mat_gold, 0.03, 2))
    arch_pts = [(math.cos(math.pi * i / 20) * 1.06, 0.0, 2.26 + math.sin(math.pi * i / 20) * 0.62) for i in range(21)]
    parts.append(_add_swept_tube("InnerTorana", arch_pts, [0.085] * 21, mat_gold, segments=12))
    parts.append(_add_lathe_profile("MandirKalasha", [(0.24, 3.44), (0.28, 3.58), (0.16, 3.74), (0.08, 3.88), (0.0, 4.02)], mat_gold, segments=24))
    for s in (-1, 1):
        parts.append(_add_lathe_profile(f"SideKalasha_{s}", [(0.11, 3.04), (0.13, 3.14), (0.05, 3.26), (0.0, 3.36)], mat_gold, segments=16, location=(s * 1.16, 0.0, 0.0)))

    # 4. Hanging turned brass temple bell suspended solidly by rod from arch apex!
    parts.append(_add_limb_segment("BellRod", (0, 0, 2.90), (0, 0, 2.24), 0.045, 0.045, mat_gold, segments=12))
    bell_prof = [
        (0.06, 2.28), (0.16, 2.22), (0.20, 2.02), (0.24, 1.78),
        (0.36, 1.56), (0.42, 1.48), (0.34, 1.48), (0.26, 1.62), (0.0, 1.62),
    ]
    parts.append(_add_lathe_profile("TempleBell", bell_prof, mat_gold, segments=32))
    parts.append(add_sphere("BellClapper", (0, 0, 1.46), 0.095, mat_bronze, 16, 12))
    build_rivet_ring("BellFiligree", (0, 0), 0.255, 1.74, 14, 0.032, mat_bronze, parts)
    return parts


def build_kinetic_windmill(spec):
    """Precision Mechanical Miniature Windmill / Orrery Tower with geared nacelle, riveted blades, spiral stair shaft & stone courtyard plinth."""
    mat_tower = make_material("WindTower", spec.get("primary_hex", "#475569"), roughness=0.52, metallic=0.18)
    mat_brass = make_material("WindBrass", spec.get("accent_hex", "#D9A441"), roughness=0.26, metallic=0.78)
    mat_base = make_material("WindPlinth", spec.get("dark_hex", "#1E293B"), roughness=0.58, metallic=0.14)
    parts = []

    # 1. Octagonal cobblestone courtyard plinth with steps & corner bollards
    parts.append(_add_lathe_profile("CourtPlinth", [(1.68, 0.0), (1.68, 0.24), (1.56, 0.34), (0.0, 0.34)], mat_base, segments=8, smooth=False))
    parts.append(add_cylinder("CourtRing", (0, 0, 0.36), 1.42, 0.06, 8, mat_brass, bevel_width=0.015))
    for st in range(3):
        parts.append(add_cube(f"CourtStep_{st}", (0, -1.52 + st * 0.14, 0.08 + st * 0.09), (0.72, 0.26, 0.10), mat_tower, 0.015, 2))
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0 + math.pi / 4.0
        parts.append(add_cylinder(f"Bollard_{i}", (math.cos(ang) * 1.38, math.sin(ang) * 1.38, 0.48), 0.09, 0.30, 12, mat_brass, bevel_width=0.02))

    # 2. Tapered masonry/iron tower shaft with doorway & upper balcony gallery
    tower_prof = [(0.92, 0.32), (0.78, 1.15), (0.64, 2.05), (0.58, 2.48), (0.86, 2.58), (0.86, 2.72), (0.56, 2.72), (0.56, 2.94), (0.0, 2.94)]
    parts.append(_add_lathe_profile("TowerShaft", tower_prof, mat_tower, segments=24))
    parts.append(add_cube("TowerDoor", (0, -0.84, 0.72), (0.42, 0.18, 0.68), mat_brass, 0.03, 2))
    # Wrapping spiral external staircase firmly embedded into the tapered shaft!
    for si in range(16):
        t = si / 15.0
        ang = -math.pi * 0.35 + t * math.pi * 2.15
        sz = 0.44 + t * 2.08
        sr = 0.82 - t * 0.24
        parts.append(add_cube(f"SpiralStep_{si}", (math.cos(ang) * sr, math.sin(ang) * sr, sz), (0.38, 0.18, 0.095), mat_brass, 0.015, 1, rotation=(0, 0, ang)))
    # Connected vertical balustrade posts + continuous top handrail ring (zero floating spheres!)
    for bi in range(12):
        ang = (2.0 * math.pi * bi) / 12.0
        parts.append(add_cylinder(f"GalleryPost_{bi}", (math.cos(ang) * 0.80, math.sin(ang) * 0.80, 2.84), 0.032, 0.28, 10, mat_brass, bevel_width=0.008))
    rail_pts = [(math.cos(2 * math.pi * i / 36) * 0.80, math.sin(2 * math.pi * i / 36) * 0.80, 2.96) for i in range(37)]
    parts.append(_add_swept_tube("GalleryHandrail", rail_pts, [0.038] * 37, mat_brass, segments=10, cap_ends=True))

    # 3. Geared swivel nacelle housing & brass rear rudder tail-vane
    nz = 3.12
    parts.append(add_cylinder("NacelleBaseGear", (0, 0, 2.94), 0.62, 0.12, 20, mat_brass, bevel_width=0.02))
    parts.append(add_cube("NacelleBody", (0, 0.06, nz), (0.68, 1.08, 0.56), mat_tower, 0.08, 3))
    parts.append(add_cube("NacelleRoof", (0, 0.06, nz + 0.30), (0.76, 1.16, 0.12), mat_brass, 0.03, 2))
    parts.append(_add_limb_segment("TailBoom", (0, 0.56, nz), (0, 1.38, nz + 0.08), 0.06, 0.045, mat_brass, segments=10))
    parts.append(add_cube("TailVane", (0, 1.48, nz + 0.12), (0.07, 0.48, 0.68), mat_brass, 0.02, 2, rotation=(math.radians(-10), 0, 0)))

    # 4. Forward rotor hub, spun nose cone & 4 riveted sail blades
    parts.append(add_cylinder("RotorAxle", (0, -0.62, nz), 0.14, 0.36, 20, mat_brass, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    parts.append(_add_lathe_profile("RotorCone", [(0.24, 0.0), (0.20, 0.18), (0.08, 0.38), (0.0, 0.48)], mat_brass, segments=20, location=(0, -0.78, nz), rotation=(math.radians(90), 0, 0)))
    for bi in range(4):
        ang = (2.0 * math.pi * bi) / 4.0 + math.pi / 4.0
        ca, sa = math.cos(ang), math.sin(ang)
        parts.append(_add_limb_segment(f"BladeSpar_{bi}", (0, -0.78, nz), (ca * 1.46, -0.78, nz + sa * 1.46), 0.052, 0.032, mat_brass, segments=10))
        parts.append(add_cube(f"BladeSail_{bi}", (ca * 0.92, -0.74, nz + sa * 0.92), (0.34, 0.06, 1.12), mat_tower if bi % 2 == 0 else mat_brass, 0.015, 2, rotation=(0, -ang + math.pi / 2, 0)))
        parts.append(add_sphere(f"BladeRivet_{bi}", (ca * 0.48, -0.80, nz + sa * 0.48), 0.048, mat_brass, 10, 8))
    return parts


def build_artisan_bookend(spec):
    """Heavy Sculptural Architectural L-Bracket Bookend (gothic arch / geometric crystal / mountain cliff relief via spec['id'])."""
    mat_stone = make_material("BookendStone", spec.get("primary_hex", "#334155"), roughness=0.48, metallic=0.18)
    mat_accent = make_material("BookendAccent", spec.get("accent_hex", "#D9A441"), roughness=0.26, metallic=0.76)
    mat_dark = make_material("BookendBase", spec.get("dark_hex", "#0F172A"), roughness=0.54, metallic=0.16)
    slug = spec.get("id", "").lower()
    parts = []

    # Heavy weighted L-bracket base & flat book-slide tongue plate + corner rivets
    parts.append(add_cube("BasePlate", (0, -0.36, 0.14), (2.28, 2.24, 0.28), mat_dark, 0.05, 3))
    parts.append(add_cube("BaseTrim", (0, -0.36, 0.30), (2.14, 2.10, 0.07), mat_accent, 0.02, 2))
    parts.append(add_cube("BackWall", (0, 0.56, 1.72), (2.18, 0.42, 3.04), mat_stone, 0.06, 3))
    parts.append(add_cube("WallCap", (0, 0.56, 3.28), (2.28, 0.52, 0.16), mat_accent, 0.03, 2))
    for rx in (-0.92, 0.92):
        for ry in (-1.28, 0.14):
            parts.append(add_cylinder(f"BaseRivet_{rx}_{ry}", (rx, ry, 0.34), 0.085, 0.09, 6, mat_accent, bevel_width=0.015))

    if "mountain" in slug or "cliff" in slug or "peak" in slug:
        # Dramatic sculpted layered mountain cliff relief rising out of the L-bracket
        peaks = [
            (-0.56, -0.02, 2.18, 0.62, mat_stone),
            (0.58, -0.08, 1.94, 0.58, mat_stone),
            (0.02, 0.12, 2.86, 0.78, mat_dark),
            (-0.14, -0.34, 1.56, 0.56, mat_accent),
            (0.34, -0.36, 1.24, 0.44, mat_accent),
        ]
        for pi, (px, py, ph, pr, pmat) in enumerate(peaks):
            parts.append(_add_faceted_crystal(f"CliffPeak_{pi}", (px, py, 0.24), (0, 0.05, 1), ph, pr, pmat, sides=4, tip_ratio=0.84))
    elif "crystal" in slug or "geode" in slug or "prism" in slug:
        # Geometric erupting quartz crystal relief crest
        crystals = [
            (0.0, 0.06, (0.04, -0.14, 1.0), 2.74, 0.36, mat_accent),
            (-0.52, 0.04, (-0.28, -0.18, 0.94), 2.12, 0.30, mat_stone),
            (0.54, 0.02, (0.30, -0.14, 0.94), 1.96, 0.28, mat_stone),
            (-0.26, -0.26, (-0.18, -0.34, 0.92), 1.48, 0.24, mat_accent),
            (0.32, -0.24, (0.24, -0.32, 0.92), 1.32, 0.22, mat_accent),
        ]
        for ci, (cx, cy, cdir, clen, crad, cmat) in enumerate(crystals):
            parts.append(_add_faceted_crystal(f"BookCrystal_{ci}", (cx, cy, 0.24), cdir, clen, crad, cmat, sides=6, tip_ratio=0.34))
    else:
        # Classical Cathedral Gothic Arch bookend with twin buttress spires & rose window tracery!
        for s in (-1, 1):
            parts.append(add_cube(f"Buttress_{s}", (s * 0.88, -0.02, 1.48), (0.34, 0.86, 2.52), mat_stone, 0.04, 2))
            parts.append(_add_faceted_crystal(f"Spire_{s}", (s * 0.88, 0.14, 2.70), (0, 0, 1), 0.78, 0.20, mat_accent, sides=4, tip_ratio=0.72))
        l_arch = [(-0.78, -0.22, 0.34), (-0.72, -0.22, 1.88), (-0.42, -0.22, 2.54), (0.0, -0.22, 2.88)]
        r_arch = [(0.78, -0.22, 0.34), (0.72, -0.22, 1.88), (0.42, -0.22, 2.54), (0.0, -0.22, 2.88)]
        parts.append(_add_swept_tube("BookArchL", l_arch, [0.11, 0.10, 0.095, 0.10], mat_accent, segments=10))
        parts.append(_add_swept_tube("BookArchR", r_arch, [0.11, 0.10, 0.095, 0.10], mat_accent, segments=10))
        parts.append(_add_faceted_crystal("BookArchKeystone", (0.0, -0.22, 2.74), (0, 0, 1), 0.38, 0.14, mat_accent, sides=4, tip_ratio=0.58))
        # Rose window tracery medallion embedded against back wall
        parts.append(add_cylinder("RoseRing", (0, 0.28, 1.88), 0.48, 0.16, 24, mat_accent, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
        parts.append(add_cylinder("RoseCore", (0, 0.26, 1.88), 0.30, 0.16, 8, mat_dark, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
        for ri in range(8):
            ang = (2.0 * math.pi * ri) / 8.0
            parts.append(_add_limb_segment(f"RoseSpoke_{ri}", (0, 0.22, 1.88), (math.cos(ang) * 0.46, 0.22, 1.88 + math.sin(ang) * 0.46), 0.036, 0.032, mat_accent, segments=8))
    return parts


def build_crystal_cluster(spec):
    """Faceted Geode Crystal Spire Cluster emerging from a sculpted hexagonal basalt rock matrix base (ideal for Silk/Translucent PLA LED decor!)."""
    mat_crystal = make_material("QuartzSpire", spec.get("primary_hex", "#38BDF8"), roughness=0.18, metallic=0.22, subsurface=0.25)
    mat_accent = make_material("CrystalAccent", spec.get("accent_hex", "#A855F7"), roughness=0.22, metallic=0.40)
    mat_basalt = make_material("BasaltMatrix", spec.get("dark_hex", "#18181B"), roughness=0.72, metallic=0.10)
    parts = []

    # Sculpted hexagonal basalt rock matrix (12 interlocking columnar basalt pillars at varied heights)
    parts.append(add_cylinder("BasaltSlab", (0, 0, 0.18), 1.48, 0.36, 6, mat_basalt, bevel_width=0.04))
    set_smooth(parts[-1], False)
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        rad = 0.86 + (i % 3) * 0.24
        h = 0.44 + (i % 4) * 0.18
        r_col = 0.36 + (i % 2) * 0.09
        col = add_cylinder(f"BasaltCol_{i}", (math.cos(ang) * rad, math.sin(ang) * rad, h * 0.5), r_col, h, 6, mat_basalt, bevel_width=0.03)
        set_smooth(col, False)
        parts.append(col)
    parts.append(add_cylinder("MatrixRimRing", (0, 0, 0.38), 1.24, 0.08, 6, mat_accent, bevel_width=0.015))

    # 13 dynamic faceted quartz crystal spires erupting outward from center core!
    spires = [
        ((0.0, 0.0, 0.28), (0.04, -0.04, 1.0), 3.16, 0.42, mat_crystal),
        ((0.28, -0.18, 0.28), (0.34, -0.20, 0.92), 2.54, 0.34, mat_crystal),
        ((-0.30, 0.14, 0.28), (-0.36, 0.20, 0.91), 2.38, 0.32, mat_accent),
        ((-0.24, -0.28, 0.28), (-0.28, -0.38, 0.88), 2.18, 0.30, mat_crystal),
        ((0.22, 0.30, 0.28), (0.28, 0.36, 0.89), 2.26, 0.31, mat_accent),
        ((0.54, 0.06, 0.32), (0.58, 0.08, 0.81), 1.82, 0.26, mat_crystal),
        ((-0.56, -0.08, 0.32), (-0.60, -0.08, 0.79), 1.74, 0.25, mat_crystal),
        ((0.06, -0.52, 0.32), (0.08, -0.58, 0.81), 1.62, 0.24, mat_accent),
        ((-0.08, 0.56, 0.32), (-0.10, 0.60, 0.79), 1.56, 0.23, mat_crystal),
        ((0.46, -0.38, 0.56), (0.58, -0.44, 0.68), 1.18, 0.19, mat_crystal),
        ((-0.52, 0.44, 0.34), (-0.62, 0.52, 0.58), 1.28, 0.20, mat_accent),
        ((0.46, 0.52, 0.34), (0.54, 0.58, 0.61), 1.18, 0.19, mat_crystal),
        ((-0.44, -0.54, 0.34), (-0.52, -0.60, 0.60), 1.14, 0.18, mat_accent),
    ]
    for si, (bp, dvec, slen, srad, smat) in enumerate(spires):
        parts.append(_add_faceted_crystal(f"Quartz_{si}", bp, dvec, slen, srad, smat, sides=6 if si % 3 else 5, tip_ratio=0.30))
    return parts


def build_mini_spacecraft(spec):
    """Retro-Futuristic Orbital Lander / Deep-Space Rocket Diorama with multi-stage riveted fuselage, engine bells, grid fins, landing struts & cratered lunar pad."""
    mat_hull = make_material("RocketHull", spec.get("primary_hex", "#E2E8F0"), roughness=0.30, metallic=0.32)
    mat_accent = make_material("RocketAccent", spec.get("accent_hex", "#EA580C"), roughness=0.28, metallic=0.58)
    mat_dark = make_material("RocketDark", spec.get("dark_hex", "#1E293B"), roughness=0.52, metallic=0.26)
    parts = []

    # 1. Cratered Circular Lunar Landing Pad Plinth
    parts.append(_add_lathe_profile("LunarPad", [(1.68, 0.0), (1.68, 0.22), (1.58, 0.32), (0.0, 0.32)], mat_dark, segments=48))
    parts.append(add_cylinder("PadRing", (0, 0, 0.34), 1.46, 0.06, 48, mat_accent, bevel_width=0.015))
    for ci, (cx, cy, cr) in enumerate([(1.02, -0.56, 0.22), (-1.08, -0.34, 0.26), (0.64, 0.98, 0.20), (-0.72, 0.88, 0.18), (0.08, -1.16, 0.16)]):
        parts.append(add_cylinder(f"CraterRim_{ci}", (cx, cy, 0.35), cr, 0.08, 18, mat_hull, bevel_width=0.02))
        parts.append(add_cylinder(f"CraterFloor_{ci}", (cx, cy, 0.37), cr * 0.64, 0.07, 16, mat_dark, bevel_width=0.01))

    # 2. Multi-stage lathed retro-futuristic rocket/lander fuselage
    fuse_prof = [
        (0.54, 0.82), (0.62, 1.02), (0.64, 1.56), (0.58, 1.68), (0.58, 1.78),
        (0.54, 1.88), (0.52, 2.38), (0.44, 2.66), (0.36, 2.98), (0.24, 3.24),
        (0.10, 3.44), (0.0, 3.52),
    ]
    parts.append(_add_lathe_profile("RocketFuselage", fuse_prof, mat_hull, segments=40))
    # Stage interstage collar rings & escape tower spire
    for rz, rr in [(1.04, 0.65), (1.72, 0.61), (2.42, 0.54), (2.96, 0.39)]:
        parts.append(add_cylinder(f"StageRing_{rz:.2f}", (0, 0, rz), rr, 0.09, 36, mat_accent, bevel_width=0.015))
        build_rivet_ring(f"StageRivet_{rz:.2f}", (0, 0), rr + 0.01, rz, 12, 0.026, mat_dark, parts)
    parts.append(_add_limb_segment("EscapeSpire", (0, 0, 3.42), (0, 0, 3.92), 0.045, 0.015, mat_accent, segments=12))
    parts.append(add_sphere("EscapeTip", (0, 0, 3.92), 0.045, mat_accent, 12, 10))
    # Forward armored porthole window bezel
    parts.append(add_cylinder("PortholeBezel", (0, -0.50, 2.22), 0.16, 0.10, 20, mat_accent, rotation=(math.pi / 2, 0, 0), bevel_width=0.015))
    parts.append(add_sphere("PortholeGlass", (0, -0.54, 2.22), 0.10, mat_dark, 16, 12))

    # 3. 4 contoured rocket engine bells underneath stage 1 (hovering cleanly over lunar blast zone)
    bell_prof = [(0.22, 0.0), (0.19, 0.14), (0.13, 0.28), (0.09, 0.42), (0.16, 0.48), (0.0, 0.48)]
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0 + math.pi / 4.0
        ex, ey = math.cos(ang) * 0.28, math.sin(ang) * 0.28
        parts.append(_add_lathe_profile(f"EngineBell_{i}", bell_prof, mat_dark, segments=20, location=(ex, ey, 0.36)))

    # 4. 4 articulated landing struts anchored cleanly into lunar pad footpads!
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0
        ca, sa = math.cos(ang), math.sin(ang)
        foot = (ca * 1.18, sa * 1.18, 0.36)
        hip_hi = (ca * 0.60, sa * 0.60, 1.50)
        hip_lo = (ca * 0.56, sa * 0.56, 0.90)
        parts.append(add_cylinder(f"FootPad_{i}", foot, 0.18, 0.09, 16, mat_accent, bevel_width=0.015))
        parts.append(_add_limb_segment(f"StrutMain_{i}", hip_hi, foot, 0.056, 0.044, mat_dark, segments=12))
        parts.append(_add_limb_segment(f"StrutBrace_{i}", hip_lo, foot, 0.042, 0.036, mat_accent, segments=10))
        parts.append(add_cube(f"StrutMount_{i}", hip_hi, (0.16, 0.16, 0.18), mat_accent, 0.02, 2, rotation=(0, 0, ang)))

    # 5. 4 upper aerodynamic grid-fin stabilizer vanes
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0 + math.pi / 4.0
        ca, sa = math.cos(ang), math.sin(ang)
        parts.append(add_cube(f"GridFin_{i}", (ca * 0.68, sa * 0.68, 2.38), (0.34, 0.09, 0.36), mat_dark, 0.02, 2, rotation=(0, 0, ang)))
        parts.append(add_cube(f"GridFinFrame_{i}", (ca * 0.72, sa * 0.72, 2.38), (0.28, 0.11, 0.08), mat_accent, 0.01, 1, rotation=(0, 0, ang)))
    return parts


def build_model(spec):
    arch = spec.get("archetype", "sentinel")
    if arch == "botanical_bonsai":
        return build_botanical_bonsai(spec)
    if arch == "chess_guardian":
        return build_chess_guardian(spec)
    if arch == "mecha_bust":
        return build_mecha_bust(spec)
    if arch == "temple_torana_lamp":
        return build_temple_torana_lamp(spec)
    if arch == "kinetic_windmill":
        return build_kinetic_windmill(spec)
    if arch == "artisan_bookend":
        return build_artisan_bookend(spec)
    if arch == "crystal_cluster":
        return build_crystal_cluster(spec)
    if arch == "mini_spacecraft":
        return build_mini_spacecraft(spec)
    if arch == "seasonal_holiday":
        return build_holiday_sleigh(spec)
    if arch == "gridfinity_bin":
        return build_gridfinity_bin(spec)
    if arch == "flexi_pet":
        return build_flexi_pet(spec)
    if arch == "dice_tower":
        return build_dice_tower(spec)
    if arch == "lithophane_box":
        return build_lithophane_box(spec)
    if arch == "geometric_bust":
        return build_geometric_bust(spec)
    if arch == "keychain_clicker":
        return build_keychain_clicker(spec)
    if arch == "dragon_egg":
        return build_dragon_egg(spec)
    if arch == "spiral_cone":
        return build_spiral_cone(spec)
    if arch == "book_nook":
        return build_book_nook(spec)
    if arch == "annoying_box":
        return build_annoying_box(spec)
    if arch == "rugged_case":
        return build_rugged_case(spec)
    if arch == "honeycomb_wall":
        return build_honeycomb_wall(spec)
    if arch == "infinity_cube":
        return build_infinity_cube(spec)
    if arch == "moon_lamp":
        return build_moon_lamp(spec)
    if arch == "fullbody_mythic":
        return build_fullbody_mythic(spec)
    if arch == "fullbody_warrior":
        return build_fullbody_warrior(spec)
    if arch == "micro_diorama":
        return build_micro_diorama(spec)
    if arch == "mechanical_art":
        return build_mechanical_art(spec)
    if arch == "artisan_lamp_vessel":
        return build_artisan_lamp_vessel(spec)
    if arch == "desk_organizer_pro":
        return build_desk_organizer_pro(spec)
    if arch == "epic_archer":
        return build_epic_archer(spec)
    if arch == "epic_mace":
        return build_epic_mace(spec)
    if arch == "epic_divine":
        return build_epic_divine(spec)
    if arch == "epic_artifact":
        return build_epic_artifact(spec)
    if arch == "flexi_dragon":
        return build_flexi_dragon(spec)
    if arch == "cinematic_legend":
        return build_cinematic_legend(spec)
    if arch == "pan_flute":
        return build_pan_flute(spec)
    if arch == "acoustic_horn":
        return build_acoustic_horn(spec)
    if arch == "kalimba_body":
        return build_kalimba_body(spec)
    if arch == "cricket_collectible":
        return build_cricket_player(spec)
    if arch == "cultural_diorama":
        return build_torii_lantern(spec)
    if arch == "gyro_fidget":
        return build_gyro_fidget(spec)
    if arch == "heritage_diya":
        return build_temple_diya(spec)
    if arch == "castle_tower":
        return build_castle_tower(spec)
    if arch == "functional_gadget":
        if "clip" in spec.get("id", ""):
            return build_cable_clip(spec)
        return build_phone_stand(spec)
    if arch == "home_planter":
        return build_planter(spec)
    if arch == "hex_pot":
        return build_hex_pot(spec)
    if arch == "wall_hook":
        return build_wall_hook(spec)
    if arch == "spiral_pot":
        return build_spiral_pot(spec)
    if arch == "shadow_caddy":
        return build_shadow_caddy(spec)
    if arch == "functional_physics":
        return build_sundial(spec)
    if arch == "sundial_slim":
        return build_sundial_slim(spec)
    if arch == "organic_vase":
        return build_organic_vase(spec)
    if arch == "organic_lotus":
        return build_organic_lotus(spec)
    if arch == "shadow_lamp":
        return build_shadow_lamp(spec)
    if arch == "seasonal_newyear":
        return build_newyear_trophy(spec)
    return build_character(spec)


def duplicate_and_join_for_export(parts, height_mm: float):
    # Apply modifiers on originals before copying for clean joined STL
    for obj in parts:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    # Duplicate all parts into a single export object so materials stay intact for renders
    copies = []
    for obj in parts:
        c = obj.copy()
        c.data = obj.data.copy()
        bpy.context.collection.objects.link(c)
        copies.append(c)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = "ExportMesh"

    # Recalculate normals outward and triangulate check
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Compute height and scale to exact target height in mm (1 Blender unit = 1 mm in STL export)
    bbox = [joined.matrix_world @ Vector(corner) for corner in joined.bound_box]
    min_z = min(v.z for v in bbox)
    max_z = max(v.z for v in bbox)
    current_h = max(max_z - min_z, 1e-4)
    scale_factor = height_mm / current_h

    joined.location.z -= min_z
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    joined.scale = (scale_factor, scale_factor, scale_factor)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # QA metrics via bmesh
    bm = bmesh.new()
    bm.from_mesh(joined.data)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    tri_count = sum(len(f.verts) - 2 for f in bm.faces)
    vert_count = len(bm.verts)
    vol_mm3 = abs(bm.calc_volume(signed=True))
    bm.free()

    bbox_final = [joined.matrix_world @ Vector(corner) for corner in joined.bound_box]
    dims_mm = {
        "x": round(max(v.x for v in bbox_final) - min(v.x for v in bbox_final), 2),
        "y": round(max(v.y for v in bbox_final) - min(v.y for v in bbox_final), 2),
        "z": round(max(v.z for v in bbox_final) - min(v.z for v in bbox_final), 2),
    }

    qa = {
        "target_height_mm": height_mm,
        "dimensions_mm": dims_mm,
        "vertices": vert_count,
        "triangles": tri_count,
        "non_manifold_edges": non_manifold,
        "estimated_volume_cm3": round(vol_mm3 / 1000.0, 2),
        "watertight_pass": non_manifold == 0,
    }
    return joined, qa


def setup_studio_and_render(outdir: Path, joined_obj, render_parts):
    # Hide export duplicate during studio render so colored parts show cleanly
    joined_obj.hide_render = True
    joined_obj.hide_viewport = True

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.038
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Subtle seamless dark-slate studio world
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.042, 0.052, 0.072, 1.0)
        bg.inputs["Strength"].default_value = 1.15

    # Seamless large circular studio stage floor (eliminates hard diagonal square corner!)
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=95.0, fill_type="NGON", location=(0, 0, 0))
    ground = bpy.context.active_object
    assign_mat(ground, make_material("Ground", "#141820", roughness=0.72, metallic=0.06))

    # Three-point soft studio lighting (balanced for zero harsh specular blowouts)
    def add_area_light(name, loc, energy, size, color, target=(0, 0, 1.9)):
        light_data = bpy.data.lights.new(name=name, type="AREA")
        light_data.energy = energy
        light_data.size = size
        light_data.color = color
        light_obj = bpy.data.objects.new(name=name, object_data=light_data)
        bpy.context.collection.objects.link(light_obj)
        light_obj.location = loc
        direction = Vector(target) - light_obj.location
        light_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return light_obj

    add_area_light("KeyLight", (4.8, -5.2, 6.4), 580.0, 5.4, (1.0, 0.96, 0.91))
    add_area_light("FillLight", (-5.4, -3.8, 4.2), 320.0, 6.4, (0.80, 0.89, 1.0))
    add_area_light("RimLight", (-0.8, 5.4, 5.2), 540.0, 4.6, (0.96, 0.98, 1.0))

    # Camera helper
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 52
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Auto-frame camera from actual unscaled render_parts bounding box with generous margin
    all_pts = [obj.matrix_world @ Vector(c) for obj in render_parts for c in obj.bound_box]
    min_v = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
    max_v = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
    center = (min_v + max_v) * 0.5
    span = max(max_v.x - min_v.x, max_v.y - min_v.y, max_v.z - min_v.z, 1.5)
    dist = span * 2.08
    target = Vector((center.x, center.y, center.z - span * 0.02))
    shots = [
        ("hero.png", target + Vector((dist * 0.58, -dist * 0.78, dist * 0.34))),
        ("side.png", target + Vector((dist * 0.98, -dist * 0.06, dist * 0.14))),
        ("back.png", target + Vector((-dist * 0.54, dist * 0.78, dist * 0.34))),
    ]
    for filename, cam_loc in shots:
        cam_obj.location = cam_loc
        direction = target - cam_loc
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(outdir / filename)
        bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    clear_scene()
    parts = build_model(spec)
    joined, qa = duplicate_and_join_for_export(parts, float(spec.get("height_mm", 90.0)))

    slug = spec["id"]
    stl_path = outdir / f"{slug}.stl"
    blend_path = outdir / f"{slug}.blend"
    qa_path = outdir / "qa_report.json"

    # Export only the scaled mm mesh to STL
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True)
    bpy.context.view_layer.objects.active = joined
    bpy.ops.wm.stl_export(filepath=str(stl_path), export_selected_objects=True, ascii_format=False)

    # Render colored studio previews
    setup_studio_and_render(outdir, joined, parts)

    # Save full blend file
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    qa_path.write_text(json.dumps(qa, indent=2), encoding="utf-8")
    print(f"[BUILD OK] {slug} -> {stl_path} | QA: {json.dumps(qa)}")


if __name__ == "__main__":
    main()
