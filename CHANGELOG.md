# Changelog

All notable changes to `paramc` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-13

### Added
- Deterministic `.loom` lexer and recursive-descent parser supporting `meta`, `params`, typed scalars (`int`, `float`, `bool`, `string`), and `include` arrays.
- Composable profile resolver with cycle detection, deterministic override ordering, and per-parameter provenance tracking.
- Compile-time firmware schema validation engine supporting ArduPilot (`ardupilot-4.5`) and PX4 (`px4-1.15`) parameter types, bounds (`min`/`max`), enumerations, and strict unknown-parameter enforcement (`--strict`).
- Deterministic compilers for:
  - ArduPilot `.param` (`ardupilot-param`)
  - PX4 parameter files (`px4-params`)
  - PX4 startup scripts (`px4-autostart` / `param set-default`)
  - Structured JSON (`json`)
- CLI commands: `paramc build`, `paramc check`, `paramc diff`, `paramc inspect`, and `paramc schemas`.
- Reusable GitHub Action (`action.yml`) and CI workflow (`.github/workflows/ci.yml`).
- Complete example hardware profiles and airframe definitions for ArduPilot and PX4.
