"""Generate 3D Stylized Miniature Dark Knight layered PNG sprite sheets and manifest.json.

Uses deferred G-buffer 3D SDF raymarching (`tools/render_3d.py`) so each pose is
raymarched once and shaded across all suit palettes and cape colors with true
3D depth-accurate occlusion between body, cape, utility belt, and Bat-Teddy.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Dict

import numpy as np
from PIL import Image, ImageDraw

from render_3d import (
    CAPE_PBR_COLORS,
    SUIT_PBR_PALETTES,
    TEDDY_PBR,
    Pose3D,
    eval_batarang_3d_sdf,
    eval_belt_sdf,
    eval_body_sdf,
    eval_cape_sdf,
    eval_teddy_sdf,
    raymarch_gbuffer,
    shade_gbuffer,
)

BASE_DIR = Path(__file__).resolve().parent.parent
SPRITES_DIR = BASE_DIR / "assets" / "sprites"

LOGICAL_CELL = 128
PIXEL_SCALE = 2
CELL_PX = LOGICAL_CELL * PIXEL_SCALE  # 256x256 Retina-ready PNG cells
RENDER_RES = 320                      # Supersampled raymarch resolution -> LANCZOS downsample

STATES: Dict[str, Dict[str, object]] = {
    "launch": {"row": 0, "frames": 6, "fps": 12, "loop": False},
    "idle": {"row": 1, "frames": 6, "fps": 6, "loop": True},
    "walk": {"row": 2, "frames": 6, "fps": 10, "loop": True},
    "run": {"row": 3, "frames": 6, "fps": 14, "loop": True},
    "jump": {"row": 4, "frames": 6, "fps": 12, "loop": False},
    "sleep": {"row": 5, "frames": 4, "fps": 3, "loop": True},
    "drag": {"row": 6, "frames": 4, "fps": 10, "loop": True},
    "happy": {"row": 7, "frames": 5, "fps": 10, "loop": False},
    "surprised": {"row": 8, "frames": 4, "fps": 10, "loop": False},
    "batarang": {"row": 9, "frames": 6, "fps": 12, "loop": False},
    "paused": {"row": 10, "frames": 2, "fps": 2, "loop": True},
}

MAX_FRAMES = max(int(meta["frames"]) for meta in STATES.values())
NUM_ROWS = len(STATES)

CAPE_VARIANTS = ("classic", "long", "short")


def build_pose_3d(state: str, frame: int) -> Pose3D:
    """Return dynamic 3D Dark Knight pose parameters for a given state and frame."""
    if state == "launch":
        # Drops from sky into iconic 3-point Dark Knight superhero landing, rises heroically
        dy = [0.22, 0.08, -0.08, -0.06, -0.02, 0.0][frame]
        crouch = [0.15, 0.40, 0.92, 0.85, 0.35, 0.0][frame]
        return Pose3D(
            yaw=0.22,
            pitch=[0.18, 0.24, 0.32, 0.28, 0.12, 0.0][frame],
            body_dy=dy,
            head_pitch=[-0.12, -0.18, -0.25, -0.18, -0.05, 0.0][frame],
            crouch=crouch,
            l_arm_pitch=[1.15, 0.95, -0.45, -0.40, 0.10, 0.08][frame],
            r_arm_pitch=[1.15, 0.95, 0.65, 0.55, 0.15, 0.08][frame],
            l_arm_out=[0.55, 0.45, 0.45, 0.42, 0.20, 0.14][frame],
            r_arm_out=[0.55, 0.45, 0.35, 0.32, 0.20, 0.14][frame],
            cape_billow=[0.48, 0.58, 0.46, 0.34, 0.22, 0.16][frame],
            cape_lift=[0.55, 0.45, 0.22, 0.12, 0.04, 0.0][frame],
            cape_wave=frame * 0.7,
            eye_mode="fierce",
            mouth_mode="stern",
            fx_mode="dust" if frame in (2, 3) else "none",
            fx_phase=frame - 2,
        )

    if state == "idle":
        bob = [0.0, 0.012, 0.020, 0.012, 0.0, -0.008][frame]
        eye = ["fierce", "fierce", "fierce", "blink", "glance", "fierce"][frame]
        head_yaw = [-0.06, -0.02, 0.04, -0.02, -0.14, -0.08][frame]
        return Pose3D(
            yaw=0.26,
            body_dy=bob,
            head_yaw=head_yaw,
            l_arm_pitch=0.14,
            r_arm_pitch=0.24,
            l_arm_out=0.22,
            r_arm_out=0.20,
            cape_billow=0.24 + 0.05 * math.sin(frame / 6.0 * math.tau),
            cape_wave=frame / 6.0 * math.tau,
            eye_mode=eye,
            mouth_mode="stern",
        )

    if state == "walk":
        ph = frame / 6.0 * math.tau
        stride = math.sin(ph)
        bob = abs(math.cos(ph)) * 0.032
        return Pose3D(
            yaw=0.52,  # Strong 3/4 forward-right patrol profile
            pitch=0.08,
            body_dy=bob,
            head_yaw=-0.12,
            l_leg_swing=stride * 0.50,
            r_leg_swing=-stride * 0.50,
            l_leg_lift=max(0.0, stride) * 0.06,
            r_leg_lift=max(0.0, -stride) * 0.06,
            l_arm_pitch=-stride * 0.42 + 0.08,
            r_arm_pitch=stride * 0.42 + 0.08,
            l_arm_out=0.18,
            r_arm_out=0.18,
            cape_billow=0.26 + 0.06 * math.sin(ph + 0.5),
            cape_lift=0.06,
            cape_wave=ph,
            eye_mode="fierce",
            mouth_mode="stern",
        )

    if state == "run":
        ph = frame / 6.0 * math.tau
        stride = math.sin(ph)
        bob = abs(math.cos(ph)) * 0.055
        return Pose3D(
            yaw=0.62,
            pitch=0.24,  # Dramatic Dark Knight sprint lean
            body_dy=bob,
            head_yaw=-0.16,
            head_pitch=-0.14,
            l_leg_swing=stride * 0.78,
            r_leg_swing=-stride * 0.78,
            l_leg_lift=max(0.0, stride) * 0.11,
            r_leg_lift=max(0.0, -stride) * 0.11,
            l_arm_pitch=-stride * 0.75 + 0.16,
            r_arm_pitch=stride * 0.75 + 0.16,
            l_arm_out=0.24,
            r_arm_out=0.24,
            cape_billow=0.52 + 0.10 * math.sin(ph),
            cape_lift=0.24,
            cape_wave=ph * 1.4,
            eye_mode="fierce",
            mouth_mode="stern",
        )

    if state == "jump":
        # 0: crouch coil, 1: leap up, 2: apex, 3: descend, 4: superhero land, 5: rise
        dy = [-0.06, 0.14, 0.24, 0.12, -0.07, 0.0][frame]
        crouch = [0.65, 0.10, 0.18, 0.12, 0.85, 0.0][frame]
        return Pose3D(
            yaw=0.38,
            pitch=[0.22, -0.06, 0.04, 0.14, 0.28, 0.0][frame],
            body_dy=dy,
            crouch=crouch,
            l_leg_swing=[0.1, 0.45, 0.55, 0.25, 0.1, 0.0][frame],
            r_leg_swing=[-0.1, -0.35, -0.25, -0.15, -0.1, 0.0][frame],
            l_leg_lift=[0.0, 0.10, 0.14, 0.08, 0.0, 0.0][frame],
            r_leg_lift=[0.0, 0.06, 0.10, 0.04, 0.0, 0.0][frame],
            l_arm_pitch=[-0.30, 1.05, 1.25, 0.85, -0.40, 0.08][frame],
            r_arm_pitch=[-0.30, 1.05, 1.25, 0.85, 0.55, 0.08][frame],
            l_arm_out=[0.28, 0.45, 0.58, 0.42, 0.40, 0.16][frame],
            r_arm_out=[0.28, 0.45, 0.58, 0.42, 0.35, 0.16][frame],
            cape_billow=[0.16, 0.42, 0.58, 0.50, 0.36, 0.16][frame],
            cape_lift=[0.0, 0.30, 0.48, 0.38, 0.16, 0.0][frame],
            cape_wave=frame * 0.9,
            eye_mode="fierce",
            mouth_mode="stern",
            fx_mode="dust" if frame == 4 else "none",
            fx_phase=0,
        )

    if state == "sleep":
        breathe = [0.0, 0.010, 0.016, 0.008][frame]
        return Pose3D(
            yaw=0.14,
            body_dy=breathe,
            sleeping=True,
            eye_mode="sleep",
            mouth_mode="sleep",
            fx_mode="zzz",
            fx_phase=frame,
        )

    if state == "drag":
        wig = [-1.0, 1.0, -1.0, 1.0][frame]
        return Pose3D(
            yaw=0.06 + wig * 0.06,
            pitch=-0.08,
            body_dy=0.06,
            l_leg_swing=wig * 0.45,
            r_leg_swing=-wig * 0.45,
            l_leg_lift=0.06 + (0.04 if wig > 0 else 0.0),
            r_leg_lift=0.06 + (0.04 if wig < 0 else 0.0),
            l_arm_pitch=0.95 + wig * 0.12,
            r_arm_pitch=0.95 - wig * 0.12,
            l_arm_out=0.52,
            r_arm_out=0.52,
            cape_billow=0.22 + wig * 0.08,
            cape_lift=-0.12,
            cape_wave=frame * 1.4,
            eye_mode="surprised",
            mouth_mode="open",
            dragging=True,
        )

    if state == "happy":
        hop = [0.0, 0.08, 0.12, 0.05, 0.0][frame]
        return Pose3D(
            yaw=0.08,
            body_dy=hop,
            l_arm_pitch=[0.40, 1.05, 1.25, 0.85, 0.25][frame],
            r_arm_pitch=[0.40, 1.05, 1.25, 0.85, 0.25][frame],
            l_arm_out=[0.28, 0.45, 0.55, 0.40, 0.22][frame],
            r_arm_out=[0.28, 0.45, 0.55, 0.40, 0.22][frame],
            cape_billow=[0.18, 0.34, 0.42, 0.30, 0.18][frame],
            cape_lift=[0.04, 0.18, 0.25, 0.12, 0.0][frame],
            cape_wave=frame * 0.8,
            eye_mode="happy",
            mouth_mode="smile",
            fx_mode="hearts",
            fx_phase=frame,
        )

    if state == "surprised":
        hop = [0.09, 0.14, 0.05, 0.0][frame]
        return Pose3D(
            yaw=0.04,
            pitch=-0.10 if frame < 2 else 0.0,
            body_dy=hop,
            l_arm_pitch=[1.10, 1.25, 0.70, 0.15][frame],
            r_arm_pitch=[1.10, 1.25, 0.70, 0.15][frame],
            l_arm_out=[0.55, 0.62, 0.35, 0.18][frame],
            r_arm_out=[0.55, 0.62, 0.35, 0.18][frame],
            cape_billow=[0.38, 0.46, 0.26, 0.16][frame],
            cape_lift=[0.22, 0.28, 0.10, 0.0][frame],
            eye_mode="surprised",
            mouth_mode="open",
            fx_mode="spark",
            fx_phase=frame,
        )

    if state == "batarang":
        # 0: ready aim, 1: draw back, 2: heroic flick throw, 3: track, 4: reach, 5: proud catch
        return Pose3D(
            yaw=[0.34, 0.18, 0.62, 0.48, 0.42, 0.24][frame],
            pitch=[0.04, -0.06, 0.18, 0.08, 0.06, 0.0][frame],
            body_dy=[0.0, -0.02, 0.03, 0.01, 0.02, 0.0][frame],
            l_arm_pitch=[0.20, 0.45, -0.35, 0.10, 0.20, 0.10][frame],
            r_arm_pitch=[0.65, 1.30, 0.85, 0.45, 0.95, 0.70][frame],
            l_arm_out=[0.22, 0.35, 0.40, 0.22, 0.24, 0.18][frame],
            r_arm_out=[0.30, 0.58, 0.25, 0.22, 0.32, 0.26][frame],
            cape_billow=[0.18, 0.28, 0.52, 0.32, 0.26, 0.18][frame],
            cape_lift=[0.0, 0.08, 0.22, 0.10, 0.06, 0.0][frame],
            cape_wave=frame * 0.9,
            eye_mode="happy" if frame == 5 else "fierce",
            mouth_mode="smile" if frame == 5 else "stern",
            holding_batarang=frame in (0, 1, 5),
            fx_mode="glint" if frame in (2, 5) else "none",
            fx_phase=frame,
        )

    if state == "paused":
        return Pose3D(
            yaw=0.24,
            head_yaw=-0.06,
            l_arm_pitch=0.14,
            r_arm_pitch=0.22,
            l_arm_out=0.20,
            r_arm_out=0.18,
            cape_billow=0.20 + 0.02 * frame,
            cape_wave=frame * 0.4,
            eye_mode="fierce",
            mouth_mode="stern",
            fx_mode="pause",
            fx_phase=frame,
        )

    return Pose3D()


def _downsample(img: Image.Image, size: int = CELL_PX) -> Image.Image:
    if img.size == (size, size):
        return img
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _add_ground_shadow(body_img: Image.Image, pose: Pose3D) -> Image.Image:
    """Paint a soft grounded 3D contact shadow under boots when not being dragged."""
    if pose.dragging:
        return body_img
    shadow_layer = Image.new("RGBA", body_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow_layer, "RGBA")
    w, h = body_img.size
    lift = max(0.0, pose.body_dy)
    scale = max(0.45, 1.0 - lift * 1.8)
    cx = w * 0.50 + pose.body_dx * w * 0.35
    cy = h * 0.845
    rx = w * 0.24 * scale
    ry = h * 0.032 * scale
    for mult, alpha in ((1.25, 28), (1.0, 52), (0.68, 72)):
        draw.ellipse(
            (cx - rx * mult, cy - ry * mult, cx + rx * mult, cy + ry * mult),
            fill=(8, 10, 18, alpha),
        )
    return Image.alpha_composite(shadow_layer, body_img)


def _draw_fx_cell(pose: Pose3D) -> Image.Image:
    img = Image.new("RGBA", (CELL_PX, CELL_PX), (0, 0, 0, 0))
    if pose.fx_mode == "none":
        return img
    draw = ImageDraw.Draw(img, "RGBA")

    if pose.fx_mode == "dust":
        spread = 14 + pose.fx_phase * 18
        alpha = max(65, 185 - pose.fx_phase * 55)
        col = (210, 220, 238, alpha)
        ring = (140, 168, 214, alpha // 2)
        draw.arc((44 - spread, 206, 212 + spread, 238), 0, 360, fill=ring, width=4)
        for sign in (-1, 1):
            draw.ellipse((128 + sign * (42 + spread) - 22, 210, 128 + sign * (42 + spread) + 22, 232), fill=col)
            draw.ellipse((128 + sign * (64 + spread) - 14, 202, 128 + sign * (64 + spread) + 14, 222), fill=col)

    elif pose.fx_mode == "hearts":
        heart_col = (248, 86, 124, 235)
        hi_col = (255, 204, 220, 235)
        p = pose.fx_phase
        for ox, oy, sc in ((-44, 42 - p * 6, 1.0), (48, 50 - p * 5, 0.85), (4, 26 - p * 5, 0.72)):
            hx, hy = 128 + ox, max(16, oy)
            r = 8.0 * sc
            draw.ellipse((hx - r * 1.4, hy - r, hx + r * 0.2, hy + r), fill=heart_col)
            draw.ellipse((hx - r * 0.2, hy - r, hx + r * 1.4, hy + r), fill=heart_col)
            draw.polygon([(hx - r * 1.38, hy + r * 0.2), (hx + r * 1.38, hy + r * 0.2), (hx, hy + r * 2.1)], fill=heart_col)
            draw.ellipse((hx - r * 0.9, hy - r * 0.5, hx - r * 0.3, hy + r * 0.1), fill=hi_col)

    elif pose.fx_mode == "spark":
        col = (255, 218, 68, 245)
        out = (20, 24, 34, 220)
        ex, ey = 192, 28 - pose.fx_phase * 2
        draw.rounded_rectangle((ex - 6, ey, ex + 6, ey + 26), radius=4, fill=col, outline=out, width=3)
        draw.ellipse((ex - 6, ey + 32, ex + 6, ey + 44), fill=col, outline=out, width=3)

    elif pose.fx_mode == "zzz":
        col = (166, 212, 255, 235)
        out = (18, 28, 52, 210)
        p = pose.fx_phase
        for zx, zy, sz in ((166 + p * 3, 122 - p * 8, 12), (186 + p * 4, 96 - p * 8, 16), (206 + p * 3, 68 - p * 6, 20)):
            pts = [
                (zx - sz * 0.5, zy - sz * 0.5),
                (zx + sz * 0.5, zy - sz * 0.5),
                (zx - sz * 0.5, zy + sz * 0.5),
                (zx + sz * 0.5, zy + sz * 0.5),
            ]
            draw.line(pts, fill=out, width=7, joint="curve")
            draw.line(pts, fill=col, width=3, joint="curve")

    elif pose.fx_mode == "glint":
        gx, gy = 194, 118
        col = (255, 232, 112, 240)
        draw.line((gx - 18, gy, gx + 18, gy), fill=col, width=4)
        draw.line((gx, gy - 18, gx, gy + 18), fill=col, width=4)
        draw.ellipse((gx - 5, gy - 5, gx + 5, gy + 5), fill=(255, 255, 255, 240))

    elif pose.fx_mode == "pause":
        col = (212, 224, 246, 195)
        out = (18, 22, 34, 195)
        draw.rounded_rectangle((196, 24, 206, 52), radius=3, fill=col, outline=out, width=3)
        draw.rounded_rectangle((212, 24, 222, 52), radius=3, fill=col, outline=out, width=3)

    return img


def render_batarang_sheet() -> Image.Image:
    frames = 8
    logical = 48
    px = logical * PIXEL_SCALE  # 96x96 Retina frames
    sheet = Image.new("RGBA", (px * frames, px), (0, 0, 0, 0))
    batarang_mats = SUIT_PBR_PALETTES["classic"]

    for i in range(frames):
        angle = i * (math.tau / frames)
        gb = raymarch_gbuffer(
            res=144,
            sdf_fn=lambda pts, wm, a=angle: eval_batarang_3d_sdf(pts, a),
            cam_pos=(0.0, 0.0, 2.35),
            cam_target=(0.0, 0.0, 0.0),
            fov_scale=0.88,
            max_steps=42,
            bbox_radius=0.95,
            bbox_center=(0.0, 0.0, 0.0),
        )
        img = shade_gbuffer(gb, batarang_mats, cam_pos=(0.0, 0.0, 2.35))
        sheet.paste(_downsample(img, px), (i * px, 0))
    return sheet


def generate_all() -> None:
    t0 = time.perf_counter()
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)

    sheet_w = CELL_PX * MAX_FRAMES
    sheet_h = CELL_PX * NUM_ROWS

    body_sheets = {
        pal: Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0)) for pal in SUIT_PBR_PALETTES
    }
    cape_back_sheets = {
        (v, c): Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
        for v in CAPE_VARIANTS
        for c in CAPE_PBR_COLORS
    }
    cape_front_sheets = {
        (v, c): Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
        for v in CAPE_VARIANTS
        for c in CAPE_PBR_COLORS
    }
    belt_sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    teddy_sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    fx_sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))

    cam_pos = (0.0, 0.04, 2.86)
    cam_target = (0.0, -0.02, 0.0)

    total_frames = sum(int(m["frames"]) for m in STATES.values())
    done = 0

    for state_name, meta in STATES.items():
        row = int(meta["row"])
        frames = int(meta["frames"])
        for frame_idx in range(frames):
            pose = build_pose_3d(state_name, frame_idx)
            dest = (frame_idx * CELL_PX, row * CELL_PX)

            # 1. Raymarch 3D Body G-Buffer once, then shade all 3 suit palettes
            body_gb = raymarch_gbuffer(
                res=RENDER_RES,
                sdf_fn=lambda pts, wm, p=pose: eval_body_sdf(pts, p, include_belt=False, with_mat=wm),
                cam_pos=cam_pos,
                cam_target=cam_target,
                fov_scale=0.84,
                max_steps=56,
                bbox_radius=1.28,
                bbox_center=(pose.body_dx, pose.body_dy - 0.02, 0.0),
            )
            for pal_name, pal_mats in SUIT_PBR_PALETTES.items():
                shaded = shade_gbuffer(body_gb, pal_mats, cam_pos=cam_pos)
                down = _add_ground_shadow(_downsample(shaded, CELL_PX), pose)
                body_sheets[pal_name].paste(down, dest)

            # 2. Raymarch 3D Utility Belt with depth occlusion against body
            if not pose.sleeping:
                belt_gb = raymarch_gbuffer(
                    res=RENDER_RES,
                    sdf_fn=lambda pts, wm, p=pose: eval_belt_sdf(pts, p, with_mat=wm),
                    cam_pos=cam_pos,
                    cam_target=cam_target,
                    fov_scale=0.84,
                    max_steps=40,
                    bbox_radius=0.42,
                    bbox_center=(pose.body_dx, -0.18 - pose.crouch * 0.14 + pose.body_dy, 0.0),
                )
                belt_vis = belt_gb.hit & (belt_gb.depth <= body_gb.depth + 0.015)
                belt_img = shade_gbuffer(belt_gb, SUIT_PBR_PALETTES["classic"], cam_pos=cam_pos, mask_override=belt_vis)
                belt_sheet.paste(_downsample(belt_img, CELL_PX), dest)

            # 3. Raymarch 3D Cape per variant, depth-split into back & front, shade all 4 colors
            for variant in CAPE_VARIANTS:
                cape_gb = raymarch_gbuffer(
                    res=RENDER_RES,
                    sdf_fn=lambda pts, wm, p=pose, v=variant: eval_cape_sdf(pts, p, variant=v, with_mat=wm),
                    cam_pos=cam_pos,
                    cam_target=cam_target,
                    fov_scale=0.84,
                    max_steps=58,
                    bbox_radius=1.42,
                    bbox_center=(pose.body_dx, pose.body_dy - 0.18, -0.15),
                )
                front_mask = cape_gb.hit & (cape_gb.depth < body_gb.depth - 0.008)
                back_mask = cape_gb.hit & (~front_mask)
                for col_name, col_mats in CAPE_PBR_COLORS.items():
                    c_back = shade_gbuffer(cape_gb, col_mats, cam_pos=cam_pos, mask_override=back_mask)
                    c_front = shade_gbuffer(cape_gb, col_mats, cam_pos=cam_pos, mask_override=front_mask)
                    cape_back_sheets[(variant, col_name)].paste(_downsample(c_back, CELL_PX), dest)
                    cape_front_sheets[(variant, col_name)].paste(_downsample(c_front, CELL_PX), dest)

            # 4. Raymarch 3D Bat-Teddy sidekick
            teddy_center = (
                (0.42 + pose.body_dx, -0.44 + pose.body_dy, 0.14)
                if pose.sleeping
                else (-0.46 + pose.body_dx, -0.42 + pose.body_dy - pose.crouch * 0.06, 0.12)
            )
            teddy_gb = raymarch_gbuffer(
                res=RENDER_RES,
                sdf_fn=lambda pts, wm, p=pose: eval_teddy_sdf(pts, p, with_mat=wm),
                cam_pos=cam_pos,
                cam_target=cam_target,
                fov_scale=0.84,
                max_steps=38,
                bbox_radius=0.36,
                bbox_center=teddy_center,
            )
            teddy_vis = teddy_gb.hit & (teddy_gb.depth <= body_gb.depth + 0.015)
            teddy_img = shade_gbuffer(teddy_gb, TEDDY_PBR, cam_pos=cam_pos, mask_override=teddy_vis)
            teddy_sheet.paste(_downsample(teddy_img, CELL_PX), dest)

            # 5. FX overlay
            fx_sheet.paste(_draw_fx_cell(pose), dest)

            done += 1
        print(f"  rendered state '{state_name}' ({done}/{total_frames} frames)")

    # Save all sheets
    for pal_name, sheet in body_sheets.items():
        sheet.save(SPRITES_DIR / f"body_{pal_name}.png")
    for (variant, col_name), sheet in cape_back_sheets.items():
        sheet.save(SPRITES_DIR / f"cape_back_{variant}_{col_name}.png")
    for (variant, col_name), sheet in cape_front_sheets.items():
        sheet.save(SPRITES_DIR / f"cape_front_{variant}_{col_name}.png")
    belt_sheet.save(SPRITES_DIR / "acc_utility_belt.png")
    teddy_sheet.save(SPRITES_DIR / "acc_teddy_bear.png")
    fx_sheet.save(SPRITES_DIR / "fx_overlay.png")
    render_batarang_sheet().save(SPRITES_DIR / "batarang_spin.png")

    manifest = {
        "schema_version": 1,
        "character": "baby_batman_3d_knight",
        "cell_width": LOGICAL_CELL,
        "cell_height": LOGICAL_CELL,
        "pixel_scale": PIXEL_SCALE,
        "palettes": list(SUIT_PBR_PALETTES.keys()),
        "cape_variants": list(CAPE_VARIANTS),
        "cape_colors": list(CAPE_PBR_COLORS.keys()),
        "accessories": ["utility_belt", "teddy_bear", "both", "none"],
        "layers": {
            "cape_back": "cape_back_{cape_variant}_{cape_color}.png",
            "body": "body_{suit_palette}.png",
            "accessories": {
                "utility_belt": ["acc_utility_belt.png"],
                "teddy_bear": ["acc_teddy_bear.png"],
                "both": ["acc_utility_belt.png", "acc_teddy_bear.png"],
                "none": [],
            },
            "cape_front": "cape_front_{cape_variant}_{cape_color}.png",
            "fx": "fx_overlay.png",
        },
        "states": STATES,
        "batarang_projectile": {
            "file": "batarang_spin.png",
            "cell_width": 48,
            "cell_height": 48,
            "pixel_scale": PIXEL_SCALE,
            "frames": 8,
            "fps": 24,
        },
    }
    (SPRITES_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    elapsed = time.perf_counter() - t0
    print(f"Generated 3D Dark Knight sprite sheets and manifest in {SPRITES_DIR} ({elapsed:.1f}s)")


if __name__ == "__main__":
    generate_all()
