"""Vectorized 3D Signed Distance Field (SDF) raymarcher & cinematic PBR shader.

Sculpts a sleek, heroic, high-contrast 3D Dark Knight with angular cowl,
razor-slanted glowing Bat-eyes, broad V-tapered tactical armor, sculpted
gauntlet blades, athletic power stance, sweeping dramatic bat-wing cape,
tactical bronze-gold utility belt, and cinematic Gotham rim lighting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

import numpy as np
from PIL import Image

Vec3 = Tuple[float, float, float]


# ---------------------------------------------------------------------------
# Vectorized 3D SDF Math & Primitives (float32)
# ---------------------------------------------------------------------------

def _norm3(v: Vec3) -> np.ndarray:
    arr = np.array(v, dtype=np.float32)
    return arr / (np.linalg.norm(arr) + 1e-8)


def rot_x(p: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 1e-5:
        return p
    c, s = math.cos(angle), math.sin(angle)
    out = p.copy()
    out[..., 1] = c * p[..., 1] - s * p[..., 2]
    out[..., 2] = s * p[..., 1] + c * p[..., 2]
    return out


def rot_y(p: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 1e-5:
        return p
    c, s = math.cos(angle), math.sin(angle)
    out = p.copy()
    out[..., 0] = c * p[..., 0] + s * p[..., 2]
    out[..., 2] = -s * p[..., 0] + c * p[..., 2]
    return out


def rot_z(p: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 1e-5:
        return p
    c, s = math.cos(angle), math.sin(angle)
    out = p.copy()
    out[..., 0] = c * p[..., 0] - s * p[..., 1]
    out[..., 1] = s * p[..., 0] + c * p[..., 1]
    return out


def sd_sphere(p: np.ndarray, c: Vec3, r: float) -> np.ndarray:
    dx = p[..., 0] - c[0]
    dy = p[..., 1] - c[1]
    dz = p[..., 2] - c[2]
    return np.sqrt(dx * dx + dy * dy + dz * dz) - r


def sd_ellipsoid(p: np.ndarray, c: Vec3, r: Vec3) -> np.ndarray:
    px = (p[..., 0] - c[0]) / r[0]
    py = (p[..., 1] - c[1]) / r[1]
    pz = (p[..., 2] - c[2]) / r[2]
    k0 = np.sqrt(px * px + py * py + pz * pz) + 1e-8
    qx = px / r[0]
    qy = py / r[1]
    qz = pz / r[2]
    k1 = np.sqrt(qx * qx + qy * qy + qz * qz) + 1e-8
    return k0 * (k0 - 1.0) / k1


def sd_round_box(p: np.ndarray, c: Vec3, b: Vec3, r: float) -> np.ndarray:
    qx = np.abs(p[..., 0] - c[0]) - b[0]
    qy = np.abs(p[..., 1] - c[1]) - b[1]
    qz = np.abs(p[..., 2] - c[2]) - b[2]
    mx = np.maximum(qx, 0.0)
    my = np.maximum(qy, 0.0)
    mz = np.maximum(qz, 0.0)
    outside = np.sqrt(mx * mx + my * my + mz * mz)
    inside = np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0.0)
    return outside + inside - r


def sd_capsule(p: np.ndarray, a: Vec3, b: Vec3, r1: float, r2: Optional[float] = None) -> np.ndarray:
    ax, ay, az = a
    bx, by, bz = b
    pax = p[..., 0] - ax
    pay = p[..., 1] - ay
    paz = p[..., 2] - az
    bax, bay, baz = bx - ax, by - ay, bz - az
    ba_dot = bax * bax + bay * bay + baz * baz + 1e-8
    h = np.clip((pax * bax + pay * bay + paz * baz) / ba_dot, 0.0, 1.0)
    dx = pax - bax * h
    dy = pay - bay * h
    dz = paz - baz * h
    r = r1 if r2 is None else (r1 + (r2 - r1) * h)
    return np.sqrt(dx * dx + dy * dy + dz * dz) - r


def smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    return -smin(-a, -b, k)


def sd_bat_2d(x: np.ndarray, y: np.ndarray, sx: float, sy: float) -> np.ndarray:
    """Razor-sharp iconic Dark Knight bat crest silhouette in 2D."""
    ax = np.abs(x) / sx
    ay = y / sy
    # Wide sweeping outer wings
    wing = np.sqrt((ax * 0.90) ** 2 + ((ay - 0.06) * 2.05) ** 2) - 0.86
    # Sharp outer wing tips sweeping upward
    tip = np.sqrt(((ax - 0.68) * 1.6) ** 2 + ((ay - 0.16) * 2.4) ** 2) - 0.40
    # Crisp bottom twin bat-wing scallops
    cut1 = np.sqrt((ax - 0.36) ** 2 + (ay + 0.56) ** 2) - 0.40
    cut2 = np.sqrt((ax - 0.82) ** 2 + (ay + 0.36) ** 2) - 0.34
    # Deep top curve between ears and wing shoulders
    top_cut = np.sqrt((ax - 0.32) ** 2 + (ay - 0.66) ** 2) - 0.44
    # Sharp center bat ears + pointed tail (cleanly bounded)
    ears = np.maximum(np.abs(ax - 0.085) - 0.048, np.abs(ay - 0.18) - 0.16)
    tail = np.sqrt((ax * 2.8) ** 2 + (ay + 0.28) ** 2) - 0.26

    d = np.minimum(np.minimum(wing, tip), np.minimum(ears, tail))
    d = np.maximum(d, -cut1)
    d = np.maximum(d, -cut2)
    d = np.maximum(d, -top_cut)
    # Clamp bounding box so expanded trim never leaks upward onto collarbone
    bbox = np.maximum(ax - 1.05, np.abs(ay) - 0.62)
    d = np.maximum(d, bbox)
    return d * min(sx, sy)


# ---------------------------------------------------------------------------
# Pose Parameters
# ---------------------------------------------------------------------------

@dataclass
class Pose3D:
    yaw: float = 0.28
    pitch: float = 0.0
    body_dx: float = 0.0
    body_dy: float = 0.0
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    crouch: float = 0.0
    l_leg_swing: float = 0.0
    r_leg_swing: float = 0.0
    l_leg_lift: float = 0.0
    r_leg_lift: float = 0.0
    l_arm_pitch: float = 0.0
    r_arm_pitch: float = 0.0
    l_arm_out: float = 0.0
    r_arm_out: float = 0.0
    cape_billow: float = 0.24
    cape_lift: float = 0.0
    cape_wave: float = 0.0
    eye_mode: str = "fierce"    # fierce, blink, glance, happy, surprised, sleep
    mouth_mode: str = "stern"   # stern, smile, open, sleep
    sleeping: bool = False
    dragging: bool = False
    holding_batarang: bool = False
    fx_mode: str = "none"
    fx_phase: int = 0


# ---------------------------------------------------------------------------
# Material IDs
# ---------------------------------------------------------------------------
MAT_COWL = 1          # Deep obsidian matte-satin kevlar cowl, gauntlets, boots
MAT_ARMOR = 2         # Sculpted dark gunmetal / graphite tactical armor plates
MAT_ARMOR_DARK = 3    # Ballistic carbon undersuit / recessed joints
MAT_SKIN = 4          # Sculpted jaw/chin skin
MAT_EYE = 5           # Glowing razor-sharp emissive Bat-lenses
MAT_EMBLEM_TRIM = 6   # Subtle metallic crest bevel / accent
MAT_EMBLEM_BAT = 7    # Raised sharp Bat-crest
MAT_BELT_GOLD = 8     # Brushed tactical bronze-gold utility belt
MAT_BELT_DARK = 9     # Belt hardware / clasps
MAT_FIN = 10          # Razor gunmetal forearm blades
MAT_BATARANG = 11     # Gleaming metallic Batarang
MAT_CAPE_OUTER = 12   # Heavy sculpted gothic cape outer weave
MAT_CAPE_INNER = 13   # Deep shadowed cape inner lining
MAT_CAPE_CLASP = 14   # Metallic mantle collar clasps
MAT_TEDDY_FUR = 15    # Bat-Teddy companion plush
MAT_TEDDY_MUZZLE = 16
MAT_TEDDY_MASK = 17


@dataclass
class GBuffer:
    hit: np.ndarray
    depth: np.ndarray
    pos: np.ndarray
    normal: np.ndarray
    mat: np.ndarray
    ao: np.ndarray
    shadow: np.ndarray
    coverage: np.ndarray


# ---------------------------------------------------------------------------
# Heroic 3D Dark Knight Sculpt Evaluators
# ---------------------------------------------------------------------------

def _transform_to_rig(p: np.ndarray, pose: Pose3D) -> np.ndarray:
    q = p.copy()
    q[..., 0] -= pose.body_dx
    q[..., 1] -= pose.body_dy
    q = rot_y(q, -pose.yaw)
    q = rot_x(q, -pose.pitch)
    return q


def eval_body_sdf(
    p_world: np.ndarray,
    pose: Pose3D,
    include_belt: bool = False,
    with_mat: bool = False,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Sculpted heroic 3D Dark Knight with athletic V-taper, sharp cowl, and dynamic stance."""
    q = _transform_to_rig(p_world, pose)

    if pose.sleeping:
        # Iconic perched gargoyle-rooftop brooding silhouette draped in cape
        q_s = q.copy()
        q_s[..., 1] += 0.30
        qh = q_s.copy()
        qh[..., 1] -= 0.28
        qh[..., 2] -= 0.05
        qh = rot_x(qh, 0.22)
        qh = rot_y(qh, -0.08)
        head_d, head_m = _eval_head_sdf(qh, pose, with_mat=with_mat)
        body = sd_ellipsoid(q_s, (0.0, -0.06, -0.02), (0.30, 0.28, 0.26))
        d = np.minimum(head_d, body)
        if not with_mat:
            return d, None
        mat = np.where(head_d <= body, head_m, np.int16(MAT_ARMOR_DARK))
        return d, mat

    crouch_y = pose.crouch * 0.16
    torso_y = 0.04 - crouch_y

    # --- 1. Sharp Sculpted Heroic Head & Angular Cowl ---
    qh = q.copy()
    qh[..., 1] -= (0.50 - crouch_y * 1.05)
    qh[..., 2] -= 0.025 + pose.crouch * 0.05
    qh = rot_y(qh, -pose.head_yaw)
    qh = rot_x(qh, -pose.head_pitch)
    head_d, head_m = _eval_head_sdf(qh, pose, with_mat=with_mat)

    # Thick armored Batman cowl neck + traps seamlessly flowing into shoulders
    neck = sd_capsule(q, (0.0, 0.24 - crouch_y, -0.015), (0.0, 0.37 - crouch_y, 0.0), 0.105, 0.095)
    q_sym = q.copy()
    q_sym[..., 0] = np.abs(q[..., 0])
    traps = sd_capsule(
        q_sym,
        (0.06, 0.28 - crouch_y, -0.02),
        (0.24, 0.21 - crouch_y, -0.02),
        0.075,
        0.070,
    )

    # --- 2. Broad Heroic V-Tapered Armored Torso ---
    upper_chest = sd_ellipsoid(q, (0.0, torso_y + 0.12, 0.01), (0.285, 0.185, 0.175))
    mid_rib = sd_ellipsoid(q, (0.0, torso_y - 0.04, 0.0), (0.215, 0.155, 0.150))
    taper_waist = sd_ellipsoid(q, (0.0, torso_y - 0.19, -0.01), (0.168, 0.145, 0.135))
    torso = smin(upper_chest, mid_rib, 0.065)
    torso = smin(torso, taper_waist, 0.060)

    # Sleek angular Kevlar pectoral armor plates (recessed cleanly behind Bat crest)
    pec_p = q_sym.copy()
    pec_p[..., 0] -= 0.116
    pec_p[..., 1] -= torso_y + 0.132
    pec_p[..., 2] -= 0.114
    pec_p = rot_y(pec_p, -0.34)
    pec_p = rot_x(pec_p, 0.14)
    pec_plate = sd_round_box(pec_p, (0.0, 0.0, 0.0), (0.084, 0.058, 0.018), 0.022)

    # Subtle sculpted tactical abdominal armor segments
    ab1 = sd_round_box(q_sym, (0.052, torso_y - 0.015, 0.128), (0.036, 0.024, 0.015), 0.016)
    ab2 = sd_round_box(q_sym, (0.046, torso_y - 0.085, 0.122), (0.032, 0.022, 0.014), 0.016)
    ab3 = sd_round_box(q_sym, (0.040, torso_y - 0.148, 0.115), (0.028, 0.020, 0.013), 0.015)

    armor_plates = smin(torso, pec_plate, 0.035)
    armor_plates = smin(armor_plates, ab1, 0.026)
    armor_plates = smin(armor_plates, ab2, 0.024)
    armor_plates = smin(armor_plates, ab3, 0.022)

    # Sculpted angular Dark Knight shoulder deltoid armor (swept, not blocky!)
    deltoid = sd_ellipsoid(
        rot_z(q_sym - np.array([0.295, torso_y + 0.145, -0.005], dtype=np.float32), -0.28),
        (0.0, 0.0, 0.0),
        (0.105, 0.088, 0.105),
    )

    # Razor-Sharp Raised 3D Bat Chest Crest sitting proudly on curved chest contour!
    emb_y = torso_y + 0.116
    # Follow subtle chest curvature in Z so wingtips wrap naturally around the pecs
    chest_curve_z = 0.184 - 0.55 * (q[..., 0] ** 2)
    bat_2d = sd_bat_2d(q[..., 0], q[..., 1] - emb_y, 0.185, 0.076)
    bat_z = np.abs(q[..., 2] - (chest_curve_z + 0.012)) - 0.015
    emb_bat = np.maximum(bat_2d, bat_z)
    # Subtle metallic outline rim cleanly cradling the raised bat crest
    emb_trim = np.maximum(bat_2d - 0.007, np.abs(q[..., 2] - chest_curve_z) - 0.011)

    # Sleek armored hip/pelvis undersuit
    pelvis = sd_ellipsoid(q, (0.0, torso_y - 0.27, 0.0), (0.185, 0.095, 0.145))

    # --- 3. Heroic Muscular Bent Arms, Gauntlets & Swept Forearm Blades ---
    arm_d, arm_m = _eval_arms_sdf(q, pose, torso_y, with_mat=with_mat)

    # --- 4. Athletic Wide Power-Stance Legs & Tapered Combat Boots ---
    leg_d, leg_m = _eval_legs_sdf(q, pose, torso_y, crouch_y, with_mat=with_mat)

    # Assemble body
    d_torso = smin(armor_plates, neck, 0.035)
    d_torso = smin(d_torso, traps, 0.035)
    d_torso = smin(d_torso, deltoid, 0.025)
    d_torso = smin(d_torso, pelvis, 0.028)

    d = np.minimum(d_torso, head_d)
    d = np.minimum(d, emb_trim)
    d = np.minimum(d, emb_bat)
    d = np.minimum(d, arm_d)
    d = np.minimum(d, leg_d)

    belt_d = None
    belt_m = None
    if include_belt:
        belt_d, belt_m = eval_belt_sdf(p_world, pose, with_mat=with_mat)
        d = np.minimum(d, belt_d)

    if not with_mat:
        return d, None

    best_d = armor_plates
    mat = np.full(d.shape, MAT_ARMOR, dtype=np.int16)

    for cand_d, cand_m in (
        (neck, np.int16(MAT_COWL)),
        (traps, np.int16(MAT_COWL)),
        (pelvis, np.int16(MAT_COWL)),
        (deltoid, np.int16(MAT_COWL)),
    ):
        closer = cand_d < best_d
        mat = np.where(closer, cand_m, mat)
        best_d = np.minimum(best_d, cand_d)

    # Only paint raised Bat chest crest & trim on their actual surface (prevents smin seam bleed!)
    mat = np.where((emb_trim <= 0.006) & (emb_trim <= best_d + 0.006), np.int16(MAT_EMBLEM_TRIM), mat)
    best_d = np.minimum(best_d, emb_trim)
    mat = np.where((emb_bat <= 0.006) & (emb_bat <= best_d + 0.006), np.int16(MAT_EMBLEM_BAT), mat)
    best_d = np.minimum(best_d, emb_bat)

    for cand_d, cand_m in ((arm_d, arm_m), (leg_d, leg_m), (head_d, head_m)):
        closer = cand_d <= best_d + 0.002
        mat = np.where(closer, cand_m, mat)
        best_d = np.minimum(best_d, cand_d)

    if include_belt and belt_d is not None and belt_m is not None:
        mat = np.where(belt_d <= best_d + 0.002, belt_m, mat)

    return d, mat


