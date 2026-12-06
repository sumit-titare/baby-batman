"""Sprite manifest loader, layered QPixmap compositor, and hit-mask builder."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QBitmap, QImage, QPainter, QPixmap, QRegion, QTransform


def resolve_assets_root() -> Path:
    """Locate bundled assets in both editable dev mode and PyInstaller frozen builds."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / "assets"
        if candidate.exists():
            return candidate
    # Editable / source checkout: src/baby_batman/assets/loader.py -> repo/assets
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / "assets"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Could not locate Baby Batman assets directory (checked {candidate})")


@dataclass(frozen=True)
class StateAnimationSpec:
    name: str
    row: int
    frames: int
    fps: int
    loop: bool


@dataclass(frozen=True)
class CompiledFrame:
    pixmap: QPixmap
    hit_region: QRegion


@dataclass
class CompiledCharacterSet:
    cell_width: int
    cell_height: int
    specs: Dict[str, StateAnimationSpec]
    right_frames: Dict[str, List[CompiledFrame]]
    left_frames: Dict[str, List[CompiledFrame]]

    def get_frame(self, state: str, frame_idx: int, facing_right: bool) -> CompiledFrame:
        bank = self.right_frames if facing_right else self.left_frames
        frames = bank.get(state) or bank["idle"]
        return frames[frame_idx % len(frames)]

    def get_spec(self, state: str) -> StateAnimationSpec:
        return self.specs.get(state) or self.specs["idle"]


