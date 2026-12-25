"""Entry point for validating and comparing expected vs. actual AERMOD (.sfc / .pfl) outputs."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from comparison_engine.comparison_runner import run_verification  # noqa: E402


def main() -> None:
    report = run_verification(BASE_DIR)
    print("=============================================================")
    print("AERMOD OUTPUT VERIFIER")
    print("=============================================================")
    for comp in report.get("comparisons", []):
        status = "PASS" if comp["passed"] else "FAIL"
        print(
            f"[{status}] {comp['file_type']}: "
            f"{comp['structural']['actual_rows']} actual rows vs "
            f"{comp['structural']['expected_rows']} expected rows"
        )
        if not comp["actual_validation"]["is_valid"]:
            for err in comp["actual_validation"]["errors"][:5]:
                print(f"  [ERROR] {err}")

    print(f"\nOverall Status: {'PASS' if report['overall_passed'] else 'FAIL'}")
    print(f"Reports written to: {BASE_DIR / 'comparison_reports'}")
    if not report["overall_passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
