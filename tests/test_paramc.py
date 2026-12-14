"""Unit and integration tests for paramc."""

from pathlib import Path
import pytest

from paramc.cli import main
from paramc.compiler import compile_file, diff_configs, resolve_config
from paramc.errors import IncludeResolutionError, LoomSyntaxError, ValidationError
from paramc.parser import parse_loom_text
from paramc.validator import validate_config


EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_parse_loom_text_basic():
    src = """
    # Sample config
    meta {
      name = "test-quad"
      stack = "ardupilot"
    }
    include = ["base.loom"]
    params {
      FRAME_CLASS = 1
      MOT_SPIN_ARM = 0.08
      EK3_ENABLE = true
    }
    """
    doc = parse_loom_text(src)
    assert doc.meta["name"] == "test-quad"
    assert doc.includes == ["base.loom"]
    assert doc.params["FRAME_CLASS"] == 1
    assert doc.params["MOT_SPIN_ARM"] == 0.08
    assert doc.params["EK3_ENABLE"] is True


def test_duplicate_param_in_same_block_raises():
    src = """
    params {
      FRAME_CLASS = 1
      FRAME_CLASS = 2
    }
    """
    with pytest.raises(LoomSyntaxError, match="Duplicate parameter"):
        parse_loom_text(src)


def test_resolve_and_compile_ardupilot_example():
    quad = EXAMPLES_DIR / "vehicles" / "quad-x500.loom"
    rendered, resolved, report = compile_file(quad, fmt="ardupilot-param", strict=True)
    assert report.ok
    assert resolved.params["MOT_PWM_TYPE"] == 6
    assert resolved.params["BATT_CAPACITY"] == 5200
    assert "FRAME_CLASS,1
" in rendered
    assert "MOT_PWM_TYPE,6
" in rendered
    assert resolved.provenance["MOT_PWM_TYPE"].profile_name == "esc-dshot600"


def test_compile_px4_autostart():
    px4_file = EXAMPLES_DIR / "vehicles" / "px4-x500.loom"
    rendered, _, report = compile_file(px4_file, fmt="px4-autostart", strict=True)
    assert report.ok
    assert rendered.startswith("#!/bin/sh
")
    assert "param set-default SYS_AUTOSTART 4001
" in rendered
    assert "param set-default DSHOT_CONFIG 600
" in rendered


def test_circular_include_detection(tmp_path: Path):
    a = tmp_path / "a.loom"
    b = tmp_path / "b.loom"
    a.write_text('include = ["b.loom"]
params { A = 1 }
', encoding="utf-8")
    b.write_text('include = ["a.loom"]
params { B = 2 }
', encoding="utf-8")

    with pytest.raises(IncludeResolutionError, match="Circular include"):
        resolve_config(a)


def test_validation_bounds_and_enum():
    with pytest.raises(ValidationError) as exc_info:
        validate_config(
            params={"MOT_PWM_TYPE": 99, "MOT_SPIN_ARM": 1.5},
            meta={"stack": "ardupilot", "firmware": "ardupilot-4.5"},
            strict=True,
        )
    msg = str(exc_info.value)
    assert "MOT_PWM_TYPE" in msg
    assert "MOT_SPIN_ARM" in msg


def test_diff_configs(tmp_path: Path):
    left = tmp_path / "left.loom"
    right = tmp_path / "right.loom"
    left.write_text("params {
  FRAME_CLASS = 1
  BATT_CAPACITY = 5000
}
", encoding="utf-8")
    right.write_text("params {
  FRAME_CLASS = 1
  BATT_CAPACITY = 6200
  FENCE_ENABLE = 1
}
", encoding="utf-8")

    delta = diff_configs(left, right)
    assert delta["added"] == {"FENCE_ENABLE": 1}
    assert delta["removed"] == {}
    assert delta["changed"] == {"BATT_CAPACITY": {"from": 5000, "to": 6200}}


def test_cli_end_to_end(tmp_path: Path):
    out_file = tmp_path / "out.param"
    quad = str(EXAMPLES_DIR / "vehicles" / "quad-x500.loom")
    rc = main(["build", quad, "-o", str(out_file), "--strict"])
    assert rc == 0
    assert out_file.is_file()
    assert "BATT_CAPACITY,5200" in out_file.read_text(encoding="utf-8")
