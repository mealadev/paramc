# paramc

**Declarative, deterministic airframe and parameter compiler for ArduPilot and PX4.**

`paramc` compiles modular hardware and tuning profiles written in deterministic `.loom` syntax into validated ArduPilot (`.param` / `mav.parm`) and PX4 (`rc.autostart` / `.params`) configurations—catching out-of-range values, type mismatches, and firmware incompatibilities in CI before anything touches flight hardware.

Part of the [Meala](https://meala.dev) open-source UAV engineering ecosystem (`mealadev`).

---

## Why `paramc`?

Managing drone parameters across airframes and firmware releases typically relies on flat key-value dumps, manual GUI diffs, or fragile scripts:
- **Zero inheritance or modularity:** Changing an ESC, GPS, or battery cell count across five airframes means editing five monolithic `.param` files by hand.
- **Silent configuration drift:** Unvalidated parameter edits can exceed safe actuator limits or reference deprecated firmware parameters.
- **Whitespace & type ambiguity:** YAML/TOML configurations introduce implicit type coercion (`on`/`off`, unquoted numbers) and indentation footguns.

`paramc` solves this with:
1. **Deterministic `.loom` Source Definitions:** Strict key-value blocks, explicit typed arrays/scalars, and zero whitespace sensitivity.
2. **Composable Hardware Profiles (`include`):** Layer base frames, ESC protocols, GNSS receivers, and mission payloads cleanly with deterministic override precedence.
3. **Compile-Time Firmware Schema Validation:** Validates parameter existence, min/max bounds, enum values, and firmware version targets (`ardupilot-4.5`, `px4-1.15`, etc.) before emitting artifacts.
4. **Semantic Diffing & CI Gatekeeping:** Built-in `paramc check` and `paramc diff` commands designed for GitHub Actions pull-request validation.

---

## Installation

```bash
pip install paramc
```

Or from source:

```bash
git clone https://github.com/mealadev/paramc.git
cd paramc
pip install -e .
```

---

## Quick Start

### 1. Define Modular Hardware Profiles (`.loom`)

**`examples/profiles/esc-dshot600.loom`**
```loom
meta {
  name = "dshot600-esc"
  stack = "ardupilot"
}

params {
  MOT_PWM_TYPE = 6
  SERVO_BLH_AUTO = 1
  SERVO_DSHOT_ESC = 1
  MOT_SPIN_ARM = 0.08
  MOT_SPIN_MIN = 0.12
}
```

**`examples/vehicles/quad-x500.loom`**
```loom
meta {
  name = "quad-x500-survey"
  stack = "ardupilot"
  firmware = "ardupilot-4.5"
  description = "500mm quadcopter survey airframe"
}

include = [
  "../profiles/frame-quad-x.loom",
  "../profiles/esc-dshot600.loom",
  "../profiles/gps-ublox-f9p.loom"
]

params {
  BATT_CAPACITY = 5200
  BATT_ARM_VOLT = 22.2
  BATT_LOW_VOLT = 21.0
  BATT_CRT_VOLT = 19.8
  ATC_RAT_RLL_P = 0.135
  ATC_RAT_PIT_P = 0.135
  ATC_RAT_YAW_P = 0.180
}
```

### 2. Validate & Compile

```bash
# Validate syntax, includes, types, and firmware parameter bounds
paramc check examples/vehicles/quad-x500.loom

# Compile to ArduPilot .param format
paramc build examples/vehicles/quad-x500.loom -o build/quad-x500.param

# Compile a PX4 airframe configuration to rc.autostart or .params
paramc build examples/vehicles/px4-x500.loom --format px4-autostart -o build/rc.autostart

# Compare two airframe configs or compiled parameter sets semantically
paramc diff examples/vehicles/quad-x500.loom examples/vehicles/quad-x500-heavy.loom
```

---

## CLI Reference

| Command | Description |
| :--- | :--- |
| `paramc build <file.loom> [-o <out>] [--format <fmt>] [--firmware <fw>] [--strict]` | Resolve includes, validate against firmware schema, and emit deterministic output (`ardupilot-param`, `px4-params`, `px4-autostart`, `json`). |
| `paramc check <file.loom> [--firmware <fw>] [--strict]` | Validate syntax, dependency graph, and firmware bounds without writing artifacts. Returns non-zero exit code on errors. |
| `paramc diff <left> <right> [--json]` | Compute a semantic parameter diff between two `.loom` configs or compiled `.param` files, showing added, removed, and modified values. |
| `paramc inspect <file.loom>` | Print the resolved inheritance tree, parameter provenance (which profile set each key), and final effective values. |
| `paramc schemas` | List bundled flight stack firmware schemas and supported parameter constraints. |

---

## GitHub Actions CI Integration

Validate every airframe configuration change automatically on pull requests:

```yaml
name: Validate UAV Parameters
on: [pull_request]

jobs:
  paramc:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install paramc
      - run: paramc check vehicles/quad-x500.loom --strict
      - run: paramc build vehicles/quad-x500.loom -o dist/quad-x500.param
```

Or use the reusable composite action directly from `mealadev/paramc@v1.0.0`:

```yaml
      - uses: mealadev/paramc@v1.0.0
        with:
          file: vehicles/quad-x500.loom
          output: dist/quad-x500.param
          strict: "true"
```

---

## `.loom` Language Specification for `paramc`

`paramc` uses a strict, deterministic `.loom` subset engineered for zero ambiguity:
- **Comments:** `#` line comments.
- **Blocks:** `meta { ... }` and `params { ... }`.
- **Top-level directives:** `include = [ "relative/path.loom", ... ]` (processed in order; later includes override earlier ones, and local `params` override all includes).
- **Explicit types:**
  - Integers: `MOT_PWM_TYPE = 6`
  - Floats: `ATC_RAT_RLL_P = 0.135`
  - Booleans: `ENABLE_FEATURE = true` (compiled to `1`/`0` for firmware targets)
  - Strings: `stack = "ardupilot"`
- **Cycle Detection & Determinism:** Circular `include` graphs fail immediately at compile time. Compiled outputs are sorted lexicographically by parameter name with reproducible headers.

---

## License

Apache-2.0 — see [LICENSE](LICENSE).
