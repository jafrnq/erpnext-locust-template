#!/usr/bin/env python3
"""Run every configured Locust scenario sequentially using config/suite.json defaults."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from scenario_requests import (
    BASE_DIR,
    load_scenarios,
    load_suite_config,
    scenario_class_name,
)


def build_locust_command(
    locust_bin: str,
    locustfile_path: Path,
    scenario: dict[str, Any],
    out_dir: Path,
    users: str,
    spawn_rate: str,
    duration: str,
) -> list[str]:
    """Build the headless Locust CLI command for one scenario."""
    cls_name = scenario_class_name(scenario)
    prefix = str(scenario["id"]).strip()
    return [
        locust_bin,
        "-f",
        str(locustfile_path),
        cls_name,
        "--headless",
        "-u",
        users,
        "-r",
        spawn_rate,
        "-t",
        duration,
        f"--csv={out_dir / prefix}",
        "--csv-full-history",
        f"--html={out_dir / f'{prefix}-report.html'}",
    ]


def _resolve_locust_bin() -> str:
    found = shutil.which("locust")
    if found:
        return found
    candidate = Path(sys.executable).with_name("locust")
    if candidate.is_file():
        return str(candidate)
    return "locust"


def run_suite(
    base_dir: Path = BASE_DIR,
    users: str | None = None,
    spawn_rate: str | None = None,
    duration: str | None = None,
    only: list[str] | None = None,
    out_dir: Path | None = None,
    dry_run: bool = False,
) -> int:
    """Execute each scenario sequentially and return non-zero if any scenario fails."""
    suite = load_suite_config(base_dir)
    scenarios = load_scenarios(base_dir)
    profile = suite.get("load_profile", {})

    resolved_users = str(users or profile.get("users") or 1)
    resolved_rate = str(spawn_rate or profile.get("spawn_rate") or 1)
    resolved_duration = str(duration or profile.get("duration") or "10m")

    if only:
        wanted = {item.strip().lower() for item in only if item.strip()}
        scenarios = [
            s
            for s in scenarios
            if str(s["id"]).strip().lower() in wanted
            or scenario_class_name(s).lower() in wanted
        ]

    if not scenarios:
        print("No matching scenarios configured.", file=sys.stderr)
        return 0

    run_dir = out_dir or (base_dir / "results" / "load" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    if not dry_run:
        run_dir.mkdir(parents=True, exist_ok=True)

    locust_bin = _resolve_locust_bin()
    locustfile_path = base_dir / "locustfile.py"
    failures: list[str] = []

    for idx, scenario in enumerate(scenarios, start=1):
        cls_name = scenario_class_name(scenario)
        cmd = build_locust_command(
            locust_bin=locust_bin,
            locustfile_path=locustfile_path,
            scenario=scenario,
            out_dir=run_dir,
            users=resolved_users,
            spawn_rate=resolved_rate,
            duration=resolved_duration,
        )
        print(f"[{idx}/{len(scenarios)}] {cls_name} ({resolved_users}u, {resolved_duration})")
        if dry_run:
            print("  " + " ".join(cmd))
            continue

        proc = subprocess.run(cmd, cwd=base_dir, check=False)
        if proc.returncode != 0:
            failures.append(f"{cls_name} (exit {proc.returncode})")

    if not dry_run:
        print(f"Results saved to: {run_dir}")
    if failures:
        print("Failed scenarios: " + ", ".join(failures), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run each configured Locust scenario sequentially for the configured duration."
    )
    parser.add_argument("-u", "--users", help="Override load_profile.users from config/suite.json.")
    parser.add_argument("-r", "--spawn-rate", help="Override load_profile.spawn_rate from config/suite.json.")
    parser.add_argument("-t", "--duration", help="Override load_profile.duration (default: 10m).")
    parser.add_argument("--only", action="append", default=[], help="Run only matching scenario ID or class (repeatable).")
    parser.add_argument("--out-dir", type=Path, help="Output directory for CSV and HTML reports.")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without running Locust.")
    args = parser.parse_args(argv)

    return run_suite(
        users=args.users,
        spawn_rate=args.spawn_rate,
        duration=args.duration,
        only=args.only,
        out_dir=args.out_dir,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
