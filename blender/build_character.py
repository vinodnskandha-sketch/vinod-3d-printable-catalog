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


def _build_temple_prabhavali_arch(parts, tz, top_z, mat_arch, mat_gold):
    """Classical Chola/Hoysala carved Prabhavali temple arch: twin ornate pillars, horseshoe Makara Torana, 22 flame scrolls & Kirtimukha apex."""
    # Twin carved temple columns rising from the lotus plinth
    for s in (-1, 1):
        px = s * 1.16
        parts.append(add_cylinder(f"ArchPillar_{s}", (px, 0.36, tz + 1.38), 0.11, 2.68, 16, mat_arch, bevel_width=0.02))
        for rz in (tz + 0.22, tz + 1.38, tz + 2.58):
            parts.append(add_cylinder(f"PillarRing_{s}_{rz:.2f}", (px, 0.36, rz), 0.155, 0.14, 16, mat_gold, bevel_width=0.02))
    # Horseshoe carved Makara Torana arch curving cleanly above the crown
    arch_cz = tz + 2.68
    arch_rx, arch_rz = 1.16, 1.32
    segs = 22
    for i in range(segs + 1):
        ang = (math.pi * i) / segs
        ax = math.cos(ang) * arch_rx
        az = arch_cz + math.sin(ang) * arch_rz
        parts.append(add_sphere(f"ArchCore_{i}", (ax, 0.36, az), 0.135, mat_arch, 12, 10))
        # Carved flame scrolls (Jwala) radiating outward around the Prabhavali arch
        fx = math.cos(ang) * (arch_rx + 0.16)
        fz = arch_cz + math.sin(ang) * (arch_rz + 0.16)
        parts.append(add_sphere(f"ArchFlame_{i}", (fx, 0.36, fz), 0.105, mat_gold, 10, 8, scale=(0.85, 0.55, 1.45), rotation=(0, -(ang - math.pi / 2), 0)))
    # Central Kirtimukha / Kalasha crown emblem at top of arch
    parts.append(add_sphere("KirtimukhaApex", (0, 0.34, arch_cz + arch_rz + 0.18), 0.22, mat_gold, 18, 12, scale=(1.15, 0.65, 1.25)))
    parts.append(add_sphere("KirtimukhaTip", (0, 0.34, arch_cz + arch_rz + 0.44), 0.10, mat_gold, 12, 10, scale=(0.9, 0.9, 1.5)))


def _build_flared_sculpted_dhoti(parts, tz, height, mat_robe, mat_gold):
    """Gracefully tapered classical Shilpa Shastra pleated dhoti with sculpted hip curves, cascading central fold & ornate waist belt (Katisutra)."""
    # Tapered sculptural core (narrower waist -> fuller hips -> graceful flared hem above ankles)
    tiers = [
        (0.14, 0.66, 0.28),
        (0.42, 0.60, 0.34),
        (0.72, 0.56, 0.34),
        (1.02, 0.52, 0.32),
    ]
    for ti, (zt, rt, ht) in enumerate(tiers):
        parts.append(add_cylinder(f"DhotiTier_{ti}", (0, 0.0, tz + zt), rt, ht, 32, mat_robe, bevel_width=0.05))
    # 20 cascading sculpted drapery folds tapering gracefully from hip to hem
    for i in range(20):
        ang = (2.0 * math.pi * i) / 20.0
        tilt = 0.10
        fx = math.cos(ang) * 0.56
        fy = math.sin(ang) * 0.56
        parts.append(add_cylinder(f"DrapeFold_{i}", (fx, fy, tz + height * 0.48), 0.068, height * 0.96, 12, mat_robe, rotation=(math.sin(ang) * tilt, -math.cos(ang) * tilt, 0), bevel_width=0.015))
    # Central cascading silk pleat sash (Kachcha fold) draping down the front between the legs
    parts.append(add_cube("CenterKachcha", (0, -0.58, tz + height * 0.48), (0.28, 0.12, height * 0.92), mat_gold, 0.04, 3))
    parts.append(add_cylinder("ZariHemRing", (0, 0, tz + 0.08), 0.69, 0.11, 32, mat_gold, bevel_width=0.025))
    # Ornate Katisutra waist girdle with beaded jewel loops
    parts.append(add_cylinder("KatisutraBelt", (0, 0, tz + height + 0.02), 0.55, 0.18, 32, mat_gold, bevel_width=0.03))
    build_rivet_ring("KatisutraGems", (0, 0), 0.57, tz + height + 0.02, 18, 0.048, mat_gold, parts)


def _build_conical_kirita_mukuta(parts, hz, r, mat_gold, crest_mat=None):
    """Authentic tapered conical Kirita Mukuta temple crown (5 carved architectural tiers + diadem + lotus petals + Kalasha finial)."""
    # Brow diadem band + 14 carved lotus petals
    parts.append(add_cylinder("MukutaBase", (0, 0, hz + 0.54 * r), r * 0.84, r * 0.20, 32, mat_gold, bevel_width=0.025))
    parts.append(add_sphere("MukutaDiadem", (0, -0.86 * r, hz + 0.60 * r), r * 0.15, mat_gold, 16, 12, scale=(0.82, 0.48, 1.35)))
    for i in range(14):
        ang = (2.0 * math.pi * i) / 14.0
        parts.append(add_sphere(f"MukutaPetal_{i}", (math.cos(ang) * r * 0.82, math.sin(ang) * r * 0.82, hz + 0.66 * r), r * 0.095, mat_gold, 10, 8, scale=(0.82, 0.82, 1.45)))
    # 4 gracefully tapering architectural spire tiers
    for ti, (z_off, rad_m, h_m, beads) in enumerate([(0.84, 0.72, 0.24, 18), (1.08, 0.58, 0.24, 16), (1.30, 0.44, 0.22, 12), (1.50, 0.30, 0.20, 10)]):
        parts.append(add_cylinder(f"MukutaSpire_{ti}", (0, 0, hz + z_off * r), r * rad_m, r * h_m, 24, mat_gold, bevel_width=0.02))
        build_rivet_ring(f"MukutaBead_{ti}", (0, 0), r * (rad_m + 0.02), hz + z_off * r, beads, r * 0.042, mat_gold, parts)
    parts.append(add_sphere("MukutaKalasha", (0, 0, hz + 1.72 * r), r * 0.18, mat_gold, 18, 12, scale=(0.95, 0.95, 1.45)))
    if crest_mat:
        parts.append(add_sphere("MukutaCrest", (0.28 * r, -0.08 * r, hz + 1.62 * r), r * 0.30, crest_mat, 18, 12, scale=(0.52, 0.24, 1.40), rotation=(0, math.radians(-18), 0)))


