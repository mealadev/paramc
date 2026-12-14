"""Command-line interface for paramc."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from paramc import __version__
from paramc.compiler import compile_file, diff_configs, resolve_config
from paramc.errors import ParamcError
from paramc.validator import list_bundled_schemas, validate_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paramc",
        description="Declarative, deterministic airframe and parameter compiler for ArduPilot and PX4.",
    )
    parser.add_argument("--version", action="version", version=f"paramc {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    # build
    p_build = sub.add_parser("build", help="Compile a .loom airframe file into validated firmware parameters.")
    p_build.add_argument("file", help="Path to root .loom file")
    p_build.add_argument("-o", "--output", help="Output file path (prints to stdout if omitted)")
    p_build.add_argument(
        "-f",
        "--format",
        default="ardupilot-param",
        choices=["ardupilot-param", "px4-params", "px4-autostart", "json"],
        help="Output artifact format (default: ardupilot-param)",
    )
    p_build.add_argument("--firmware", help="Override target firmware schema (e.g., ardupilot-4.5, px4-1.15)")
    p_build.add_argument("--strict", action="store_true", help="Fail if any parameter is missing from target schema")

    # check
    p_check = sub.add_parser("check", help="Validate syntax, includes, and firmware schema rules.")
    p_check.add_argument("file", help="Path to root .loom file")
    p_check.add_argument("--firmware", help="Override target firmware schema")
    p_check.add_argument("--strict", action="store_true", help="Fail if any parameter is missing from target schema")

    # diff
    p_diff = sub.add_parser("diff", help="Compute a semantic diff between two .loom or .param files.")
    p_diff.add_argument("left", help="Baseline .loom or .param file")
    p_diff.add_argument("right", help="Target .loom or .param file")
    p_diff.add_argument("--json", action="store_true", dest="as_json", help="Emit diff as JSON")

    # inspect
    p_inspect = sub.add_parser("inspect", help="Display resolved inheritance chain and parameter provenance.")
    p_inspect.add_argument("file", help="Path to root .loom file")

    # schemas
    sub.add_parser("schemas", help="List bundled firmware parameter schemas.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "build":
            rendered, resolved, report = compile_file(
                args.file,
                fmt=args.format,
                firmware_override=args.firmware,
                strict=args.strict,
            )
            for warn in report.warnings:
                print(f"warning: {warn}", file=sys.stderr)
            if args.output:
                out_path = Path(args.output)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(rendered, encoding="utf-8")
                print(
                    f"Compiled {len(resolved.params)} parameters from {len(resolved.dependency_chain)} profile(s) -> {out_path}"
                )
            else:
                sys.stdout.write(rendered)
            return 0

        if args.command == "check":
            resolved = resolve_config(args.file)
            report = validate_config(
                resolved.params,
                resolved.meta,
                firmware_override=args.firmware,
                strict=args.strict,
                raise_on_error=True,
            )
            for warn in report.warnings:
                print(f"warning: {warn}", file=sys.stderr)
            print(
                f"OK: {Path(args.file).name} ({len(resolved.params)} parameters, schema={report.schema_id or 'none'})"
            )
            return 0

        if args.command == "diff":
            result = diff_configs(args.left, args.right)
            if args.as_json:
                print(json.dumps(result, indent=2))
            else:
                if not (result["added"] or result["removed"] or result["changed"]):
                    print("No parameter differences.")
                    return 0
                for k, v in result["added"].items():
                    print(f"+ {k} = {v}")
                for k, v in result["removed"].items():
                    print(f"- {k} = {v}")
                for k, delta in result["changed"].items():
                    print(f"~ {k}: {delta['from']} -> {delta['to']}")
            return 0

        if args.command == "inspect":
            resolved = resolve_config(args.file)
            print("Dependency Resolution Order:")
            for idx, dep in enumerate(resolved.dependency_chain, start=1):
                print(f"  {idx}. {dep}")
            print("\nEffective Parameters & Provenance:")
            for k in sorted(resolved.params.keys()):
                prov = resolved.provenance[k]
                print(
                    f"  {k:<22} = {resolved.params[k]!s:<10}  [{prov.profile_name} ({prov.source_file.name}:{prov.line})]"
                )
            return 0

        if args.command == "schemas":
            for s in list_bundled_schemas():
                print(f"{s['id']:<18} stack={s['stack']:<10} params={s['param_count']:<5} {s['description']}")
            return 0

    except (ParamcError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
