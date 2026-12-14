"""Firmware schema loading and parameter validation."""

from __future__ import annotations

import importlib.resources
import json
from dataclasses import dataclass, field
from typing import Any

from paramc.errors import ValidationError


@dataclass
class ValidationReport:
    schema_id: str | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def list_bundled_schemas() -> list[dict[str, Any]]:
    schemas_pkg = importlib.resources.files("paramc").joinpath("schemas")
    results: list[dict[str, Any]] = []
    for entry in sorted(schemas_pkg.iterdir(), key=lambda e: e.name):
        if entry.name.endswith(".json"):
            data = json.loads(entry.read_text(encoding="utf-8"))
            results.append(
                {
                    "id": data.get("id", entry.name[:-5]),
                    "stack": data.get("stack", "unknown"),
                    "version": data.get("version", "unknown"),
                    "description": data.get("description", ""),
                    "param_count": len(data.get("parameters", {})),
                }
            )
    return results


def load_schema(schema_id: str) -> dict[str, Any]:
    schemas_pkg = importlib.resources.files("paramc").joinpath("schemas")
    target = schemas_pkg.joinpath(f"{schema_id}.json")
    if not target.is_file():
        available = [s["id"] for s in list_bundled_schemas()]
        raise ValueError(
            f"Unknown firmware schema {schema_id!r}. Available schemas: {', '.join(available)}"
        )
    return json.loads(target.read_text(encoding="utf-8"))


def infer_schema_id(meta: dict[str, Any], override: str | None = None) -> str | None:
    if override:
        return override
    if "firmware" in meta and meta["firmware"]:
        return str(meta["firmware"])
    stack = str(meta.get("stack", "")).lower()
    if stack == "ardupilot":
        return "ardupilot-4.5"
    if stack == "px4":
        return "px4-1.15"
    return None


def validate_config(
    params: dict[str, Any],
    meta: dict[str, Any],
    firmware_override: str | None = None,
    strict: bool = False,
    raise_on_error: bool = True,
) -> ValidationReport:
    schema_id = infer_schema_id(meta, override=firmware_override)
    report = ValidationReport(schema_id=schema_id)

    if schema_id is None:
        if strict:
            report.errors.append(
                "No target 'firmware' or 'stack' specified in meta block while --strict mode is active."
            )
        else:
            report.warnings.append("No target firmware specified; skipping schema bound checks.")
        if raise_on_error and not report.ok:
            raise ValidationError(report.errors)
        return report

    try:
        schema = load_schema(schema_id)
    except ValueError as exc:
        report.errors.append(str(exc))
        if raise_on_error:
            raise ValidationError(report.errors)
        return report

    expected_stack = schema.get("stack")
    declared_stack = meta.get("stack")
    if declared_stack and expected_stack and str(declared_stack).lower() != expected_stack.lower():
        report.errors.append(
            f"Stack mismatch: config declares stack={declared_stack!r}, but firmware {schema_id!r} belongs to stack={expected_stack!r}."
        )

    param_specs: dict[str, dict[str, Any]] = schema.get("parameters", {})

    for name, raw_val in sorted(params.items()):
        if isinstance(raw_val, list):
            report.errors.append(f"{name}: array values are not valid scalar firmware parameters.")
            continue

        val: int | float | str
        if isinstance(raw_val, bool):
            val = 1 if raw_val else 0
        else:
            val = raw_val

        spec = param_specs.get(name)
        if spec is None:
            msg = f"{name}: unknown parameter for firmware schema {schema_id!r}."
            if strict:
                report.errors.append(msg)
            else:
                report.warnings.append(msg)
            continue

        if spec.get("deprecated"):
            replacement = spec.get("replaced_by")
            hint = f" Use {replacement} instead." if replacement else ""
            report.warnings.append(f"{name}: parameter is deprecated in {schema_id}.{hint}")

        expected_type = spec.get("type", "float")
        if expected_type == "int":
            if isinstance(val, float) and not val.is_integer():
                report.errors.append(f"{name}: expected integer, got float {raw_val!r}.")
                continue
            if not isinstance(val, (int, float)):
                report.errors.append(f"{name}: expected integer, got {type(raw_val).__name__}.")
                continue
            num_val = int(val)
        elif expected_type == "float":
            if not isinstance(val, (int, float)):
                report.errors.append(f"{name}: expected float, got {type(raw_val).__name__}.")
                continue
            num_val = float(val)
        else:
            num_val = val  # type: ignore[assignment]

        if "enum" in spec and num_val not in spec["enum"]:
            allowed = ", ".join(str(x) for x in spec["enum"])
            report.errors.append(f"{name}: value {raw_val!r} is not in allowed enum [{allowed}].")

        if "min" in spec and isinstance(num_val, (int, float)) and num_val < spec["min"]:
            report.errors.append(f"{name}: value {raw_val!r} is below minimum {spec['min']}.")

        if "max" in spec and isinstance(num_val, (int, float)) and num_val > spec["max"]:
            report.errors.append(f"{name}: value {raw_val!r} exceeds maximum {spec['max']}.")

    if raise_on_error and not report.ok:
        raise ValidationError(report.errors)

    return report