def _add_vanamala_garland(parts, tz, mat_gold):
    """Sculpted sacred Vanamala flower garland curving gracefully from shoulders down across torso."""
    for i in range(19):
        t = (i / 18.0) * 2.0 - 1.0  # -1 to +1
        gx = t * 0.46
        gz = tz + 1.32 + (t * t) * 0.96
        gy = -0.34 - (1.0 - t * t) * 0.10
        parts.append(add_sphere(f"Vanamala_{i}", (gx, gy, gz), 0.062, mat_gold, 12, 8))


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
):
    """Build realistic proportional human head (brow, eyelids, nose, nostrils, lips, cheekbones, jaw, ears) + optional anatomical torso/limbs."""
    r = head_r
    # --- 1. PROPORTIONAL CRANIUM, FACIAL MASK, CHEEKBONES & JAWLINE (facing -Y) ---
    # Cranium front reaches ~ -0.74*r; FaceMask front reaches ~ -0.72*r so eyes/nose/lips project crisply!
    skin_parts.append(add_sphere("Cranium", (0, 0.08 * r, hz + 0.16 * r), r * 0.84, mat_skin, 32, 20, scale=(0.90, 0.98, 1.02)))
    skin_parts.append(add_sphere("FaceMask", (0, -0.10 * r, hz - 0.06 * r), r * 0.68, mat_skin, 28, 18, scale=(0.84, 0.90, 1.04)))
    skin_parts.append(add_sphere("LowerJaw", (0, -0.14 * r, hz - 0.44 * r), r * 0.48, mat_skin, 24, 16, scale=(0.80, 0.88, 0.80)))
    skin_parts.append(add_sphere("Chin", (0, -0.56 * r, hz - 0.60 * r), r * 0.22, mat_skin, 20, 14, scale=(0.92, 0.78, 0.74)))
    # Subtle supraorbital brow ridge
    skin_parts.append(add_sphere("BrowRidge", (0, -0.62 * r, hz + 0.22 * r), r * 0.22, mat_skin, 20, 14, scale=(2.05, 0.52, 0.34)))
    # Subtle cheekbones (zygomatic arches) + jaw angles + eyelids + ears
    for s in (-1, 1):
        skin_parts.append(add_sphere(f"Cheekbone_{s}", (s * 0.38 * r, -0.44 * r, hz - 0.08 * r), r * 0.22, mat_skin, 20, 14, scale=(0.88, 0.72, 0.78)))
        skin_parts.append(add_sphere(f"JawAngle_{s}", (s * 0.42 * r, -0.06 * r, hz - 0.40 * r), r * 0.22, mat_skin, 18, 12, scale=(0.72, 0.88, 0.82)))
        # Sculpted eyelids cleanly framing the eyeball
        skin_parts.append(add_sphere(f"UpperLid_{s}", (s * 0.27 * r, -0.67 * r, hz + 0.13 * r), r * 0.125, mat_skin, 18, 12, scale=(1.22, 0.48, 0.34), rotation=(0, 0, s * math.radians(-10))))
        skin_parts.append(add_sphere(f"LowerLid_{s}", (s * 0.27 * r, -0.66 * r, hz - 0.02 * r), r * 0.105, mat_skin, 18, 12, scale=(1.15, 0.44, 0.28), rotation=(0, 0, s * math.radians(6))))
        # Anatomical ear (helix + lobe)
        skin_parts.append(add_sphere(f"Ear_{s}", (s * 0.76 * r, 0.04 * r, hz - 0.02 * r), r * 0.21, mat_skin, 18, 12, scale=(0.34, 0.66, 1.16), rotation=(0, s * math.radians(-10), s * math.radians(14))))
        skin_parts.append(add_sphere(f"EarLobe_{s}", (s * 0.74 * r, 0.0, hz - 0.22 * r), r * 0.095, mat_skin, 14, 10, scale=(0.45, 0.62, 0.90)))

    # --- 2. SCULPTED NOSE (BRIDGE, TIP & NOSTRIL ALAE) ---
    skin_parts.append(add_cylinder("NoseBridge", (0, -0.70 * r, hz + 0.01 * r), r * 0.095, r * 0.34, 16, mat_skin, rotation=(math.radians(-18), 0, 0), bevel_width=0.01))
    skin_parts.append(add_sphere("NoseTip", (0, -0.84 * r, hz - 0.14 * r), r * 0.115, mat_skin, 20, 14, scale=(0.92, 1.05, 0.82)))
    for s in (-1, 1):
        skin_parts.append(add_sphere(f"NostrilAla_{s}", (s * 0.105 * r, -0.75 * r, hz - 0.18 * r), r * 0.08, mat_skin, 16, 12, scale=(0.95, 0.88, 0.68)))

    # --- 3. PHILTRUM & SCULPTED LIPS (CUPID'S BOW + LOWER LIP) ---
    skin_parts.append(add_sphere("UpperLipL", (-0.085 * r, -0.71 * r, hz - 0.33 * r), r * 0.095, mat_skin, 18, 12, scale=(1.35, 0.68, 0.48), rotation=(0, 0, math.radians(12))))
    skin_parts.append(add_sphere("UpperLipR", (0.085 * r, -0.71 * r, hz - 0.33 * r), r * 0.095, mat_skin, 18, 12, scale=(1.35, 0.68, 0.48), rotation=(0, 0, math.radians(-12))))
    skin_parts.append(add_sphere("LowerLip", (0, -0.70 * r, hz - 0.42 * r), r * 0.105, mat_skin, 18, 12, scale=(1.50, 0.72, 0.54)))

    # --- 4. ANATOMICAL NECK (+ OPTIONAL ATHLETIC TORSO & SMOOTHLY JOINTED ARMS) ---
    neck_z = hz - 0.90 * r
    skin_parts.append(add_cylinder("NeckCore", (0, 0.02 * r, neck_z), r * 0.42, r * 0.92, 24, mat_skin, bevel_width=0.015))
    for s in (-1, 1):
        skin_parts.append(add_cylinder(f"NeckSCM_{s}", (s * 0.22 * r, -0.08 * r, neck_z - 0.06 * r), r * 0.12, r * 0.68, 14, mat_skin, rotation=(math.radians(14), s * math.radians(-18), 0), bevel_width=0.01))

    if include_torso:
        for s in (-1, 1):
            skin_parts.append(add_sphere(f"Trap_{s}", (s * 0.38, 0.04, tz + 2.16), 0.22 * athletic_build, mat_skin, 18, 12, scale=(1.15, 0.75, 0.62)))
            # Sleek flat athletic pectorals (natural male warrior silhouette)
            skin_parts.append(add_sphere(f"Pec_{s}", (s * 0.24 * athletic_build, -0.18, tz + 1.92), 0.28 * athletic_build, mat_skin, 20, 14, scale=(1.08, 0.52, 0.74)))
            skin_parts.append(add_sphere(f"Deltoid_{s}", (s * 0.62 * athletic_build, -0.02, tz + 2.02), 0.23 * athletic_build, mat_skin, 20, 14, scale=(0.92, 0.88, 1.02)))
            ax = s * 0.68 * athletic_build
            if arm_pose == "divine":
                skin_parts.append(add_cylinder(f"UpperArm_{s}", (ax, -0.05, tz + 1.78), 0.135 * athletic_build, 0.52, 18, mat_skin, rotation=(math.radians(20), s * math.radians(10), 0), bevel_width=0.01))
                skin_parts.append(add_sphere(f"Elbow_{s}", (ax * 0.96, -0.14, tz + 1.56), 0.135 * athletic_build, mat_skin, 16, 12))
                if s == 1:
                    # Right hand raised clearly forward/outward in graceful Abhaya (blessing) Mudra with 5 articulated fingers!
                    skin_parts.append(add_cylinder(f"Forearm_{s}", (ax * 1.12, -0.26, tz + 1.78), 0.115 * athletic_build, 0.46, 18, mat_skin, rotation=(math.radians(-26), s * math.radians(12), 0), bevel_width=0.01))
                    _add_sculpted_hand(skin_parts, f"Hand_{s}", (ax * 1.18, -0.40, tz + 1.98), s, mat_skin, scale=athletic_build * 1.08, pose="blessing")
                else:
                    skin_parts.append(add_cylinder(f"Forearm_{s}", (ax * 0.84, -0.28, tz + 1.48), 0.118 * athletic_build, 0.46, 18, mat_skin, rotation=(math.radians(64), s * math.radians(-18), 0), bevel_width=0.01))
                    _add_sculpted_hand(skin_parts, f"Hand_{s}", (ax * 0.68, -0.44, tz + 1.42), s, mat_skin, scale=athletic_build, pose="grip")
            else:
                skin_parts.append(add_cylinder(f"UpperArm_{s}", (ax, -0.04, tz + 1.76), 0.155 * athletic_build, 0.54, 18, mat_skin, rotation=(math.radians(10), s * math.radians(8), 0), bevel_width=0.01))
                skin_parts.append(add_sphere(f"Elbow_{s}", (ax * 1.02, -0.09, tz + 1.52), 0.15 * athletic_build, mat_skin, 16, 12))
                skin_parts.append(add_cylinder(f"Forearm_{s}", (ax * 1.02, -0.15, tz + 1.32), 0.132 * athletic_build, 0.46, 18, mat_skin, rotation=(math.radians(22), s * math.radians(-4), 0), bevel_width=0.01))
                _add_sculpted_hand(skin_parts, f"Hand_{s}", (ax * 1.00, -0.24, tz + 1.12), s, mat_skin, scale=athletic_build, pose="grip")
        skin_parts.append(add_sphere("TorsoUpper", (0, 0.0, tz + 1.84), 0.50 * athletic_build, mat_skin, 24, 16, scale=(1.06, 0.64, 1.02)))
        skin_parts.append(add_sphere("TorsoMid", (0, -0.02, tz + 1.44), 0.42 * athletic_build, mat_skin, 24, 16, scale=(0.96, 0.62, 0.95)))

    # --- 5. CRISP FACIAL MICRO-DETAILS (SERENE SCULPTURAL TEMPLE EYES OR LIFELIKE EYES) ---
    for s in (-1, 1):
        if temple_sculpt:
            # Classical Chola/Hoysala serene meditative almond eyes (sculpted in stone/bronze — NO cartoon white eyeballs!)
            detail_parts.append(add_sphere(f"AlmondEye_{s}", (s * 0.26 * r, -0.66 * r, hz + 0.055 * r), r * 0.088, mat_skin, 18, 12, scale=(1.28, 0.45, 0.55), rotation=(0, 0, s * math.radians(-6))))
            detail_parts.append(add_sphere(f"BrowArch_{s}", (s * 0.27 * r, -0.71 * r, hz + 0.195 * r), r * 0.125, mat_skin, 16, 10, scale=(1.42, 0.24, 0.18), rotation=(0, s * math.radians(-8), s * math.radians(-10))))
        else:
            detail_parts.append(add_sphere(f"Eyeball_{s}", (s * 0.27 * r, -0.64 * r, hz + 0.055 * r), r * 0.092, mat_eye, 20, 14, scale=(1.08, 0.65, 0.80)))
            detail_parts.append(add_sphere(f"Iris_{s}", (s * 0.27 * r, -0.695 * r, hz + 0.055 * r), r * 0.050, mat_iris, 16, 12, scale=(1.0, 0.42, 1.0)))
            detail_parts.append(add_sphere(f"Eyebrow_{s}", (s * 0.28 * r, -0.71 * r, hz + 0.205 * r), r * 0.132, mat_hair, 16, 10, scale=(1.32, 0.26, 0.22), rotation=(0, s * math.radians(-8), s * math.radians(-10))))
        if earrings and mat_gold:
            detail_parts.append(add_cylinder(f"Kundala_{s}", (s * 0.80 * r, 0.0, hz - 0.32 * r), r * 0.14, r * 0.05, 20, mat_gold, rotation=(0, math.pi / 2, 0), bevel_width=0.01))
    if tilak and mat_gold:
        detail_parts.append(add_cube("ForeheadTilak", (0, -0.74 * r, hz + 0.32 * r), (r * 0.068, r * 0.038, r * 0.21), mat_gold, 0.01, 2))
    # Flowing sculpted hair volume at back & sides of cranium
    h_mat = mat_skin if temple_sculpt else mat_hair
    detail_parts.append(add_sphere("HairCap", (0, 0.18 * r, hz + 0.20 * r), r * 0.86, h_mat, 28, 18, scale=(0.95, 1.02, 1.00)))
    detail_parts.append(add_sphere("HairBack", (0, 0.54 * r, hz - 0.12 * r), r * 0.48, h_mat, 22, 14, scale=(1.02, 0.70, 1.12)))
    if beard:
        detail_parts.append(add_sphere("MustacheL", (-0.15 * r, -0.73 * r, hz - 0.28 * r), r * 0.105, h_mat, 16, 10, scale=(1.40, 0.58, 0.44), rotation=(0, math.radians(-12), math.radians(14))))
        detail_parts.append(add_sphere("MustacheR", (0.15 * r, -0.73 * r, hz - 0.28 * r), r * 0.105, h_mat, 16, 10, scale=(1.40, 0.58, 0.44), rotation=(0, math.radians(12), math.radians(-14))))
        detail_parts.append(add_sphere("RoyalBeard", (0, -0.52 * r, hz - 0.60 * r), r * 0.34, h_mat, 22, 14, scale=(1.00, 0.82, 0.96)))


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

    # Sculpted human head + neck fused via high-poly Voxel Remesh (clean clothed jersey below — zero clipping!)
    hz = top_z + 3.04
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
        beard=True,
        tilak=False,
        earrings=False,
        athletic_build=1.0,
        arm_pose="heroic",
        include_torso=False,
    )
    parts.append(_voxel_sculpt_fuse(skin_parts, "CricketPlayerHeadSculpt", mat_skin, voxel_size=0.014, smooth_iters=3))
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
        jersey_parts.append(add_sphere(f"JerseyShoulder_{side}", (side * 0.62, 0.0, top_z + 2.04), 0.24, mat_jersey, 20, 14))
        jersey_parts.append(add_cylinder(f"JerseySleeve_{side}", (side * 0.70, -0.04, top_z + 1.84), 0.18, 0.48, 20, mat_jersey, rotation=(math.radians(12), side * math.radians(12), 0), bevel_width=0.02))
    parts.append(_voxel_sculpt_fuse(jersey_parts, "CricketJerseySculpt", mat_jersey, voxel_size=0.017, smooth_iters=3))
    parts.append(add_cube("JerseyStripe", (0, -0.44, top_z + 1.86), (0.84, 0.08, 0.18), mat_accent, 0.025, 2))
    parts.append(add_cylinder("JerseyCollar", (0, 0, top_z + 2.34), 0.34, 0.14, 24, mat_accent, bevel_width=0.02))
    for side in (-1, 1):
        parts.append(add_cylinder(f"ForearmSkin_{side}", (side * 0.74, -0.14, top_z + 1.44), 0.135, 0.44, 18, mat_skin, rotation=(math.radians(24), side * math.radians(-4), 0), bevel_width=0.015))
        parts.append(add_sphere(f"Glove_{side}", (side * 0.74, -0.26, top_z + 1.18), 0.19, mat_pad, 20, 14, scale=(0.95, 1.15, 1.05)))

    # Contoured English willow cricket bat with ribbed rubber grip
    parts.append(add_cylinder("BatHandle", (0.76, -0.38, top_z + 1.62), 0.065, 0.64, 18, mat_base, bevel_width=0.01))
    for g_i in range(6):
        parts.append(add_cylinder(f"BatGrip_{g_i}", (0.76, -0.38, top_z + 1.38 + g_i * 0.09), 0.074, 0.035, 16, mat_accent))
    parts.append(add_cube("BatBlade", (0.76, -0.38, top_z + 0.78), (0.34, 0.14, 1.24), mat_bat, 0.035, 3))
    parts.append(add_cube("BatSpine", (0.76, -0.29, top_z + 0.78), (0.14, 0.10, 1.12), mat_bat, 0.025, 3))

    # High-sitting open-face cricket helmet + peak + titanium grill (revealing eyes, nose, lips & beard cleanly!)
    parts.append(add_sphere("HelmetShell", (0, 0.12, hz + 0.34), 0.54, mat_jersey, 32, 20, scale=(0.98, 1.02, 0.78)))
    parts.append(add_cube("HelmetPeak", (0, -0.44, hz + 0.32), (0.74, 0.34, 0.07), mat_accent, 0.025, 2, rotation=(math.radians(6), 0, 0)))
    for side in (-1, 1):
        parts.append(add_cube(f"HelmetGuard_{side}", (side * 0.48, -0.06, hz - 0.10), (0.10, 0.36, 0.44), mat_jersey, 0.02, 2))
    for g_off in (-0.22, -0.10):
        parts.append(add_cylinder(f"GrillBar_{g_off}", (0, -0.58, hz + g_off), 0.018, 0.84, 12, mat_pad, rotation=(0, math.pi / 2, 0)))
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
    """Museum-grade Chola Bronze / Temple Stone Ramayana & Mahabharata Archer statue with Prabhavali arch, conical Mukuta, Vanamala garland, 5-finger hands & Kodanda bow."""
    mat_bronze = make_temple_material("CholaBronze", "#C99658", "#2B1B0E", roughness=0.32, metallic=0.68)
    mat_robe = make_temple_material("TempleRobe", spec.get("primary_hex", "#B45309"), "#1E120A", roughness=0.40, metallic=0.38)
    mat_gold = make_temple_material("TempleGold", spec.get("accent_hex", "#EAB308"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("TemplePlinth", spec.get("dark_hex", "#2A1F18"), "#0D0906", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.14, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.88
    skin_parts = []
    detail_parts = []
    slug_low = spec.get("id", "").lower()
    has_beard = any(k in slug_low for k in ("drona", "bhishma", "ravana", "parashu", "valmiki", "vyasa", "dasharatha"))
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.52,
        mat_skin=mat_bronze, mat_hair=mat_bronze, mat_eye=mat_bronze, mat_iris=mat_bronze,
        mat_gold=mat_gold, beard=has_beard, tilak=True, earrings=True,
        athletic_build=1.02, arm_pose="heroic", temple_sculpt=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_bronze, mat_gold, foot_y=-0.68, mat_nail=mat_gold)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicArcherTempleSculpt", mat_bronze, voxel_size=0.014, smooth_iters=2))
    parts.extend(detail_parts)

    # Sacred Vanamala garland + Yajnopavita thread + Kaustubha jewel + Keyura armlets
    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_cylinder("SacredThread", (-0.04, -0.34, tz + 1.78), 0.025, 1.18, 12, mat_gold, rotation=(0, math.radians(-30), 0)))
    parts.append(add_sphere("KaustubhaJewel", (0, -0.38, tz + 2.02), 0.09, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("HaraBeads", (0, -0.04), 0.40, tz + 2.24, 22, 0.048, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Keyura_{side}", (side * 0.72, -0.04, tz + 1.92), 0.18, 0.11, 20, mat_gold, bevel_width=0.02))
        parts.append(add_cylinder(f"Kankana_{side}", (side * 0.74, -0.18, tz + 1.26), 0.16, 0.09, 20, mat_gold, bevel_width=0.02))

    # Carved quiver with fletched arrows & continuous Kodanda / Gandiva Bow
    parts.append(add_cylinder("Quiver", (0.30, 0.48, tz + 1.88), 0.16, 1.08, 20, mat_dark, rotation=(math.radians(12), math.radians(-18), 0), bevel_width=0.02))
    for a in (-0.05, 0.0, 0.05):
        parts.append(add_cylinder(f"Arrow_{a}", (0.38 + a, 0.52, tz + 2.32), 0.030, 0.42, 12, mat_gold, rotation=(math.radians(12), math.radians(-18), 0)))
    for seg_i, (dz, dy, rot_x) in enumerate([(-0.92, -0.14, -28), (-0.46, -0.32, -14), (0.0, -0.38, 0), (0.46, -0.32, 14), (0.92, -0.14, 28)]):
        parts.append(add_cylinder(f"BowSeg_{seg_i}", (-0.82, dy, tz + 1.64 + dz), 0.068, 0.66, 18, mat_gold, rotation=(math.radians(rot_x), 0, 0), bevel_width=0.015))
    parts.append(add_cube("BowGripBridge", (-0.78, -0.22, tz + 1.64), (0.24, 0.34, 0.20), mat_gold, 0.03, 2))

    _build_conical_kirita_mukuta(parts, hz, 0.52, mat_gold)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.2, mat_bronze, mat_gold)
    return parts


def build_epic_mace(spec):
    """Museum-grade Chola Bronze Gada Warrior statue (Hanuman / Bhima / Balarama) with Prabhavali arch, conical Mukuta, Vanamala & fluted Gada mace."""
    mat_bronze = make_temple_material("MaceBronze", "#D29356", "#2B180B", roughness=0.32, metallic=0.68)
    mat_robe = make_temple_material("MaceRobe", spec.get("primary_hex", "#C2410C"), "#1E1008", roughness=0.40, metallic=0.36)
    mat_gold = make_temple_material("MaceGold", spec.get("accent_hex", "#F59E0B"), "#3B2206", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("MaceBase", spec.get("dark_hex", "#291810"), "#0D0805", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.14, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.90
    skin_parts = []
    detail_parts = []
    slug_low = spec.get("id", "").lower()
    has_beard = any(k in slug_low for k in ("bhima", "duryodhana", "kumbhakarna", "shiva", "balarama", "sugriva", "vali", "jambavan"))
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.54,
        mat_skin=mat_bronze, mat_hair=mat_bronze, mat_eye=mat_bronze, mat_iris=mat_bronze,
        mat_gold=mat_gold, beard=has_beard, tilak=True, earrings=True,
        athletic_build=1.12, arm_pose="heroic", temple_sculpt=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_bronze, mat_gold, foot_y=-0.68, mat_nail=mat_gold)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicMaceTempleSculpt", mat_bronze, voxel_size=0.014, smooth_iters=2))
    parts.extend(detail_parts)

    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_cylinder("SacredThread", (-0.04, -0.36, tz + 1.80), 0.028, 1.20, 12, mat_gold, rotation=(0, math.radians(-30), 0)))
    parts.append(add_sphere("MaceMedallion", (0, -0.42, tz + 2.04), 0.10, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("MaceGarland", (0, -0.06), 0.46, tz + 2.22, 22, 0.052, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Keyura_{side}", (side * 0.80, -0.04, tz + 1.94), 0.20, 0.12, 20, mat_gold, bevel_width=0.02))
        parts.append(add_cylinder(f"Wrist_{side}", (side * 0.82, -0.18, tz + 1.24), 0.18, 0.10, 20, mat_gold, bevel_width=0.02))

    # Fluted Gada Mace
    parts.append(add_cylinder("GadaShaft", (0.96, -0.22, tz + 1.38), 0.080, 1.68, 20, mat_gold, bevel_width=0.015))
    parts.append(add_sphere("GadaHead", (0.96, -0.22, tz + 0.54), 0.40, mat_gold, 28, 18))
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_sphere(f"GadaFlute_{i}", (0.96 + math.cos(ang) * 0.34, -0.22 + math.sin(ang) * 0.34, tz + 0.54), 0.105, mat_gold, 12, 10, scale=(0.8, 0.8, 2.2)))
    parts.append(add_cylinder("GadaCollar", (0.96, -0.22, tz + 0.96), 0.21, 0.15, 20, mat_robe, bevel_width=0.02))
    parts.append(add_sphere("GadaPommel", (0.96, -0.22, tz + 2.26), 0.13, mat_gold, 16, 12))

    _build_conical_kirita_mukuta(parts, hz, 0.54, mat_gold)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.2, mat_bronze, mat_gold)
    return parts


def build_epic_divine(spec):
    """Museum-grade Chola Bronze / Sandstone ceremonial deity statue (Krishna / Sita / Draupadi / Bhishma / Sages) with Prabhavali arch, Abhaya Mudra & Vanamala."""
    mat_bronze = make_temple_material("DivBronze", "#CFA066", "#2A1C10", roughness=0.30, metallic=0.66)
    mat_robe = make_temple_material("DivRobe", spec.get("primary_hex", "#1D4ED8"), "#0F172A", roughness=0.38, metallic=0.40)
    mat_gold = make_temple_material("DivGold", spec.get("accent_hex", "#FACC15"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("DivBase", spec.get("dark_hex", "#1E293B"), "#0A0E14", roughness=0.48, metallic=0.28)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    _build_flared_sculpted_dhoti(parts, tz, height=1.20, mat_robe=mat_robe, mat_gold=mat_gold)

    hz = tz + 2.88
    skin_parts = []
    detail_parts = []
    slug_low = spec.get("id", "").lower()
    has_beard = any(k in slug_low for k in ("bhishma", "vyasa", "valmiki", "vishwamitra", "vasishtha", "narada", "drona", "shiva"))
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz, hz, head_r=0.52,
        mat_skin=mat_bronze, mat_hair=mat_bronze, mat_eye=mat_bronze, mat_iris=mat_bronze,
        mat_gold=mat_gold, beard=has_beard, tilak=True, earrings=True,
        athletic_build=0.96, arm_pose="divine", temple_sculpt=True,
    )
    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_bronze, mat_gold, foot_y=-0.68, mat_nail=mat_gold)
    parts.append(_voxel_sculpt_fuse(skin_parts, "EpicDivineTempleSculpt", mat_bronze, voxel_size=0.014, smooth_iters=2))
    parts.extend(detail_parts)

    _add_vanamala_garland(parts, tz, mat_gold)
    parts.append(add_sphere("DivMedallion", (0, -0.38, tz + 2.04), 0.095, mat_gold, 16, 12, scale=(1.0, 0.55, 1.25)))
    build_rivet_ring("DivNecklace", (0, -0.04), 0.40, tz + 2.24, 22, 0.048, mat_gold, parts)
    for side in (-1, 1):
        parts.append(add_cylinder(f"Bangle_{side}", (side * 0.58, -0.36, tz + 1.46), 0.14, 0.09, 18, mat_gold, bevel_width=0.015))
    parts.append(add_cylinder("CeremonialFlute", (0.10, -0.46, tz + 1.48), 0.050, 1.56, 18, mat_gold, rotation=(0, math.radians(78), math.radians(-8)), bevel_width=0.015))

    _build_conical_kirita_mukuta(parts, hz, 0.52, mat_gold, crest_mat=mat_robe)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.2, mat_bronze, mat_gold)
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
    """Museum-grade Chola Bronze / Temple Stone 4-arm & 2-arm Hindu deity statue with Prabhavali arch, conical Mukuta, Vanamala, 5-finger hands + fingernails & bare feet + toenails."""
    mat_bronze = make_temple_material("MythBronze", "#CC985A", "#2A1B0E", roughness=0.31, metallic=0.68)
    mat_robe = make_temple_material("MythRobe", spec.get("primary_hex", "#B45309"), "#1D1109", roughness=0.38, metallic=0.40)
    mat_gold = make_temple_material("MythGold", spec.get("accent_hex", "#F59E0B"), "#3B2408", roughness=0.22, metallic=0.84)
    mat_dark = make_temple_material("MythBase", spec.get("dark_hex", "#1E1815"), "#0B0806", roughness=0.48, metallic=0.28)
    mat_ivory = make_temple_material("MythIvory", "#EADBC8", "#5E4B38", roughness=0.28, metallic=0.12)

    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)
    slug = spec.get("id", "").lower()
    is_ganesha = "ganesh" in slug or "vinayak" in slug
    is_shiva = "shiva" in slug or "nataraj" in slug or "mahadev" in slug or "rudra" in slug
    is_four_arm = is_ganesha or is_shiva or any(k in slug for k in ("durga", "lakshmi", "saraswati", "vishnu", "narayana", "kali", "brahma"))

    _build_flared_sculpted_dhoti(parts, tz, height=1.22, mat_robe=mat_robe, mat_gold=mat_gold)
    hz = tz + 2.94
    skin_parts = []
    detail_parts = []

    if is_ganesha:
        skin_parts.append(add_sphere("GaneshaHead", (0, 0.0, hz), 0.54, mat_bronze, 32, 20, scale=(0.95, 1.0, 1.02)))
        for s in (-1, 1):
            skin_parts.append(add_sphere(f"GaneshaEar_{s}", (s * 0.66, 0.04, hz - 0.04), 0.35, mat_bronze, 20, 14, scale=(0.24, 0.72, 1.15), rotation=(0, s * math.radians(-18), s * math.radians(14))))
            # Sculpted meditative temple eyes (in Chola bronze — NO cartoon white eyes!)
            detail_parts.append(add_sphere(f"GaneshaEye_{s}", (s * 0.22, -0.47, hz + 0.08), 0.055, mat_bronze, 14, 10, scale=(1.25, 0.45, 0.55)))
            detail_parts.append(add_cylinder(f"Tusk_{s}", (s * 0.16, -0.52, hz - 0.20), 0.036, 0.28 if s == -1 else 0.16, 12, mat_ivory, rotation=(math.radians(52), s * math.radians(16), 0)))
        for ti, (tx, ty, tz_o, tr) in enumerate([(0.0, -0.52, -0.14, 0.14), (0.0, -0.64, -0.34, 0.12), (-0.06, -0.66, -0.54, 0.105), (-0.16, -0.60, -0.64, 0.095)]):
            skin_parts.append(add_sphere(f"Trunk_{ti}", (tx, ty, hz + tz_o), tr, mat_bronze, 18, 12))
        skin_parts.append(add_sphere("GaneshaBelly", (0, -0.10, tz + 1.54), 0.58, mat_bronze, 28, 18, scale=(1.06, 0.84, 0.96)))
        skin_parts.append(add_sphere("GaneshaChest", (0, 0.0, tz + 2.02), 0.50, mat_bronze, 24, 16, scale=(1.08, 0.72, 0.88)))
        for s in (-1, 1):
            skin_parts.append(add_cylinder(f"ArmF_{s}", (s * 0.70, -0.06, tz + 1.82), 0.145, 0.58, 18, mat_bronze, rotation=(math.radians(22), s * math.radians(12), 0)))
            _add_sculpted_hand(skin_parts, f"HandF_{s}", (s * 0.74, -0.26, tz + 1.52), s, mat_bronze, scale=1.0, pose="blessing" if s == 1 else "grip", detail_parts=detail_parts, mat_nail=mat_gold)
    else:
        has_beard = any(k in slug for k in ("shiva", "brahma", "parashu", "agastya", "dattatreya", "narada"))
        _add_sculpted_human_anatomy(
            skin_parts, detail_parts, tz, hz, head_r=0.52,
            mat_skin=mat_bronze, mat_hair=mat_bronze, mat_eye=mat_bronze, mat_iris=mat_bronze,
            mat_gold=mat_gold, beard=has_beard, tilak=True, earrings=True,
            athletic_build=1.02, arm_pose="divine", temple_sculpt=True,
        )

    if is_four_arm:
        for s in (-1, 1):
            skin_parts.append(add_cylinder(f"UpperDivArm_{s}", (s * 0.72, 0.12, tz + 2.18), 0.12, 0.54, 16, mat_bronze, rotation=(math.radians(-16), s * math.radians(-38), 0), bevel_width=0.01))
            skin_parts.append(add_sphere(f"UpperDivElbow_{s}", (s * 0.94, 0.06, tz + 2.38), 0.115, mat_bronze, 14, 10))
            skin_parts.append(add_cylinder(f"UpperDivFore_{s}", (s * 1.04, -0.02, tz + 2.66), 0.10, 0.48, 16, mat_bronze, rotation=(math.radians(-12), s * math.radians(-10), 0), bevel_width=0.01))
            _add_sculpted_hand(skin_parts, f"UpperHand_{s}", (s * 1.06, -0.08, tz + 2.86), s, mat_bronze, scale=0.95, pose="blessing", detail_parts=detail_parts, mat_nail=mat_gold)
            detail_parts.append(add_cylinder(f"UpperBangle_{s}", (s * 1.06, -0.06, tz + 2.74), 0.125, 0.08, 16, mat_gold))

    _add_sculpted_feet_and_anklets(skin_parts, detail_parts, tz, mat_bronze, mat_gold, foot_y=-0.68, mat_nail=mat_gold)
    parts.append(_voxel_sculpt_fuse(skin_parts, "FullBodyMythicTempleSculpt", mat_bronze, voxel_size=0.014, smooth_iters=2))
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
    _build_conical_kirita_mukuta(parts, hz, 0.52, mat_gold, crest_mat=mat_robe)
    _build_temple_prabhavali_arch(parts, tz, hz + 1.2, mat_bronze, mat_gold)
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

    hz = tz + 3.26
    skin_parts = []
    detail_parts = []
    slug = spec.get("id", "").lower()
    has_beard = any(k in slug for k in ("viking", "spartan", "knight", "paladin", "samurai", "alchemist"))
    _add_sculpted_human_anatomy(
        skin_parts, detail_parts, tz + 0.35, hz, head_r=0.48,
        mat_skin=mat_skin, mat_hair=mat_hair, mat_eye=mat_eye, mat_iris=mat_iris,
        mat_gold=mat_gold, beard=has_beard, tilak=False, earrings=False,
        athletic_build=1.0, arm_pose="heroic", include_torso=False
    )
    for s in (-1, 1):
        skin_parts.append(add_cylinder(f"WarForearm_{s}", (s * 0.74, -0.12, tz + 1.82), 0.125, 0.46, 16, mat_skin, rotation=(math.radians(22), s * math.radians(-4), 0)))
        _add_sculpted_hand(skin_parts, f"WarHand_{s}", (s * 0.74, -0.22, tz + 1.58), s, mat_skin, scale=1.0, pose="grip", detail_parts=detail_parts, mat_nail=mat_nail)
    parts.append(_voxel_sculpt_fuse(skin_parts, "FullBodyWarriorAnatomy", mat_skin, voxel_size=0.0145, smooth_iters=2))
    parts.extend(detail_parts)

    parts.append(add_cylinder("WarBelt", (0, 0, tz + 1.66), 0.56, 0.22, 24, mat_gold, bevel_width=0.03))
    parts.append(add_cube("WarCuirass", (0, 0, tz + 2.20), (1.06, 0.64, 0.98), mat_armor, 0.14, 3))
    parts.append(add_cube("WarChestCrest", (0, -0.34, tz + 2.28), (0.44, 0.08, 0.44), mat_gold, 0.03, 2, rotation=(0, math.radians(45), 0)))
    for s in (-1, 1):
        parts.append(add_sphere(f"WarPauldron_{s}", (s * 0.68, 0.0, tz + 2.52), 0.28, mat_armor, 20, 14, scale=(1.1, 0.95, 0.85)))
        parts.append(add_cylinder(f"WarPauldronTrim_{s}", (s * 0.72, 0.0, tz + 2.38), 0.26, 0.07, 20, mat_gold))
        parts.append(add_cylinder(f"WarUpperArm_{s}", (s * 0.72, -0.04, tz + 2.16), 0.16, 0.56, 18, mat_dark, rotation=(math.radians(10), s * math.radians(6), 0), bevel_width=0.02))
        parts.append(add_sphere(f"WarElbow_{s}", (s * 0.74, -0.08, tz + 1.96), 0.15, mat_armor, 14, 10))
    for ci in (-1, 0, 1):
        parts.append(add_cube(f"WarCape_{ci}", (ci * 0.36, 0.46, tz + 1.52), (0.38, 0.10, 1.85), mat_dark, 0.03, 2, rotation=(math.radians(12), 0, math.radians(ci * -5))))
    parts.append(add_cylinder("WeaponHilt", (0.76, -0.34, tz + 1.62), 0.055, 0.52, 14, mat_dark, rotation=(math.radians(74), 0, 0)))
    parts.append(add_cube("WeaponGuard", (0.76, -0.56, tz + 1.68), (0.34, 0.08, 0.14), mat_gold, 0.02, 2))
    parts.append(add_cube("WeaponBlade", (0.76, -1.26, tz + 1.86), (0.07, 1.38, 0.18), mat_gold, 0.015, 2, rotation=(math.radians(-14), 0, 0)))
    parts.append(add_sphere("HelmCrown", (0, 0.06, hz + 0.28), 0.50, mat_armor, 28, 18, scale=(0.98, 1.04, 0.78)))
    parts.append(add_cube("HelmCrest", (0, 0.02, hz + 0.66), (0.10, 0.78, 0.28), mat_gold, 0.03, 2))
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
    """Precision kinetic planetary gear sculpture & clockwork astrolabe desk art with involute-style gear teeth."""
    mat_gear = make_material("MechGear", spec.get("primary_hex", "#334155"), roughness=0.32, metallic=0.58)
    mat_brass = make_material("MechBrass", spec.get("accent_hex", "#D97706"), roughness=0.24, metallic=0.82)
    mat_base = make_material("MechBase", spec.get("dark_hex", "#0F172A"), roughness=0.48, metallic=0.28)
    parts = []
    parts.append(add_cylinder("ClockBase", (0, 0, 0.18), 1.48, 0.36, 32, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("ClockRing", (0, 0, 0.38), 1.28, 0.08, 32, mat_brass, bevel_width=0.02))
    for s in (-1, 1):
        parts.append(add_cube(f"Gantry_{s}", (s * 1.12, 0, 1.38), (0.20, 0.34, 2.02), mat_base, 0.03, 2))
    cz = 1.68
    parts.append(add_cylinder("Axle", (0, 0, cz), 0.16, 2.38, 20, mat_brass, rotation=(0, math.pi / 2, 0), bevel_width=0.02))
    parts.append(add_cylinder("SunGear", (0, 0, cz), 0.72, 0.24, 36, mat_brass, rotation=(math.pi / 2, 0, 0), bevel_width=0.025))
    for i in range(18):
        ang = (2.0 * math.pi * i) / 18.0
        parts.append(add_cube(f"SunTooth_{i}", (math.cos(ang) * 0.78, 0, cz + math.sin(ang) * 0.78), (0.14, 0.22, 0.10), mat_brass, 0.015, 2, rotation=(0, -ang, 0)))
    for i in range(24):
        ang = (2.0 * math.pi * i) / 24.0
        parts.append(add_cube(f"AstroArc_{i}", (math.cos(ang) * 1.18, 0, cz + math.sin(ang) * 1.18), (0.12, 0.22, 0.34), mat_gear, 0.02, 2, rotation=(0, -ang, 0)))
    for p_i in range(3):
        pang = (2.0 * math.pi * p_i) / 3.0 + math.pi / 6.0
        px, pz = math.cos(pang) * 0.96, cz + math.sin(pang) * 0.96
        parts.append(add_cylinder(f"Planet_{p_i}", (px, -0.18, pz), 0.24, 0.18, 20, mat_gear, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
        for t in range(10):
            tang = (2.0 * math.pi * t) / 10.0
            parts.append(add_cube(f"PTooth_{p_i}_{t}", (px + math.cos(tang) * 0.27, -0.18, pz + math.sin(tang) * 0.27), (0.07, 0.16, 0.06), mat_brass, 0.01, 1, rotation=(0, -tang, 0)))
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
    """Viral Cute Articulated Print-in-Place Flexi Pet (Axolotl / Sea Turtle / Baby Dino) with segmented spine."""
    mat_body = make_material("PetBody", spec.get("primary_hex", "#F472B6"), roughness=0.38, metallic=0.10)
    mat_fin = make_material("PetFin", spec.get("accent_hex", "#FACC15"), roughness=0.32, metallic=0.25)
    mat_eye = make_material("PetEye", "#111827", roughness=0.15, metallic=0.05)
    parts = []
    # Cute rounded sculpted head + glossy chibi eyes + side gills/ears
    parts.append(add_sphere("PetHead", (0, -1.22, 0.62), 0.64, mat_body, 28, 18, scale=(1.12, 1.04, 0.88)))
    for s in (-1, 1):
        parts.append(add_sphere(f"PetEye_{s}", (s * 0.34, -1.78, 0.72), 0.11, mat_eye, 16, 12))
        for gi in range(3):
            parts.append(add_sphere(f"PetGill_{s}_{gi}", (s * (0.76 + gi * 0.06), -1.16 + gi * 0.12, 0.56 + gi * 0.16), 0.14, mat_fin, 12, 8, scale=(1.35, 0.45, 0.55), rotation=(0, s * math.radians(20 - gi * 18), 0)))
    # 7 articulated curved body & tail segments + 4 stubby legs
    for i in range(7):
        frac = i / 6.0
        sy = -0.52 + i * 0.46
        r_seg = 0.56 * (1.0 - frac * 0.68)
        parts.append(add_sphere(f"PetSeg_{i}", (0, sy, max(0.28, r_seg * 0.86)), r_seg, mat_body, 20, 14, scale=(1.12, 0.78, 0.88)))
        parts.append(add_sphere(f"PetCrest_{i}", (0, sy, max(0.28, r_seg * 0.86) + r_seg * 0.76), r_seg * 0.32, mat_fin, 12, 8, scale=(0.45, 0.95, 1.25)))
        if i < 6:
            parts.append(add_cylinder(f"PetLink_{i}", (0, sy + 0.23, 0.34), max(0.10, r_seg * 0.35), 0.32, 12, mat_fin, rotation=(math.pi / 2, 0, 0)))
    for ly in (-0.48, 0.48):
        for s in (-1, 1):
            parts.append(add_sphere(f"PetFoot_{s}_{ly}", (s * 0.64, ly, 0.22), 0.24, mat_body, 14, 10, scale=(1.25, 0.85, 0.72)))
    return parts


def build_dice_tower(spec):
    """Viral Tabletop RPG Castle Dice Tower with battlement chute, carved gothic arch & walled dice catch tray."""
    mat_stone = make_material("TowerStone", spec.get("primary_hex", "#475569"), roughness=0.58, metallic=0.10)
    mat_trim = make_material("TowerTrim", spec.get("accent_hex", "#D97706"), roughness=0.28, metallic=0.65)
    mat_base = make_material("TowerBase", spec.get("dark_hex", "#1E293B"), roughness=0.55, metallic=0.12)
    parts = []
    # Walled dice catch tray extending forward (-Y)
    parts.append(add_cube("TrayFloor", (0, -0.35, 0.14), (2.10, 2.85, 0.28), mat_base, 0.04, 2))
    parts.append(add_cube("TrayFrontWall", (0, -1.68, 0.42), (2.10, 0.22, 0.48), mat_stone, 0.03, 2))
    for s in (-1, 1):
        parts.append(add_cube(f"TraySideWall_{s}", (s * 0.96, -0.96, 0.42), (0.22, 1.56, 0.48), mat_stone, 0.03, 2))
    # Main octagonal castle tower chute with crenellated parapet & gothic exit arch
    parts.append(add_cylinder("TowerShaft", (0, 0.45, 1.72), 0.92, 2.95, 8, mat_stone, bevel_width=0.04))
    parts.append(add_cylinder("TowerRing1", (0, 0.45, 1.18), 0.98, 0.14, 8, mat_trim, bevel_width=0.02))
    parts.append(add_cylinder("TowerRing2", (0, 0.45, 2.38), 0.98, 0.14, 8, mat_trim, bevel_width=0.02))
    parts.append(add_cylinder("TowerParapet", (0, 0.45, 3.16), 1.06, 0.28, 8, mat_stone, bevel_width=0.03))
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        parts.append(add_cube(f"Merlon_{i}", (math.cos(ang) * 0.94, 0.45 + math.sin(ang) * 0.94, 3.44), (0.34, 0.24, 0.34), mat_trim if i % 2 == 0 else mat_stone, 0.02, 2, rotation=(0, 0, ang)))
    # Exit arch portal framing dice chute
    parts.append(add_cube("ExitArch", (0, -0.44, 0.72), (1.06, 0.28, 0.84), mat_trim, 0.04, 2))
    return parts


def build_lithophane_box(spec):
    """Architectural Backlit LED Lightbox & Lithophane Display Frame with stepped bezel & weighted base."""
    mat_frame = make_material("LithoFrame", spec.get("primary_hex", "#18181B"), roughness=0.40, metallic=0.22)
    mat_panel = make_material("LithoGlow", spec.get("accent_hex", "#FDE68A"), roughness=0.35, metallic=0.06)
    mat_trim = make_material("LithoTrim", spec.get("dark_hex", "#D97706"), roughness=0.26, metallic=0.72)
    parts = []
    parts.append(add_cube("LithoBase", (0, 0, 0.18), (2.75, 1.15, 0.36), mat_frame, 0.05, 3))
    parts.append(add_cube("LithoTrimBar", (0, -0.56, 0.24), (2.52, 0.10, 0.14), mat_trim, 0.02, 2))
    # Backlit sculpted relief housing + recessed luminous panel with geometric relief waves
    parts.append(add_cube("BoxHousing", (0, 0.06, 1.54), (2.52, 0.64, 2.38), mat_frame, 0.06, 3))
    parts.append(add_cube("GlowPanel", (0, -0.22, 1.54), (2.12, 0.14, 1.98), mat_panel, 0.02, 2))
    for wi in range(5):
        parts.append(add_sphere(f"ReliefWave_{wi}", (-0.72 + wi * 0.36, -0.28, 1.18 + (wi % 2) * 0.42), 0.34, mat_panel, 16, 12, scale=(0.95, 0.24, 1.65)))
    parts.append(add_cube("TopCrest", (0, 0.06, 2.78), (2.62, 0.72, 0.14), mat_trim, 0.03, 2))
    return parts


def build_geometric_bust(spec):
    """Viral Faceted Low-Poly Museum Sculpture Bust & Wildlife Trophy on Architectural Pedestal."""
    mat_sculpt = make_material("BustPrimary", spec.get("primary_hex", "#E2E8F0"), roughness=0.38, metallic=0.22)
    mat_gold = make_material("BustAccent", spec.get("accent_hex", "#D6B26E"), roughness=0.24, metallic=0.78)
    mat_base = make_material("BustPlinth", spec.get("dark_hex", "#111827"), roughness=0.50, metallic=0.18)
    parts = []
    # Museum gallery pedestal
    parts.append(add_cube("GalleryPlinth", (0, 0, 0.32), (1.76, 1.76, 0.64), mat_base, 0.06, 3))
    parts.append(add_cube("PlinthPlaque", (0, -0.88, 0.32), (0.96, 0.08, 0.28), mat_gold, 0.02, 2))
    parts.append(add_cylinder("PlinthCollar", (0, 0, 0.76), 0.68, 0.24, 8, mat_gold, bevel_width=0.03))
    # Faceted geometric bust shoulders, neck & sculpted faceted crown/mane head
    parts.append(add_cylinder("BustShoulders", (0, 0, 1.24), 0.96, 0.76, 8, mat_sculpt, bevel_width=0.06))
    parts.append(add_cylinder("BustNeck", (0, 0.04, 1.76), 0.44, 0.56, 8, mat_sculpt, bevel_width=0.04))
    parts.append(add_sphere("BustHead", (0, -0.08, 2.38), 0.68, mat_sculpt, 10, 8, scale=(0.88, 1.05, 1.12)))
    # Radial faceted geometric mane / crown spikes (iconic museum lion/wolf/guardian silhouette)
    for i in range(14):
        ang = (2.0 * math.pi * i) / 14.0
        parts.append(add_sphere(f"FacetCrest_{i}", (math.cos(ang) * 0.68, 0.14, 2.38 + math.sin(ang) * 0.72), 0.26, mat_gold if i % 2 == 0 else mat_sculpt, 6, 5, scale=(1.15, 0.65, 1.15), rotation=(0, -ang, 0)))
    parts.append(add_cube("BustSnout", (0, -0.72, 2.26), (0.42, 0.46, 0.34), mat_sculpt, 0.04, 2))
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
    """Viral threaded Dragon-Scale Mystery Egg with 6 staggered tiers of sculpted overlapping diamond scales & pedestal."""
    mat_scale = make_material("EggScale", spec.get("primary_hex", "#047857"), roughness=0.28, metallic=0.45)
    mat_gold = make_material("EggTrim", spec.get("accent_hex", "#F59E0B"), roughness=0.22, metallic=0.78)
    mat_base = make_material("EggStand", spec.get("dark_hex", "#111827"), roughness=0.48, metallic=0.22)
    parts = []
    # Clawed display stand base
    parts.append(add_cylinder("EggStandBase", (0, 0, 0.16), 1.12, 0.32, 24, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("EggStandRing", (0, 0, 0.34), 0.96, 0.10, 24, mat_gold, bevel_width=0.02))
    # Ovoid egg core + threaded waist seam ring
    parts.append(add_sphere("EggCore", (0, 0, 1.62), 1.06, mat_scale, 36, 24, scale=(0.94, 0.94, 1.32)))
    parts.append(add_cylinder("EggThreadSeam", (0, 0, 1.48), 1.04, 0.10, 32, mat_gold, bevel_width=0.02))
    # 6 staggered rings of 14 overlapping sculpted dragon scales
    for tier, (zt, rt, tilt) in enumerate([(0.72, 0.78, 28), (1.06, 0.94, 16), (1.42, 1.02, 4), (1.80, 0.98, -10), (2.18, 0.84, -22), (2.54, 0.58, -34)]):
        count = 14 if tier < 5 else 10
        for i in range(count):
            ang = (2.0 * math.pi * i) / count + (tier % 2) * (math.pi / count)
            sx, sy = math.cos(ang) * rt, math.sin(ang) * rt
            parts.append(add_sphere(f"Scale_{tier}_{i}", (sx, sy, zt), 0.22, mat_scale if (tier + i) % 3 else mat_gold, 12, 8, scale=(0.55, 0.95, 1.25), rotation=(math.radians(tilt) * math.sin(ang), -math.radians(tilt) * math.cos(ang), ang)))
    parts.append(add_sphere("EggCrownTip", (0, 0, 2.94), 0.22, mat_gold, 16, 12, scale=(1.0, 1.0, 1.35)))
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
    """Viral Fantasy Bookshelf Insert Book Nook with gothic carved archway, stepped stone alley, lantern & crest."""
    mat_wall = make_material("NookStone", spec.get("primary_hex", "#334155"), roughness=0.52, metallic=0.14)
    mat_gold = make_material("NookGold", spec.get("accent_hex", "#F59E0B"), roughness=0.26, metallic=0.72)
    mat_dark = make_material("NookShadow", spec.get("dark_hex", "#0F172A"), roughness=0.58, metallic=0.12)
    parts = []
    # Bookshelf insert enclosure (tall narrow architectural box with open front)
    parts.append(add_cube("NookFloor", (0, 0, 0.14), (1.85, 2.45, 0.28), mat_dark, 0.04, 2))
    parts.append(add_cube("NookRoof", (0, 0, 3.16), (1.85, 2.45, 0.24), mat_wall, 0.04, 2))
    parts.append(add_cube("NookBack", (0, 1.12, 1.65), (1.85, 0.22, 3.04), mat_dark, 0.04, 2))
    for s in (-1, 1):
        parts.append(add_cube(f"NookSide_{s}", (s * 0.82, 0, 1.65), (0.22, 2.45, 3.04), mat_wall, 0.04, 2))
        # Carved gothic front columns
        parts.append(add_cylinder(f"FrontCol_{s}", (s * 0.72, -1.16, 1.65), 0.16, 2.86, 16, mat_gold, bevel_width=0.02))
        # Recessed interior side arches
        for ay in (-0.45, 0.35):
            parts.append(add_cylinder(f"InnerPil_{s}_{ay}", (s * 0.64, ay, 1.56), 0.11, 2.65, 12, mat_wall))
    # Stepped cobblestone alley stairs inside book nook
    for st in range(5):
        parts.append(add_cube(f"AlleyStep_{st}", (0, -0.75 + st * 0.38, 0.32 + st * 0.14), (1.36, 0.42, 0.16), mat_wall, 0.02, 2))
    # Central glowing fantasy archway crest & hanging lantern
    parts.append(add_cube("ArchLintel", (0, -1.14, 2.94), (1.68, 0.28, 0.32), mat_gold, 0.04, 2))
    parts.append(add_sphere("CrestMedallion", (0, -1.28, 2.94), 0.24, mat_gold, 18, 12, scale=(1.0, 0.45, 1.2)))
    parts.append(add_cylinder("BackPortal", (0, 0.94, 1.68), 0.56, 0.18, 24, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.03))
    parts.append(add_sphere("HangingLantern", (0, -0.58, 2.52), 0.20, mat_gold, 16, 12, scale=(0.85, 0.85, 1.25)))
    parts.append(add_cylinder("LanternChain", (0, -0.58, 2.84), 0.045, 0.44, 10, mat_dark))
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


def build_model(spec):
    arch = spec.get("archetype", "sentinel")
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
    scene.cycles.samples = 20
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    # Soft studio world
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.09, 0.11, 0.15, 1.0)
        bg.inputs["Strength"].default_value = 1.2

    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0, 0, 0))
    ground = bpy.context.active_object
    assign_mat(ground, make_material("Ground", "#1E222B", roughness=0.78, metallic=0.05))

    # Three-point studio lighting
    def add_area_light(name, loc, energy, size, color, target=(0, 0, 2.2)):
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

    add_area_light("KeyLight", (4.5, -5.0, 6.2), 620.0, 4.0, (1.0, 0.96, 0.90))
    add_area_light("FillLight", (-5.0, -3.5, 4.0), 260.0, 5.0, (0.78, 0.88, 1.0))
    add_area_light("RimLight", (0.5, 5.2, 5.0), 480.0, 3.5, (1.0, 1.0, 1.0))

    # Camera helper
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 52
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Auto-frame camera from actual unscaled render_parts bounding box
    all_pts = [obj.matrix_world @ Vector(c) for obj in render_parts for c in obj.bound_box]
    min_v = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
    max_v = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
    center = (min_v + max_v) * 0.5
    span = max(max_v.x - min_v.x, max_v.y - min_v.y, max_v.z - min_v.z, 1.5)
    dist = span * 1.95
    target = Vector((center.x, center.y, center.z))
    shots = [
        ("hero.png", target + Vector((dist * 0.58, -dist * 0.78, dist * 0.34))),
        ("side.png", target + Vector((dist * 0.98, -dist * 0.05, dist * 0.14))),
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
