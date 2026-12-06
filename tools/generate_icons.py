"""Generate macOS menu bar template icons, Windows tray icon, and 3D Dark Knight app icons."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from render_3d import (
    CAPE_PBR_COLORS,
    SUIT_PBR_PALETTES,
    Pose3D,
    eval_body_sdf,
    eval_cape_sdf,
    raymarch_gbuffer,
    shade_gbuffer,
)

BASE_DIR = Path(__file__).resolve().parent.parent
ICONS_DIR = BASE_DIR / "assets" / "icons"


def _draw_sharp_bat_silhouette(size: int, color: tuple[int, int, int, int]) -> Image.Image:
    ss = 4
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    cx = s * 0.5
    cy = s * 0.58
    r = s * 0.28

    # Sleek sharp Dark Knight ears
    left_ear = [(cx - r * 0.90, cy - r * 0.15), (cx - r * 0.92, cy - r * 1.58), (cx - r * 0.34, cy - r * 0.80)]
    right_ear = [(cx + r * 0.34, cy - r * 0.80), (cx + r * 0.92, cy - r * 1.58), (cx + r * 0.90, cy - r * 0.15)]
    draw.polygon(left_ear, fill=color)
    draw.polygon(right_ear, fill=color)

    # Angular cowl silhouette
    draw.ellipse((cx - r * 0.92, cy - r * 0.86, cx + r * 0.92, cy + r * 0.88), fill=color)

    # Fierce angled transparent eye slits
    ey = cy - r * 0.04
    draw.polygon(
        [
            (cx - r * 0.64, ey - r * 0.18),
            (cx - r * 0.12, ey - r * 0.01),
            (cx - r * 0.18, ey + r * 0.13),
            (cx - r * 0.56, ey + r * 0.08),
        ],
        fill=(0, 0, 0, 0),
    )
    draw.polygon(
        [
            (cx + r * 0.64, ey - r * 0.18),
            (cx + r * 0.12, ey - r * 0.01),
            (cx + r * 0.18, ey + r * 0.13),
            (cx + r * 0.56, ey + r * 0.08),
        ],
        fill=(0, 0, 0, 0),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def _draw_3d_app_icon(size: int) -> Image.Image:
    # Dramatic Gotham night badge backdrop
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(bg, "RGBA")
    pad = int(size * 0.05)
    draw.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=int(size * 0.22),
        fill=(18, 23, 38, 255),
        outline=(236, 188, 52, 255),
        width=max(4, size // 34),
    )
    # Subtle Gotham moonlit halo
    draw.ellipse(
        (size * 0.16, size * 0.12, size * 0.84, size * 0.80),
        fill=(110, 148, 214, 46),
    )
    draw.ellipse(
        (size * 0.24, size * 0.18, size * 0.76, size * 0.70),
        fill=(242, 206, 98, 36),
    )

    # Render close-up 3D Dark Knight bust
    pose = Pose3D(
        yaw=0.24,
        head_yaw=-0.08,
        l_arm_pitch=0.14,
        r_arm_pitch=0.22,
        l_arm_out=0.22,
        r_arm_out=0.20,
        cape_billow=0.26,
        eye_mode="fierce",
        mouth_mode="stern",
    )
    cam_pos = (0.0, 0.44, 2.38)
    cam_target = (0.0, 0.38, 0.0)
    res = 340

    body_gb = raymarch_gbuffer(
        res=res,
        sdf_fn=lambda pts, wm: eval_body_sdf(pts, pose, include_belt=False, with_mat=wm),
        cam_pos=cam_pos,
        cam_target=cam_target,
        fov_scale=0.74,
        max_steps=56,
        bbox_radius=1.25,
        bbox_center=(0.0, 0.25, 0.0),
    )
    cape_gb = raymarch_gbuffer(
        res=res,
        sdf_fn=lambda pts, wm: eval_cape_sdf(pts, pose, variant="classic", with_mat=wm),
        cam_pos=cam_pos,
        cam_target=cam_target,
        fov_scale=0.74,
        max_steps=58,
        bbox_radius=1.35,
        bbox_center=(0.0, 0.12, -0.12),
    )

    front_mask = cape_gb.hit & (cape_gb.depth < body_gb.depth - 0.008)
    back_mask = cape_gb.hit & (~front_mask)

    cape_back = shade_gbuffer(cape_gb, CAPE_PBR_COLORS["midnight"], cam_pos=cam_pos, mask_override=back_mask)
    body_img = shade_gbuffer(body_gb, SUIT_PBR_PALETTES["classic"], cam_pos=cam_pos)
    cape_front = shade_gbuffer(cape_gb, CAPE_PBR_COLORS["midnight"], cam_pos=cam_pos, mask_override=front_mask)

    bust = Image.alpha_composite(cape_back, body_img)
    bust = Image.alpha_composite(bust, cape_front)
    bust_scaled = bust.resize((int(size * 0.86), int(size * 0.86)), Image.Resampling.LANCZOS)

    # Clip bust neatly inside rounded icon interior
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    inset = pad + max(4, size // 34)
    mdraw.rounded_rectangle((inset, inset, size - inset, size - inset), radius=int(size * 0.19), fill=255)

    fg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset_x = (size - bust_scaled.width) // 2
    offset_y = int(size * 0.10)
    fg.paste(bust_scaled, (offset_x, offset_y), bust_scaled)
    fg.putalpha(Image.composite(fg.getchannel("A"), Image.new("L", (size, size), 0), mask))

    return Image.alpha_composite(bg, fg)


def generate_all() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    _draw_sharp_bat_silhouette(22, (0, 0, 0, 255)).save(ICONS_DIR / "tray_macos_template.png")
    _draw_sharp_bat_silhouette(44, (0, 0, 0, 255)).save(ICONS_DIR / "tray_macos_template@2x.png")

    icon_512 = _draw_3d_app_icon(512)
    icon_512.save(ICONS_DIR / "app_icon.png")
    icon_512.resize((64, 64), Image.Resampling.LANCZOS).save(ICONS_DIR / "tray_windows.png")
    icon_512.save(
        ICONS_DIR / "app_icon.ico",
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    icon_512.save(
        ICONS_DIR / "app_icon.icns",
        format="ICNS",
        sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512)],
    )
    print(f"Generated 3D Dark Knight app and tray icons in {ICONS_DIR}")


if __name__ == "__main__":
    generate_all()