class SpriteLibrary:
    """Loads sprite sheets from manifest.json and builds scaled composite caches."""

    def __init__(self, assets_root: Path | None = None) -> None:
        self.assets_root = assets_root or resolve_assets_root()
        self.sprites_dir = self.assets_root / "sprites"
        self.manifest_path = self.sprites_dir / "manifest.json"
        if not self.manifest_path.exists():
            raise FileNotFoundError(f"Missing sprite manifest: {self.manifest_path}")

        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.cell_width = int(self.manifest["cell_width"])
        self.cell_height = int(self.manifest["cell_height"])
        self.pixel_scale = max(1, int(self.manifest.get("pixel_scale", 1)))
        self.src_cell_width = self.cell_width * self.pixel_scale
        self.src_cell_height = self.cell_height * self.pixel_scale

        self.palettes: Tuple[str, ...] = tuple(self.manifest["palettes"])
        self.cape_variants: Tuple[str, ...] = tuple(self.manifest["cape_variants"])
        self.cape_colors: Tuple[str, ...] = tuple(self.manifest["cape_colors"])
        self.accessories: Tuple[str, ...] = tuple(self.manifest["accessories"])

        self.specs: Dict[str, StateAnimationSpec] = {}
        for name, raw in self.manifest["states"].items():
            self.specs[name] = StateAnimationSpec(
                name=name,
                row=int(raw["row"]),
                frames=int(raw["frames"]),
                fps=int(raw["fps"]),
                loop=bool(raw["loop"]),
            )

        self._sheet_cache: Dict[str, QImage] = {}
        self._batarang_frames: List[QPixmap] | None = None

    def _load_sheet(self, filename: str) -> QImage:
        cached = self._sheet_cache.get(filename)
        if cached is not None:
            return cached
        path = self.sprites_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing sprite sheet: {path}")
        img = QImage(str(path))
        if img.isNull():
            raise RuntimeError(f"Failed to decode sprite sheet: {path}")
        img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self._sheet_cache[filename] = img
        return img

    @staticmethod
    def _build_hit_region(image: QImage) -> QRegion:
        """Compute a click hit region from non-transparent pixels with gentle grab padding."""
        alpha_mask = image.createAlphaMask()
        bitmap = QBitmap.fromImage(alpha_mask)
        region = QRegion(bitmap)
        if region.isEmpty():
            return QRegion(0, 0, image.width(), image.height())
        # Fast C++ 2px morphological dilation so tiny limbs/ears are effortless to grab
        padded = (
            region
            .united(region.translated(2, 0))
            .united(region.translated(-2, 0))
            .united(region.translated(0, 2))
            .united(region.translated(0, -2))
        )
        return padded.intersected(QRegion(0, 0, image.width(), image.height()))

    def build_character_set(
        self,
        suit_palette: str = "classic",
        cape_variant: str = "classic",
        cape_color: str = "midnight",
        accessory: str = "utility_belt",
        scale_percent: int = 100,
    ) -> CompiledCharacterSet:
        """Composite layered PNG sheets into a ready-to-blit scaled frame cache."""
        suit_palette = suit_palette if suit_palette in self.palettes else self.palettes[0]
        cape_variant = cape_variant if cape_variant in self.cape_variants else self.cape_variants[0]
        cape_color = cape_color if cape_color in self.cape_colors else self.cape_colors[0]
        accessory = accessory if accessory in self.accessories else self.accessories[0]
        scale = max(50, min(125, int(scale_percent))) / 100.0

        layers_cfg = self.manifest["layers"]
        layer_files: List[str] = [
            str(layers_cfg["cape_back"]).format(cape_variant=cape_variant, cape_color=cape_color),
            str(layers_cfg["body"]).format(suit_palette=suit_palette),
        ]
        layer_files.extend(layers_cfg["accessories"].get(accessory, []))
        layer_files.append(
            str(layers_cfg["cape_front"]).format(cape_variant=cape_variant, cape_color=cape_color)
        )
        layer_files.append(str(layers_cfg["fx"]))

        target_w = max(16, int(round(self.cell_width * scale)))
        target_h = max(16, int(round(self.cell_height * scale)))
        px_w = target_w * self.pixel_scale
        px_h = target_h * self.pixel_scale

        # Allocate per-frame canvases and composite one sheet at a time to keep peak RSS low
        composed_bank: Dict[str, List[QImage]] = {}
        for state_name, spec in self.specs.items():
            frames_buf: List[QImage] = []
            for _ in range(spec.frames):
                img = QImage(
                    self.src_cell_width,
                    self.src_cell_height,
                    QImage.Format.Format_ARGB32_Premultiplied,
                )
                img.fill(Qt.GlobalColor.transparent)
                frames_buf.append(img)
            composed_bank[state_name] = frames_buf

        for fname in layer_files:
            sheet = self._load_sheet(fname)
            for state_name, spec in self.specs.items():
                frames_buf = composed_bank[state_name]
                for idx in range(spec.frames):
                    src_x = idx * self.src_cell_width
                    src_y = spec.row * self.src_cell_height
                    painter = QPainter(frames_buf[idx])
                    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                    painter.drawImage(
                        0, 0, sheet, src_x, src_y, self.src_cell_width, self.src_cell_height
                    )
                    painter.end()
            self._sheet_cache.clear()
            del sheet

        right_frames: Dict[str, List[CompiledFrame]] = {}
        left_frames: Dict[str, List[CompiledFrame]] = {}
        flip_transform = QTransform().scale(-1, 1)

        for state_name, spec in self.specs.items():
            r_list: List[CompiledFrame] = []
            l_list: List[CompiledFrame] = []
            for composed in composed_bank[state_name]:
                if px_w != self.src_cell_width or px_h != self.src_cell_height:
                    scaled_right = composed.scaled(
                        px_w,
                        px_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                else:
                    scaled_right = composed

                scaled_left = scaled_right.transformed(
                    flip_transform, Qt.TransformationMode.SmoothTransformation
                )

                # Build logical-resolution hit masks so QWidget.setMask matches logical geometry
                if self.pixel_scale > 1:
                    mask_right_img = scaled_right.scaled(
                        target_w,
                        target_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.FastTransformation,
                    )
                    mask_left_img = scaled_left.scaled(
                        target_w,
                        target_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.FastTransformation,
                    )
                else:
                    mask_right_img = scaled_right
                    mask_left_img = scaled_left

                pm_right = QPixmap.fromImage(scaled_right)
                pm_left = QPixmap.fromImage(scaled_left)
                if self.pixel_scale > 1:
                    pm_right.setDevicePixelRatio(float(self.pixel_scale))
                    pm_left.setDevicePixelRatio(float(self.pixel_scale))

                r_list.append(
                    CompiledFrame(
                        pixmap=pm_right,
                        hit_region=self._build_hit_region(mask_right_img),
                    )
                )
                l_list.append(
                    CompiledFrame(
                        pixmap=pm_left,
                        hit_region=self._build_hit_region(mask_left_img),
                    )
                )

            right_frames[state_name] = r_list
            left_frames[state_name] = l_list

        return CompiledCharacterSet(
            cell_width=target_w,
            cell_height=target_h,
            specs=dict(self.specs),
            right_frames=right_frames,
            left_frames=left_frames,
        )

    def get_batarang_frames(self, scale_percent: int = 100) -> Tuple[List[QPixmap], int]:
        """Return spinning Batarang frames scaled proportionally to the pet."""
        cfg = self.manifest["batarang_projectile"]
        sheet = self._load_sheet(str(cfg["file"]))
        cw = int(cfg["cell_width"])
        ch = int(cfg["cell_height"])
        p_scale = max(1, int(cfg.get("pixel_scale", 1)))
        src_cw = cw * p_scale
        src_ch = ch * p_scale
        count = int(cfg["frames"])
        fps = int(cfg["fps"])
        scale = max(50, min(125, int(scale_percent))) / 100.0
        tw = max(16, int(round(cw * scale))) * p_scale
        th = max(16, int(round(ch * scale))) * p_scale

        frames: List[QPixmap] = []
        for i in range(count):
            cell = sheet.copy(i * src_cw, 0, src_cw, src_ch)
            if tw != src_cw or th != src_ch:
                cell = cell.scaled(
                    tw,
                    th,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            pm = QPixmap.fromImage(cell)
            if p_scale > 1:
                pm.setDevicePixelRatio(float(p_scale))
            frames.append(pm)
        return frames, fps
