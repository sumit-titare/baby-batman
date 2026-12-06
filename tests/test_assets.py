"""Tests for sprite manifest integrity, layered compositing, and hit-test masks."""

from __future__ import annotations

import pytest

from baby_batman.assets.loader import SpriteLibrary
from baby_batman.behavior.fsm import PetState


@pytest.mark.usefixtures("qapp")
def test_manifest_covers_all_visible_fsm_states() -> None:
    lib = SpriteLibrary()
    for state in PetState:
        if state == PetState.HIDDEN:
            continue
        assert state.value in lib.specs, f"Missing sprite spec for state {state.value}"
        assert lib.specs[state.value].frames >= 2


@pytest.mark.usefixtures("qapp")
def test_all_appearance_combinations_compile_cleanly() -> None:
    lib = SpriteLibrary()
    for palette in lib.palettes:
        for variant in lib.cape_variants:
            for color in lib.cape_colors:
                for accessory in lib.accessories:
                    compiled = lib.build_character_set(
                        suit_palette=palette,
                        cape_variant=variant,
                        cape_color=color,
                        accessory=accessory,
                        scale_percent=75,
                    )
                    assert compiled.cell_width == 96
                    assert compiled.cell_height == 96
                    frame_r = compiled.get_frame("idle", 0, facing_right=True)
                    frame_l = compiled.get_frame("idle", 0, facing_right=False)
                    assert not frame_r.pixmap.isNull()
                    assert not frame_l.pixmap.isNull()
                    assert not frame_r.hit_region.isEmpty()
                    assert not frame_l.hit_region.isEmpty()


@pytest.mark.usefixtures("qapp")
def test_batarang_frames_load_and_scale() -> None:
    lib = SpriteLibrary()
    frames, fps = lib.get_batarang_frames(scale_percent=100)
    assert len(frames) == 8
    assert fps > 0
    assert all(not f.isNull() for f in frames)