def _eval_head_sdf(qh: np.ndarray, pose: Pose3D, with_mat: bool) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Sleek heroic Dark Knight cowl: sculpted cheekbones, blade ears, recessed fierce Bat-eyes."""
    # Refined heroic skull proportions (sleeker, taller, less round balloon)
    cranium = sd_ellipsoid(qh, (0.0, 0.055, -0.015), (0.185, 0.205, 0.210))
    # Angular sculpted cheekbone planes tapering to strong chiseled jawline
    cheek = sd_ellipsoid(qh, (0.0, -0.045, 0.020), (0.168, 0.145, 0.185))
    jaw = sd_ellipsoid(qh, (0.0, -0.135, 0.045), (0.118, 0.088, 0.138))
    head_base = smin(cranium, cheek, 0.045)
    head_base = smin(head_base, jaw, 0.048)

    qs = qh.copy()
    qs[..., 0] = np.abs(qh[..., 0])

    # Sharp sculpted V-brow arch seamlessly integrated into forehead (aerodynamic, zero overhang)
    brow_p = qs.copy()
    brow_p[..., 0] -= 0.068
    brow_p[..., 1] -= 0.040
    brow_p[..., 2] -= 0.162
    brow_p = rot_z(brow_p, -0.32)  # Sharp heroic inward V-frown!
    brow_p = rot_y(brow_p, -0.38)
    brow = sd_round_box(brow_p, (0.0, 0.0, 0.0), (0.048, 0.013, 0.018), 0.012)

    # Sharp sculpted angular cowl nose bridge
    nose = sd_capsule(qh, (0.0, 0.032, 0.190), (0.0, -0.042, 0.214), 0.017, 0.011)

    # Iconic tall razor-swept Dark Knight ears rising organically from temple planes!
    ear_p = qs.copy()
    ear_p[..., 0] -= 0.148
    ear_p[..., 1] -= 0.135
    ear_p[..., 2] -= -0.015
    ear_p = rot_z(ear_p, -0.05)   # Tall, sleek vertical gothic silhouette
    ear_p = rot_x(ear_p, -0.22)   # Aerodynamic sweep back
    ear = sd_capsule(ear_p, (0.0, 0.0, 0.0), (-0.008, 0.300, -0.065), 0.048, 0.006)
    ear = np.maximum(ear, np.abs(ear_p[..., 0]) - 0.026)

    cowl = smin(head_base, brow, 0.038)
    cowl = smin(cowl, nose, 0.016)
    cowl = smin(cowl, ear, 0.040)

    # Carve subtle recessed dark eye sockets under brow ridge so glowing lenses look intense!
    socket_p = qs.copy()
    socket_p[..., 0] -= 0.072
    socket_p[..., 1] -= 0.006
    socket_p[..., 2] -= 0.180
    socket_p = rot_y(socket_p, -0.36)
    socket_p = rot_z(socket_p, -0.26)
    eye_socket = sd_ellipsoid(socket_p, (0.0, 0.0, 0.0), (0.052, 0.020, 0.030))
    cowl = smax(cowl, -eye_socket, 0.008)

    # Angular Batman chin/mouth cutout framing a sharp heroic jawline
    cutout_box = sd_round_box(qh, (0.0, -0.118, 0.175), (0.074, 0.054, 0.080), 0.024)
    skin_jaw = sd_ellipsoid(qh, (0.0, -0.112, 0.136), (0.098, 0.080, 0.096))
    # Subtle chin cleft & mouth expression
    mouth_y = -0.118
    if pose.mouth_mode == "open":
        mouth_carve = sd_ellipsoid(qh, (0.0, mouth_y, 0.222), (0.028, 0.020, 0.025))
    elif pose.mouth_mode == "smile":
        my = qh[..., 1] - (mouth_y + 2.5 * (qh[..., 0] ** 2))
        mouth_carve = np.sqrt(
            np.maximum(0.0, np.abs(qh[..., 0]) - 0.032) ** 2 + my * my + (qh[..., 2] - 0.224) ** 2
        ) - 0.0055
    else:
        # Crisp resolute Dark Knight mouth line
        mouth_carve = sd_round_box(qh, (0.0, mouth_y, 0.226), (0.032, 0.0035, 0.015), 0.003)
    skin_final = smax(skin_jaw, -mouth_carve, 0.004)

    cowl_cut = smax(cowl, -cutout_box, 0.008)
    head_d = np.minimum(cowl_cut, skin_final)

    # Razor-Sharp Sleek Glowing Bat-Eyes (tapered angular lenses!)
    eye_p = qs.copy()
    eye_p[..., 0] -= 0.072
    eye_p[..., 1] -= 0.008
    eye_p[..., 2] -= 0.178
    eye_p = rot_y(eye_p, -0.36)

    if pose.eye_mode in ("blink", "sleep"):
        eye_d = sd_round_box(rot_z(eye_p, -0.26), (0.0, -0.004, 0.0), (0.042, 0.004, 0.012), 0.003)
    elif pose.eye_mode == "happy":
        ey_curve = eye_p[..., 1] + 0.002 + 2.8 * (eye_p[..., 0] ** 2)
        eye_d = np.sqrt(
            np.maximum(0.0, np.abs(eye_p[..., 0]) - 0.036) ** 2
            + ey_curve * ey_curve
            + eye_p[..., 2] ** 2
        ) - 0.009
    elif pose.eye_mode == "surprised":
        eye_d = sd_ellipsoid(eye_p, (0.0, 0.002, 0.004), (0.036, 0.024, 0.016))
    else:
        shift_x = 0.010 if pose.eye_mode == "glance" else 0.0
        ep = rot_z(eye_p, -0.28)
        # Taper lens height smoothly from sharp inner point to sleek outer wing!
        taper_h = np.clip(0.006 + 0.18 * (ep[..., 0] + 0.042), 0.004, 0.014)
        eye_d = np.maximum(
            np.abs(ep[..., 0] - shift_x) - 0.042,
            np.maximum(np.abs(ep[..., 1]) - taper_h, np.abs(ep[..., 2]) - 0.012),
        ) - 0.002

    head_d = np.minimum(head_d, eye_d)

    if not with_mat:
        return head_d, None

    mat = np.full(head_d.shape, MAT_COWL, dtype=np.int16)
    mat = np.where(skin_final <= cowl_cut + 0.002, np.int16(MAT_SKIN), mat)
    if pose.eye_mode not in ("blink", "sleep"):
        mat = np.where(eye_d <= np.minimum(cowl_cut, skin_final) + 0.003, np.int16(MAT_EYE), mat)
    else:
        mat = np.where(eye_d <= np.minimum(cowl_cut, skin_final) + 0.003, np.int16(MAT_ARMOR_DARK), mat)
    return head_d, mat


def _eval_arms_sdf(
    q: np.ndarray,
    pose: Pose3D,
    torso_y: float,
    with_mat: bool,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Athletic bent arms in ready heroic stance, armored gauntlets, and swept blades."""

    def build_arm(side: int, pitch: float, out_angle: float, hold_bat: bool):
        sh = np.array([side * 0.305, torso_y + 0.130, -0.01], dtype=np.float32)
        pa = q - sh
        # Positive pitch swings arms forward/up; positive out_angle spreads arms heroically outward
        pa = rot_x(pa, pitch)
        pa = rot_z(pa, -side * out_angle)

        # Natural heroic athletic elbow bend (never straight hanging tubes!)
        elbow = (side * 0.055, -0.175, -0.030)
        wrist = (side * 0.035, -0.345, 0.105)

        bicep = sd_capsule(pa, (0.0, 0.0, 0.0), elbow, 0.068, 0.056)
        gauntlet = sd_capsule(pa, elbow, wrist, 0.060, 0.050)
        fist = sd_ellipsoid(pa, (wrist[0], wrist[1] - 0.028, wrist[2] + 0.032), (0.052, 0.050, 0.056))

        # 3 Sleek Swept-Back Gauntlet Fin Blades
        fin_d = np.full(bicep.shape, 99.0, dtype=np.float32)
        for idx, t in enumerate((0.26, 0.54, 0.80)):
            fx = elbow[0] + (wrist[0] - elbow[0]) * t + side * 0.056
            fy = elbow[1] + (wrist[1] - elbow[1]) * t + 0.005
            fz = elbow[2] + (wrist[2] - elbow[2]) * t - 0.022
            fp = pa - np.array([fx, fy, fz], dtype=np.float32)
            fp = rot_z(fp, side * 0.45)
            fp = rot_y(fp, -side * 0.30)
            one_fin = sd_round_box(fp, (0.0, 0.0, 0.0), (0.030, 0.009, 0.015), 0.003)
            fin_d = np.minimum(fin_d, one_fin)

        arm_all = smin(bicep, gauntlet, 0.018)
        arm_all = smin(arm_all, fist, 0.014)
        arm_all = np.minimum(arm_all, fin_d)

        bat_d = None
        if hold_bat:
            bp = pa - np.array([wrist[0] + side * 0.03, wrist[1] - 0.01, wrist[2] + 0.09], dtype=np.float32)
            bp = rot_y(bp, 0.45)
            b2 = sd_bat_2d(bp[..., 0], bp[..., 1], 0.19, 0.082)
            bat_d = np.maximum(b2, np.abs(bp[..., 2]) - 0.012)
            arm_all = np.minimum(arm_all, bat_d)

        if not with_mat:
            return arm_all, None

        m = np.full(arm_all.shape, MAT_ARMOR, dtype=np.int16)
        m = np.where(np.minimum(gauntlet, fist) <= bicep + 0.004, np.int16(MAT_COWL), m)
        m = np.where(fin_d <= gauntlet + 0.004, np.int16(MAT_FIN), m)
        if bat_d is not None:
            m = np.where(bat_d <= arm_all + 0.004, np.int16(MAT_BATARANG), m)
        return arm_all, m

    ld, lm = build_arm(-1, pose.l_arm_pitch, pose.l_arm_out, False)
    rd, rm = build_arm(1, pose.r_arm_pitch, pose.r_arm_out, pose.holding_batarang)
    d = np.minimum(ld, rd)
    if not with_mat:
        return d, None
    return d, np.where(ld <= rd, lm, rm)


