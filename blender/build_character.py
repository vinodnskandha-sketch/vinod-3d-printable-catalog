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


def make_material(name: str, hex_color: str, roughness: float = 0.42, metallic: float = 0.15):
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = hex_to_rgba(hex_color)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
    return mat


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


def add_sphere(name, location, radius, mat, segments=32, rings=20, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_mat(obj, mat)
    set_smooth(obj, True)
    return obj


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
    """Original, copyright-free stylized cricket batter figurine with helmet grill, pads & willow bat."""
    mat_jersey = make_material("Jersey", spec.get("primary_hex", "#1D4ED8"), roughness=0.45, metallic=0.08)
    mat_accent = make_material("JerseyTrim", spec.get("accent_hex", "#FACC15"), roughness=0.35, metallic=0.25)
    mat_pad = make_material("PadsWhite", "#E5E7EB", roughness=0.52, metallic=0.05)
    mat_bat = make_material("WillowBat", "#D4A373", roughness=0.58, metallic=0.05)
    mat_base = make_material("PitchBase", spec.get("dark_hex", "#223326"), roughness=0.65, metallic=0.05)
    parts = []
    # Pitch pedestal
    parts.append(add_cylinder("PitchBase", (0, 0, 0.16), 1.42, 0.32, 6, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("PitchTrim", (0, 0, 0.34), 1.24, 0.08, 6, mat_accent, bevel_width=0.015))
    top_z = 0.38
    # Legs with batting pads & boots
    for side in (-1, 1):
        sx = side * 0.36
        parts.append(add_cube(f"Boot_{side}", (sx, -0.10, top_z + 0.14), (0.44, 0.72, 0.28), mat_pad, 0.05))
        parts.append(add_cube(f"Pad_{side}", (sx, -0.06, top_z + 0.68), (0.44, 0.44, 0.88), mat_pad, 0.07))
        parts.append(add_cube(f"PadKnee_{side}", (sx, -0.26, top_z + 1.02), (0.38, 0.14, 0.22), mat_accent, 0.03))
    # Torso jersey + collar
    parts.append(add_cube("JerseyTorso", (0, 0, top_z + 1.78), (1.16, 0.76, 1.12), mat_jersey, 0.10, 3))
    parts.append(add_cube("JerseyStripe", (0, -0.39, top_z + 1.88), (0.94, 0.08, 0.20), mat_accent, 0.02))
    parts.append(add_cylinder("JerseyCollar", (0, 0, top_z + 2.38), 0.38, 0.18, 20, mat_accent, bevel_width=0.02))
    # Arms & batting gloves
    for side in (-1, 1):
        parts.append(add_cylinder(f"Arm_{side}", (side * 0.74, -0.06, top_z + 1.82), 0.18, 0.88, 16, mat_jersey, rotation=(math.radians(16), side * math.radians(14), 0)))
        parts.append(add_sphere(f"Glove_{side}", (side * 0.78, -0.22, top_z + 1.32), 0.22, mat_pad, 18, 12))
    # Iconic willow cricket bat resting upright in front-right hand
    parts.append(add_cylinder("BatHandle", (0.78, -0.36, top_z + 1.62), 0.07, 0.62, 14, mat_base, bevel_width=0.01))
    parts.append(add_cube("BatBlade", (0.78, -0.36, top_z + 0.78), (0.34, 0.14, 1.24), mat_bat, 0.03, 2))
    parts.append(add_cube("BatSpine", (0.78, -0.28, top_z + 0.78), (0.14, 0.10, 1.10), mat_bat, 0.02, 2))
    # Stylized helmet + visor peak + face grill bars
    hz = top_z + 3.02
    parts.append(add_sphere("HeadDome", (0, 0, hz), 0.64, mat_jersey, 28, 18))
    parts.append(add_cube("HelmetPeak", (0, -0.56, hz + 0.18), (0.84, 0.42, 0.10), mat_accent, 0.03))
    for g_off in (-0.16, 0.0, 0.16):
        parts.append(add_cube(f"GrillH_{g_off}", (0, -0.62, hz - 0.18 + g_off * 0.45), (0.72, 0.06, 0.05), mat_pad, 0.01, 1))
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
    """Shared stepped lotus pedestal base for Indian heritage figurines."""
    parts.append(add_cylinder("LotusBaseBot", (0, 0, 0.16), 1.46, 0.32, 12, mat_base, bevel_width=0.04))
    parts.append(add_cylinder("LotusBaseTop", (0, 0, 0.36), 1.24, 0.16, 24, mat_gold, bevel_width=0.025))
    for i in range(12):
        ang = (2.0 * math.pi * i) / 12.0
        parts.append(add_sphere(f"PlinthPetal_{i}", (math.cos(ang) * 1.22, math.sin(ang) * 1.22, 0.32), 0.22, mat_gold, 12, 8, scale=(0.75, 1.15, 0.55)))
    return 0.44


def build_epic_archer(spec):
    """Stylized Ramayana/Mahabharata Archer miniature with mukut crown, angavastram sash, quiver & curved bow."""
    mat_robe = make_material("EpicRobe", spec.get("primary_hex", "#D97706"), roughness=0.46, metallic=0.10)
    mat_gold = make_material("EpicGold", spec.get("accent_hex", "#EAB308"), roughness=0.25, metallic=0.72)
    mat_dark = make_material("EpicBase", spec.get("dark_hex", "#2B2118"), roughness=0.52, metallic=0.15)
    mat_skin = make_material("EpicBronze", spec.get("skin_hex", "#C68B59"), roughness=0.48, metallic=0.12)
    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)

    # Lower dhoti robe + feet
    parts.append(add_cylinder("DhotiLower", (0, 0, tz + 0.56), 0.62, 1.08, 16, mat_robe, bevel_width=0.05))
    parts.append(add_cylinder("WaistSash", (0, 0, tz + 1.12), 0.66, 0.22, 20, mat_gold, bevel_width=0.03))
    # Heroic torso + diagonal angavastram shawl
    parts.append(add_cube("EpicTorso", (0, 0, tz + 1.72), (1.08, 0.68, 1.04), mat_skin, 0.14, 3))
    parts.append(add_cube("Angavastram", (0, -0.34, tz + 1.76), (0.34, 0.12, 1.18), mat_robe, 0.04, 2, rotation=(0, math.radians(32), 0)))
    parts.append(add_cylinder("NeckGarland", (0, 0, tz + 2.26), 0.44, 0.16, 20, mat_gold, bevel_width=0.02))
    # Back quiver with arrow fletchings
    parts.append(add_cylinder("Quiver", (0.28, 0.46, tz + 1.88), 0.18, 1.05, 16, mat_dark, rotation=(math.radians(12), math.radians(-18), 0), bevel_width=0.02))
    for a in (-0.06, 0.0, 0.06):
        parts.append(add_cylinder(f"Arrow_{a}", (0.36 + a, 0.52, tz + 2.48), 0.035, 0.34, 10, mat_gold))
    # Arms
    for side in (-1, 1):
        parts.append(add_cylinder(f"Arm_{side}", (side * 0.72, -0.05, tz + 1.78), 0.17, 0.88, 16, mat_skin, rotation=(math.radians(14), side * math.radians(14), 0)))
        parts.append(add_cylinder(f"ArmBand_{side}", (side * 0.72, -0.05, tz + 1.98), 0.20, 0.12, 16, mat_gold))
    # Continuous solid Kodanda / Gandiva Bow fused cleanly to left arm
    for seg_i, (dz, dy, rot_x) in enumerate([(-0.88, -0.14, -28), (-0.44, -0.32, -14), (0.0, -0.38, 0), (0.44, -0.32, 14), (0.88, -0.14, 28)]):
        parts.append(add_cylinder(f"BowSeg_{seg_i}", (-0.80, dy, tz + 1.62 + dz), 0.08, 0.64, 14, mat_gold, rotation=(math.radians(rot_x), 0, 0), bevel_width=0.015))
    parts.append(add_cube("BowGripBridge", (-0.76, -0.22, tz + 1.62), (0.24, 0.34, 0.22), mat_gold, 0.03, 2))
    # Head + tiered Mukut Crown + Prabhamandala halo
    hz = tz + 2.86
    parts.append(add_sphere("Head", (0, 0, hz), 0.56, mat_skin, 28, 18))
    parts.append(add_cylinder("CrownBase", (0, 0, hz + 0.42), 0.48, 0.24, 20, mat_gold, bevel_width=0.03))
    parts.append(add_cylinder("CrownMid", (0, 0, hz + 0.68), 0.34, 0.30, 16, mat_gold, bevel_width=0.03))
    parts.append(add_sphere("CrownTip", (0, 0, hz + 0.92), 0.15, mat_gold, 16, 10))
    parts.append(add_cylinder("HaloDisc", (0, 0.42, hz + 0.16), 0.88, 0.09, 32, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    return parts


def build_epic_mace(spec):
    """Stylized Ramayana/Mahabharata Gada Warrior miniature (Hanuman / Bhima / Balarama) with sculpted mace & halo."""
    mat_robe = make_material("MaceRobe", spec.get("primary_hex", "#EA580C"), roughness=0.45, metallic=0.10)
    mat_gold = make_material("MaceGold", spec.get("accent_hex", "#F59E0B"), roughness=0.24, metallic=0.75)
    mat_dark = make_material("MaceBase", spec.get("dark_hex", "#291810"), roughness=0.52, metallic=0.15)
    mat_skin = make_material("MaceBronze", spec.get("skin_hex", "#D97736"), roughness=0.46, metallic=0.14)
    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)

    # Strong stance + dhoti + broad heroic chest
    parts.append(add_cylinder("Dhoti", (0, 0, tz + 0.56), 0.68, 1.08, 16, mat_robe, bevel_width=0.05))
    parts.append(add_cylinder("BeltGold", (0, 0, tz + 1.12), 0.72, 0.24, 20, mat_gold, bevel_width=0.03))
    parts.append(add_cube("HeroChest", (0, 0, tz + 1.76), (1.26, 0.78, 1.12), mat_skin, 0.18, 3))
    parts.append(add_cylinder("ChestGarland", (0, -0.10, tz + 2.18), 0.52, 0.18, 24, mat_gold, bevel_width=0.025))
    for side in (-1, 1):
        parts.append(add_sphere(f"Shoulder_{side}", (side * 0.76, 0, tz + 2.12), 0.26, mat_skin, 18, 12))
        parts.append(add_cylinder(f"Arm_{side}", (side * 0.80, -0.06, tz + 1.68), 0.19, 0.86, 16, mat_skin))
        parts.append(add_cylinder(f"Wrist_{side}", (side * 0.80, -0.06, tz + 1.32), 0.22, 0.14, 16, mat_gold))
    # Iconic Sculpted Gada (Mace) with fluted gold sphere head
    parts.append(add_cylinder("GadaShaft", (0.94, -0.18, tz + 1.38), 0.085, 1.65, 16, mat_gold, bevel_width=0.015))
    parts.append(add_sphere("GadaHead", (0.94, -0.18, tz + 0.54), 0.42, mat_gold, 24, 16))
    parts.append(add_cylinder("GadaCollar", (0.94, -0.18, tz + 0.94), 0.22, 0.16, 16, mat_robe, bevel_width=0.02))
    parts.append(add_sphere("GadaPommel", (0.94, -0.18, tz + 2.24), 0.14, mat_gold, 14, 10))
    # Head + Mukut Crown + Sacred Halo
    hz = tz + 2.90
    parts.append(add_sphere("Head", (0, 0, hz), 0.58, mat_skin, 28, 18))
    parts.append(add_cylinder("Crown1", (0, 0, hz + 0.44), 0.50, 0.24, 20, mat_gold, bevel_width=0.03))
    parts.append(add_cylinder("Crown2", (0, 0, hz + 0.72), 0.34, 0.32, 16, mat_gold, bevel_width=0.03))
    parts.append(add_sphere("CrownTip", (0, 0, hz + 0.96), 0.15, mat_gold, 16, 10))
    parts.append(add_cylinder("SacredHalo", (0, 0.44, hz + 0.18), 0.96, 0.10, 36, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.02))
    return parts


def build_epic_divine(spec):
    """Stylized ceremonial heritage figurine (Krishna / Sita / Draupadi / Bhishma / Sages) with ornate halo & lotus plinth."""
    mat_robe = make_material("DivRobe", spec.get("primary_hex", "#1D4ED8"), roughness=0.44, metallic=0.12)
    mat_gold = make_material("DivGold", spec.get("accent_hex", "#FACC15"), roughness=0.24, metallic=0.74)
    mat_dark = make_material("DivBase", spec.get("dark_hex", "#1E293B"), roughness=0.50, metallic=0.15)
    mat_skin = make_material("DivTone", spec.get("skin_hex", "#60A5FA"), roughness=0.45, metallic=0.12)
    parts = []
    tz = _add_lotus_plinth(parts, mat_dark, mat_gold)

    # Flowing ceremonial robes + waist girdle
    parts.append(add_cylinder("RobeSkirt", (0, 0, tz + 0.62), 0.74, 1.22, 24, mat_robe, bevel_width=0.06))
    parts.append(add_cylinder("RobeTrim", (0, 0, tz + 0.14), 0.80, 0.16, 24, mat_gold, bevel_width=0.03))
    parts.append(add_cylinder("WaistGirdle", (0, 0, tz + 1.24), 0.62, 0.22, 24, mat_gold, bevel_width=0.03))
    parts.append(add_cube("UpperRobe", (0, 0, tz + 1.82), (0.98, 0.64, 1.02), mat_skin, 0.16, 3))
    parts.append(add_cube("DrapeShawl", (0, -0.32, tz + 1.82), (0.36, 0.12, 1.15), mat_robe, 0.04, 2, rotation=(0, math.radians(-26), 0)))
    # Graceful arms + ceremonial flute / staff across front
    for side in (-1, 1):
        parts.append(add_cylinder(f"Arm_{side}", (side * 0.66, -0.14, tz + 1.78), 0.15, 0.82, 16, mat_skin, rotation=(math.radians(24), side * math.radians(16), 0)))
        parts.append(add_cylinder(f"Bangle_{side}", (side * 0.62, -0.26, tz + 1.46), 0.18, 0.10, 16, mat_gold))
    parts.append(add_cylinder("CeremonialFlute", (0.12, -0.44, tz + 2.24), 0.06, 1.55, 16, mat_gold, rotation=(0, math.radians(78), math.radians(-10)), bevel_width=0.015))
    # Head + Ornate Mukut + Crest + Radiant Halo Arch
    hz = tz + 2.86
    parts.append(add_sphere("Head", (0, 0, hz), 0.54, mat_skin, 28, 18))
    parts.append(add_cylinder("Crown1", (0, 0, hz + 0.42), 0.46, 0.22, 20, mat_gold, bevel_width=0.03))
    parts.append(add_cylinder("Crown2", (0, 0, hz + 0.68), 0.30, 0.30, 16, mat_gold, bevel_width=0.03))
    parts.append(add_sphere("PeacockCrest", (0.24, -0.06, hz + 0.92), 0.22, mat_robe, 16, 12, scale=(0.65, 0.35, 1.25)))
    parts.append(add_cylinder("Prabhamandala", (0, 0.44, hz + 0.18), 1.02, 0.10, 36, mat_gold, rotation=(math.pi / 2, 0, 0), bevel_width=0.025))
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
    scene.cycles.samples = 16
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