def _eval_legs_sdf(
    q: np.ndarray,
    pose: Pose3D,
    torso_y: float,
    crouch_y: float,
    with_mat: bool,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Athletic power-stance legs, angular knee armor, and sleek sculpted combat boots."""

    def build_leg(side: int, swing: float, lift: float):
        # Heroic commanding wide power stance (feet angled outward, grounded!)
        hip = np.array([side * 0.118, torso_y - 0.28, 0.0], dtype=np.float32)
        pl = q - hip
        pl = rot_x(pl, -swing)
        pl = rot_z(pl, -side * 0.11)

        knee_x = side * 0.032
        knee_y = -0.215 + lift * 0.5 + crouch_y * 0.35
        knee_z = 0.045 + crouch_y * 0.72
        ankle_x = side * 0.048
        ankle_y = -0.455 + lift + crouch_y * 0.68
        ankle_z = -0.015 + crouch_y * 0.16

        thigh = sd_capsule(pl, (0.0, 0.0, 0.0), (knee_x, knee_y, knee_z), 0.086, 0.068)
        # Sharp armored knee guard
        knee_pad = sd_ellipsoid(pl, (knee_x, knee_y + 0.01, knee_z + 0.052), (0.048, 0.052, 0.036))
        shin = sd_capsule(pl, (knee_x, knee_y, knee_z), (ankle_x, ankle_y, ankle_z), 0.066, 0.056)
        # Sleek sculpted tactical boot (tapered heel + angled armored toe, NOT a brick!)
        boot_heel = sd_ellipsoid(pl, (ankle_x, ankle_y - 0.032, ankle_z + 0.012), (0.054, 0.044, 0.068))
        boot_toe = sd_ellipsoid(pl, (ankle_x + side * 0.010, ankle_y - 0.044, ankle_z + 0.095), (0.050, 0.034, 0.072))
        boot = smin(boot_heel, boot_toe, 0.025)
        # Flat sole cut cleanly at bottom
        boot = smax(boot, (ankle_y - 0.074) - pl[..., 1], 0.008)

        boot_all = smin(shin, boot, 0.020)
        boot_all = smin(boot_all, knee_pad, 0.016)
        leg_all = smin(thigh, boot_all, 0.020)

        if not with_mat:
            return leg_all, None
        m = np.where(boot_all <= thigh + 0.004, np.int16(MAT_COWL), np.int16(MAT_ARMOR))
        return leg_all, m

    ld, lm = build_leg(-1, pose.l_leg_swing, pose.l_leg_lift)
    rd, rm = build_leg(1, pose.r_leg_swing, pose.r_leg_lift)
    d = np.minimum(ld, rd)
    if not with_mat:
        return d, None
    return d, np.where(ld <= rd, lm, rm)


def eval_belt_sdf(
    p_world: np.ndarray,
    pose: Pose3D,
    with_mat: bool = False,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Sleek brushed-bronze tactical utility belt with low-profile beveled capsules."""
    if pose.sleeping:
        inf = np.full(p_world.shape[:-1], 99.0, dtype=np.float32)
        return inf, (np.zeros(inf.shape, dtype=np.int16) if with_mat else None)

    q = _transform_to_rig(p_world, pose)
    crouch_y = pose.crouch * 0.16
    by = -0.175 - crouch_y

    band = sd_ellipsoid(q, (0.0, by, 0.0), (0.205, 0.044, 0.162))
    band = np.maximum(band, np.abs(q[..., 1] - by) - 0.030)

    # Angular tactical center buckle
    buckle = sd_round_box(q, (0.0, by, 0.162), (0.046, 0.030, 0.020), 0.008)
    buckle_inlay = sd_round_box(q, (0.0, by, 0.178), (0.026, 0.013, 0.008), 0.003)

    qs = q.copy()
    qs[..., 0] = np.abs(q[..., 0])
    pouch1 = sd_round_box(
        rot_y(qs - np.array([0.098, by, 0.146], dtype=np.float32), -0.45),
        (0.0, 0.0, 0.0),
        (0.024, 0.028, 0.020),
        0.007,
    )
    pouch2 = sd_round_box(
        rot_y(qs - np.array([0.168, by, 0.092], dtype=np.float32), -0.95),
        (0.0, 0.0, 0.0),
        (0.024, 0.028, 0.020),
        0.007,
    )
    pouch3 = sd_round_box(
        rot_y(qs - np.array([0.202, by, 0.008], dtype=np.float32), -1.45),
        (0.0, 0.0, 0.0),
        (0.022, 0.026, 0.018),
        0.007,
    )

    d = np.minimum(band, buckle)
    d = np.minimum(d, pouch1)
    d = np.minimum(d, pouch2)
    d = np.minimum(d, pouch3)
    d = np.minimum(d, buckle_inlay)

    if not with_mat:
        return d, None
    mat = np.full(d.shape, MAT_BELT_GOLD, dtype=np.int16)
    mat = np.where(buckle_inlay <= buckle + 0.002, np.int16(MAT_BELT_DARK), mat)
    return d, mat


def eval_cape_sdf(
    p_world: np.ndarray,
    pose: Pose3D,
    variant: str = "classic",
    with_mat: bool = False,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Majestic, wide gothic Dark Knight cape with dramatic draped shoulder mantle & bat-wing scallops."""
    q = _transform_to_rig(p_world, pose)
    crouch_y = pose.crouch * 0.16

    if pose.sleeping:
        # Iconic gothic gargoyle cloak sweeping smoothly around crouched hero
        qs = q.copy()
        qs[..., 1] += 0.30
        t = np.clip((0.24 - qs[..., 1]) / 0.64, 0.0, 1.0)
        pleat = 0.028 * np.sin(qs[..., 0] * 17.0) * t
        cloak_r_x = 0.28 + 0.28 * t + pleat
        cloak_r_z = 0.24 + 0.22 * t + pleat
        rx = qs[..., 0] / cloak_r_x
        rz = (qs[..., 2] + 0.02) / cloak_r_z
        d_shell = (np.sqrt(rx * rx + rz * rz) - 1.0) * 0.32
        scallop = 0.042 * np.abs(np.sin(qs[..., 0] * 10.5))
        d_top = qs[..., 1] - (0.20 - 0.16 * np.maximum(0.0, qs[..., 2]))
        d_bot = (-0.42 + scallop) - qs[..., 1]
        d = np.maximum(d_shell, np.maximum(d_top, d_bot))
        collar = sd_ellipsoid(qs, (0.0, 0.16, -0.02), (0.31, 0.09, 0.27))
        d = smin(d, collar, 0.04)
        if not with_mat:
            return d, None
        mat = np.where(collar <= d_shell + 0.01, np.int16(MAT_CAPE_INNER), np.int16(MAT_CAPE_OUTER))
        return d, mat

    len_map = {"short": 0.72, "classic": 0.98, "long": 1.12}
    width_map = {"short": 0.56, "classic": 0.72, "long": 0.84}
    cape_len = len_map.get(variant, 0.98)
    max_half_w = width_map.get(variant, 0.72)

    top_y = 0.255 - crouch_y
    bot_y = top_y - cape_len + pose.cape_lift * 0.22

    t = np.clip((top_y - q[..., 1]) / max(0.25, top_y - bot_y), 0.0, 1.0)

    # Sweeping dramatic S-curve wind billow & deep gothic vertical cloth ridges
    billow = pose.cape_billow
    fold_wave = (
        0.056 * np.sin(q[..., 0] * 11.5 + pose.cape_wave) * (0.22 + 0.78 * t)
        + 0.026 * np.cos(q[..., 0] * 21.0 - pose.cape_wave * 1.3) * t
    )
    shoulder_wrap = 0.22 * (q[..., 0] ** 2) / (0.18 + 0.50 * t)
    z_surface = -0.145 - billow * (t ** 1.30) - 0.10 * t + shoulder_wrap + fold_wave

    thickness = 0.032 + 0.010 * (1.0 - t)
    # Apply Lipschitz factor (~1.55) so folded cloth rays never overshoot thin pleats
    d_sheet = (np.abs(q[..., 2] - z_surface) - thickness) * 0.64

    # Wide dramatic bat-wing flare sweeping gracefully outward
    half_w = 0.30 + (max_half_w - 0.30) * (t ** 0.78) + 0.12 * billow * t
    d_width = (np.abs(q[..., 0]) - half_w) * 0.75

    # Sharp gothic bat-wing crescent scallops along bottom hem!
    scallop_arch = 0.085 * np.abs(np.sin((q[..., 0] / np.maximum(half_w, 0.1)) * math.pi * 2.5))
    d_bot = ((bot_y + scallop_arch) - q[..., 1]) * 0.72
    d_top = q[..., 1] - (top_y + 0.04)

    d_cape = np.maximum(d_sheet, np.maximum(d_width, np.maximum(d_bot, d_top)))

    # Dramatic draped Dark Knight shoulder mantle framing the cowl & collarbone
    mantle = sd_ellipsoid(q, (0.0, top_y - 0.015, -0.025), (0.355, 0.092, 0.230))
    # Deep V-cutout in front so the raised sculpted Bat chest crest commands center stage
    v_cut = sd_ellipsoid(q, (0.0, top_y - 0.045, 0.185), (0.175, 0.145, 0.175))
    mantle = smax(mantle, -v_cut, 0.022)

    qs = q.copy()
    qs[..., 0] = np.abs(q[..., 0])
    clasp = sd_round_box(qs, (0.178, top_y - 0.010, 0.148), (0.020, 0.014, 0.014), 0.006)

    d = smin(d_cape, mantle, 0.028)
    d = np.minimum(d, clasp)

    if not with_mat:
        return d, None

    is_inner = (q[..., 2] > z_surface) & (d_cape < mantle)
    mat = np.where(is_inner, np.int16(MAT_CAPE_INNER), np.int16(MAT_CAPE_OUTER))
    mat = np.where(clasp <= d + 0.004, np.int16(MAT_CAPE_CLASP), mat)
    return d, mat


def eval_teddy_sdf(
    p_world: np.ndarray,
    pose: Pose3D,
    with_mat: bool = False,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """Sculpted 3D mini Bat-Teddy sidekick perched beside the Dark Knight."""
    q = p_world.copy()
    crouch_y = pose.crouch * 0.16
    if pose.sleeping:
        base = np.array([0.44 + pose.body_dx, -0.50 + pose.body_dy, 0.16], dtype=np.float32)
    else:
        base = np.array([-0.50 + pose.body_dx, -0.50 + pose.body_dy - crouch_y * 0.3, 0.14], dtype=np.float32)

    pt = q - base
    pt = rot_y(pt, -0.32)

    torso = sd_ellipsoid(pt, (0.0, -0.05, 0.0), (0.110, 0.120, 0.100))
    belly = sd_ellipsoid(pt, (0.0, -0.06, 0.062), (0.068, 0.078, 0.058))
    head = sd_ellipsoid(pt, (0.0, 0.115, 0.01), (0.118, 0.105, 0.108))
    ps = pt.copy()
    ps[..., 0] = np.abs(pt[..., 0])
    ear = sd_sphere(ps, (0.090, 0.20, -0.01), 0.042)
    paw = sd_sphere(ps, (0.100, -0.04, 0.058), 0.040)
    foot = sd_ellipsoid(ps, (0.064, -0.150, 0.058), (0.044, 0.040, 0.054))
    snout = sd_ellipsoid(pt, (0.0, 0.088, 0.100), (0.052, 0.038, 0.040))
    nose = sd_sphere(pt, (0.0, 0.104, 0.136), 0.015)

    mask = sd_round_box(pt, (0.0, 0.140, 0.072), (0.100, 0.034, 0.060), 0.016)
    mask = np.maximum(mask, head - 0.012)
    eye = sd_sphere(ps, (0.042, 0.142, 0.112), 0.015)
    mini_cape = sd_round_box(
        rot_x(pt - np.array([0.0, -0.05, -0.100], dtype=np.float32), -0.20),
        (0.0, 0.0, 0.0),
        (0.110, 0.110, 0.016),
        0.008,
    )

    fur = smin(torso, head, 0.028)
    fur = smin(fur, ear, 0.014)
    fur = smin(fur, paw, 0.014)
    fur = smin(fur, foot, 0.014)
    d = np.minimum(fur, belly)
    d = np.minimum(d, snout)
    d = np.minimum(d, nose)
    d = np.minimum(d, mask)
    d = np.minimum(d, eye)
    d = np.minimum(d, mini_cape)

    if not with_mat:
        return d, None
    mat = np.full(d.shape, MAT_TEDDY_FUR, dtype=np.int16)
    mat = np.where(np.minimum(belly, snout) <= fur + 0.002, np.int16(MAT_TEDDY_MUZZLE), mat)
    mat = np.where(np.minimum(mask, np.minimum(mini_cape, nose)) <= d + 0.004, np.int16(MAT_TEDDY_MASK), mat)
    mat = np.where(eye <= d + 0.004, np.int16(MAT_EYE), mat)
    return d, mat


def eval_batarang_3d_sdf(p_world: np.ndarray, angle_z: float) -> Tuple[np.ndarray, np.ndarray]:
    """Razor-chamfered metallic 3D spinning Batarang."""
    q = rot_x(p_world, 0.34)
    q = rot_z(q, angle_z)
    b2 = sd_bat_2d(q[..., 0], q[..., 1], 0.74, 0.34)
    chamfer = np.abs(q[..., 2]) - np.maximum(0.014, 0.072 + b2 * 0.26)
    d = np.maximum(b2, chamfer)
    mat = np.where(b2 > -0.050, np.int16(MAT_BELT_GOLD), np.int16(MAT_COWL))
    return d, mat


# ---------------------------------------------------------------------------
# Fast Vectorized Sphere-Tracing Raymarcher -> Deferred G-Buffer
# ---------------------------------------------------------------------------

def raymarch_gbuffer(
    res: int,
    sdf_fn: Callable[[np.ndarray, bool], Tuple[np.ndarray, Optional[np.ndarray]]],
    cam_pos: Vec3 = (0.0, 0.04, 2.85),
    cam_target: Vec3 = (0.0, -0.02, 0.0),
    fov_scale: float = 0.84,
    max_steps: int = 54,
    bbox_radius: float = 1.32,
    bbox_center: Vec3 = (0.0, -0.02, 0.0),
) -> GBuffer:
    lin = np.linspace(-1.0, 1.0, res, dtype=np.float32)
    u, v = np.meshgrid(lin, -lin)

    ro = np.array(cam_pos, dtype=np.float32)
    ta = np.array(cam_target, dtype=np.float32)
    ww = ta - ro
    ww /= np.linalg.norm(ww) + 1e-8
    uu = np.cross(ww, np.array([0.0, 1.0, 0.0], dtype=np.float32))
    uu /= np.linalg.norm(uu) + 1e-8
    vv = np.cross(uu, ww)

    rd = (
        u[..., None] * fov_scale * uu[None, None, :]
        + v[..., None] * fov_scale * vv[None, None, :]
        + ww[None, None, :] * 1.85
    )
    rd /= np.linalg.norm(rd, axis=-1, keepdims=True) + 1e-8

    bc = np.array(bbox_center, dtype=np.float32)
    oc = ro - bc
    b_term = np.sum(rd * oc[None, None, :], axis=-1)
    c_term = float(np.dot(oc, oc) - bbox_radius * bbox_radius)
    disc = b_term * b_term - c_term
    active_mask = disc > 0.0

    t_near = np.where(active_mask, np.maximum(0.2, -b_term - np.sqrt(np.maximum(disc, 0.0))), 0.0).astype(np.float32)
    t_far = np.where(active_mask, -b_term + np.sqrt(np.maximum(disc, 0.0)), 0.0).astype(np.float32)

    t = t_near.copy()
    hit = np.zeros((res, res), dtype=bool)

    ys, xs = np.nonzero(active_mask)
    if ys.size > 0:
        cur_t = t_near[ys, xs]
        cur_far = t_far[ys, xs]
        cur_rd = rd[ys, xs]
        alive = np.ones(ys.size, dtype=bool)
        hit_local = np.zeros(ys.size, dtype=bool)

        for _ in range(max_steps):
            idx = np.nonzero(alive)[0]
            if idx.size == 0:
                break
            pts = ro[None, :] + cur_rd[idx] * cur_t[idx, None]
            d, _ = sdf_fn(pts, False)

            just_hit = d < 0.0020
            if np.any(just_hit):
                h_idx = idx[just_hit]
                hit_local[h_idx] = True
                alive[h_idx] = False

            still = ~just_hit
            if np.any(still):
                s_idx = idx[still]
                cur_t[s_idx] += np.maximum(d[still] * 0.90, 0.0028)
                escaped = cur_t[s_idx] > cur_far[s_idx]
                if np.any(escaped):
                    alive[s_idx[escaped]] = False

        t[ys, xs] = cur_t
        hit[ys, xs] = hit_local

    pos = np.zeros((res, res, 3), dtype=np.float32)
    normal = np.zeros((res, res, 3), dtype=np.float32)
    mat = np.zeros((res, res), dtype=np.int16)
    ao = np.ones((res, res), dtype=np.float32)
    shadow = np.ones((res, res), dtype=np.float32)
    depth = np.where(hit, t, 999.0).astype(np.float32)

    hy, hx = np.nonzero(hit)
    if hy.size > 0:
        h_pos = ro[None, :] + rd[hy, hx] * t[hy, hx, None]
        pos[hy, hx] = h_pos
        _, h_mat = sdf_fn(h_pos, True)
        mat[hy, hx] = h_mat

        eps = 0.0030
        k1 = np.array([1.0, -1.0, -1.0], dtype=np.float32)
        k2 = np.array([-1.0, -1.0, 1.0], dtype=np.float32)
        k3 = np.array([-1.0, 1.0, -1.0], dtype=np.float32)
        k4 = np.array([1.0, 1.0, 1.0], dtype=np.float32)
        n = (
            k1 * sdf_fn(h_pos + k1 * eps, False)[0][:, None]
            + k2 * sdf_fn(h_pos + k2 * eps, False)[0][:, None]
            + k3 * sdf_fn(h_pos + k3 * eps, False)[0][:, None]
            + k4 * sdf_fn(h_pos + k4 * eps, False)[0][:, None]
        )
        n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-8
        normal[hy, hx] = n

        # Deep 4-tap AO for razor-sharp armor seams & cowl shadows
        occ = np.zeros(hy.size, dtype=np.float32)
        sca = 1.0
        for step_dist in (0.022, 0.058, 0.115, 0.20):
            d_ao, _ = sdf_fn(h_pos + n * step_dist, False)
            occ += np.maximum(0.0, step_dist - d_ao) * sca
            sca *= 0.65
        ao[hy, hx] = np.clip(1.0 - 2.6 * occ, 0.18, 1.0)

        # Crisp dramatic key-light soft shadows
        key_dir = _norm3((0.58, 0.72, 0.40))
        sh = np.ones(hy.size, dtype=np.float32)
        st = np.full(hy.size, 0.022, dtype=np.float32)
        for _ in range(15):
            d_sh, _ = sdf_fn(h_pos + key_dir[None, :] * st[:, None], False)
            sh = np.minimum(sh, np.clip(8.5 * d_sh / st, 0.0, 1.0))
            st += np.clip(d_sh, 0.018, 0.13)
        shadow[hy, hx] = np.clip(0.24 + 0.76 * sh, 0.24, 1.0)

    return GBuffer(
        hit=hit,
        depth=depth,
        pos=pos,
        normal=normal,
        mat=mat,
        ao=ao,
        shadow=shadow,
        coverage=hit.astype(np.float32),
    )


# ---------------------------------------------------------------------------
# Cinematic High-Contrast Gotham PBR Material Palettes
# ---------------------------------------------------------------------------

SUIT_PBR_PALETTES: Dict[str, Dict[int, Tuple[Vec3, float, float]]] = {
    "classic": {
        MAT_COWL: ((0.032, 0.038, 0.056), 0.22, 0.36),        # Deep obsidian carbon kevlar
        MAT_ARMOR: ((0.18, 0.20, 0.26), 0.32, 0.38),          # Sleek dark gunmetal titanium
        MAT_ARMOR_DARK: ((0.06, 0.07, 0.10), 0.42, 0.24),
        MAT_SKIN: ((0.82, 0.60, 0.48), 0.58, 0.0),
        MAT_EYE: ((0.88, 0.97, 1.0), 0.08, 0.0),              # Intense white-ice Bat-lenses
        MAT_EMBLEM_TRIM: ((0.86, 0.64, 0.16), 0.20, 0.85),    # Subtle metallic gold crest trim
        MAT_EMBLEM_BAT: ((0.025, 0.030, 0.045), 0.16, 0.60),  # Glossy obsidian raised Bat crest
        MAT_BELT_GOLD: ((0.82, 0.60, 0.16), 0.22, 0.88),      # Brushed tactical bronze-gold
        MAT_BELT_DARK: ((0.05, 0.06, 0.09), 0.26, 0.65),
        MAT_FIN: ((0.14, 0.17, 0.24), 0.16, 0.88),
        MAT_BATARANG: ((0.84, 0.66, 0.20), 0.16, 0.92),
    },
    "blue_gray": {
        MAT_COWL: ((0.06, 0.14, 0.36), 0.24, 0.32),
        MAT_ARMOR: ((0.30, 0.35, 0.44), 0.34, 0.30),
        MAT_ARMOR_DARK: ((0.09, 0.15, 0.30), 0.42, 0.22),
        MAT_SKIN: ((0.82, 0.60, 0.48), 0.58, 0.0),
        MAT_EYE: ((0.92, 0.98, 1.0), 0.08, 0.0),
        MAT_EMBLEM_TRIM: ((0.94, 0.72, 0.16), 0.18, 0.85),
        MAT_EMBLEM_BAT: ((0.04, 0.07, 0.18), 0.18, 0.55),
        MAT_BELT_GOLD: ((0.90, 0.68, 0.18), 0.20, 0.88),
        MAT_BELT_DARK: ((0.06, 0.10, 0.22), 0.28, 0.60),
        MAT_FIN: ((0.16, 0.28, 0.56), 0.16, 0.86),
        MAT_BATARANG: ((0.88, 0.72, 0.22), 0.16, 0.92),
    },
    "stealth": {
        MAT_COWL: ((0.024, 0.028, 0.040), 0.18, 0.46),
        MAT_ARMOR: ((0.085, 0.098, 0.130), 0.26, 0.48),
        MAT_ARMOR_DARK: ((0.040, 0.046, 0.065), 0.38, 0.30),
        MAT_SKIN: ((0.78, 0.58, 0.47), 0.58, 0.0),
        MAT_EYE: ((0.56, 0.92, 1.0), 0.08, 0.0),              # Electric cyan tactical HUD eyes
        MAT_EMBLEM_TRIM: ((0.22, 0.28, 0.40), 0.18, 0.85),
        MAT_EMBLEM_BAT: ((0.02, 0.024, 0.036), 0.14, 0.70),
        MAT_BELT_GOLD: ((0.56, 0.44, 0.18), 0.22, 0.86),
        MAT_BELT_DARK: ((0.04, 0.05, 0.07), 0.24, 0.70),
        MAT_FIN: ((0.22, 0.26, 0.36), 0.14, 0.92),
        MAT_BATARANG: ((0.58, 0.68, 0.84), 0.14, 0.94),
    },
}

CAPE_PBR_COLORS: Dict[str, Dict[int, Tuple[Vec3, float, float]]] = {
    "midnight": {
        MAT_CAPE_OUTER: ((0.035, 0.042, 0.072), 0.48, 0.18),
        MAT_CAPE_INNER: ((0.065, 0.080, 0.135), 0.58, 0.10),
        MAT_CAPE_CLASP: ((0.78, 0.62, 0.22), 0.18, 0.88),
    },
    "royal_blue": {
        MAT_CAPE_OUTER: ((0.055, 0.135, 0.36), 0.46, 0.18),
        MAT_CAPE_INNER: ((0.10, 0.22, 0.52), 0.56, 0.10),
        MAT_CAPE_CLASP: ((0.88, 0.68, 0.22), 0.18, 0.88),
    },
    "crimson": {
        MAT_CAPE_OUTER: ((0.36, 0.045, 0.085), 0.46, 0.16),
        MAT_CAPE_INNER: ((0.54, 0.095, 0.155), 0.56, 0.08),
        MAT_CAPE_CLASP: ((0.88, 0.68, 0.22), 0.18, 0.88),
    },
    "charcoal": {
        MAT_CAPE_OUTER: ((0.12, 0.135, 0.175), 0.48, 0.20),
        MAT_CAPE_INNER: ((0.19, 0.215, 0.270), 0.58, 0.12),
        MAT_CAPE_CLASP: ((0.64, 0.68, 0.78), 0.18, 0.88),
    },
}

TEDDY_PBR: Dict[int, Tuple[Vec3, float, float]] = {
    MAT_TEDDY_FUR: ((0.46, 0.26, 0.14), 0.82, 0.0),
    MAT_TEDDY_MUZZLE: ((0.70, 0.50, 0.34), 0.78, 0.0),
    MAT_TEDDY_MASK: ((0.04, 0.05, 0.08), 0.32, 0.28),
    MAT_EYE: ((0.92, 0.98, 1.0), 0.08, 0.0),
}


def shade_gbuffer(
    gb: GBuffer,
    material_table: Dict[int, Tuple[Vec3, float, float]],
    cam_pos: Vec3 = (0.0, 0.04, 2.85),
    mask_override: Optional[np.ndarray] = None,
) -> Image.Image:
    """Shade G-buffer with dramatic cinematic Gotham 3-point lighting (cool moonlight + warm amber rim)."""
    h, w = gb.hit.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    valid = gb.hit if mask_override is None else (gb.hit & mask_override)
    hy, hx = np.nonzero(valid)
    if hy.size == 0:
        return Image.fromarray(rgba, mode="RGBA")

    pos = gb.pos[hy, hx]
    n = gb.normal[hy, hx]
    ao = gb.ao[hy, hx][:, None]
    sh = gb.shadow[hy, hx][:, None]
    mats = gb.mat[hy, hx]

    albedo = np.full((hy.size, 3), 0.15, dtype=np.float32)
    rough = np.full((hy.size, 1), 0.38, dtype=np.float32)
    metal = np.full((hy.size, 1), 0.25, dtype=np.float32)

    for mat_id, (col, r_val, m_val) in material_table.items():
        m_mask = mats == mat_id
        if np.any(m_mask):
            albedo[m_mask] = col
            rough[m_mask] = r_val
            metal[m_mask] = m_val

    ro = np.array(cam_pos, dtype=np.float32)
    v_dir = ro[None, :] - pos
    v_dir /= np.linalg.norm(v_dir, axis=-1, keepdims=True) + 1e-8
    ndotv = np.maximum(0.0, np.sum(n * v_dir, axis=-1, keepdims=True))

    # 1. Crisp Heroic Key Light (high front-right)
    l_key = _norm3((0.58, 0.72, 0.40))
    ndotl_key = np.maximum(0.0, np.sum(n * l_key[None, :], axis=-1, keepdims=True))
    h_key = l_key[None, :] + v_dir
    h_key /= np.linalg.norm(h_key, axis=-1, keepdims=True) + 1e-8
    ndoth_key = np.maximum(0.0, np.sum(n * h_key, axis=-1, keepdims=True))
    shininess = np.clip(2.0 / (rough * rough + 0.015) - 2.0, 10.0, 128.0)
    spec_key = (ndoth_key ** shininess) * (0.35 + 0.65 * (1.0 - rough))

    # 2. Iconic Gotham Cool Moonlight Rim Light (high back-left -> sharp luminous silver-blue edge!)
    l_rim = _norm3((-0.82, 0.48, -0.35))
    ndotl_rim = np.maximum(0.0, np.sum(n * l_rim[None, :], axis=-1, keepdims=True))
    fresnel = (1.0 - ndotv) ** 2.35

    # 3. Subtle Warm Gotham Streetlamp Counter-Rim (low right -> cinematic blue/amber contrast!)
    l_warm = _norm3((0.72, -0.38, -0.45))
    ndotl_warm = np.maximum(0.0, np.sum(n * l_warm[None, :], axis=-1, keepdims=True))

    # 4. Soft Front Fill
    l_fill = _norm3((-0.25, -0.15, 0.94))
    ndotl_fill = np.maximum(0.0, np.sum(n * l_fill[None, :], axis=-1, keepdims=True))

    key_color = np.array([1.35, 1.32, 1.28], dtype=np.float32)
    moon_rim_color = np.array([0.48, 0.78, 1.38], dtype=np.float32)
    warm_rim_color = np.array([0.95, 0.62, 0.26], dtype=np.float32)
    fill_color = np.array([0.24, 0.30, 0.44], dtype=np.float32)
    hemi_sky = np.array([0.16, 0.22, 0.36], dtype=np.float32)
    hemi_gnd = np.array([0.09, 0.08, 0.11], dtype=np.float32)

    hemi = hemi_gnd * (0.5 - 0.5 * n[:, 1:2]) + hemi_sky * (0.5 + 0.5 * n[:, 1:2])

    diff_albedo = albedo * (1.0 - metal * 0.72)
    spec_tint = (1.0 - metal) * np.array([0.92, 0.96, 1.0], dtype=np.float32) + metal * albedo * 1.55

    color = (
        diff_albedo * (hemi * ao * 0.90 + key_color * ndotl_key * sh * 1.05 + fill_color * ndotl_fill * ao * 0.45)
        + spec_tint * (spec_key * sh * key_color * 0.92)
        + moon_rim_color * (fresnel * (0.38 + 1.25 * ndotl_rim) * (0.45 + 0.55 * (1.0 - rough)) * ao)
        + warm_rim_color * (fresnel * (0.28 * ndotl_warm) * (0.40 + 0.60 * (1.0 - rough)) * ao)
    )

    # Intense self-illuminated Bat-eyes
    is_eye = mats == MAT_EYE
    if np.any(is_eye):
        color[is_eye] = albedo[is_eye] * 1.95

    # Cinematic ACES-inspired filmic curve (deep dramatic blacks + bright specular pops)
    a, b, c, d_c, e = 2.51, 0.03, 2.43, 0.59, 0.14
    color = np.clip((color * (a * color + b)) / (color * (c * color + d_c) + e), 0.0, 1.0)
    color = color ** (1.0 / 2.15)

    rgba[hy, hx, :3] = np.clip(color * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgba[hy, hx, 3] = 255
    return Image.fromarray(rgba, mode="RGBA")
