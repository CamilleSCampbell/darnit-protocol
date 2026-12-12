"""Make or check a human-checked badge (DIP-0009).

  python3 tools/badge.py verify RESULT.json OPERATOR.json [--head HEAD.json]
  python3 tools/badge.py make   RESULT.json OPERATOR.json [--head HEAD.json] [--out DIR]

`verify` checks the result's signature, floors and (if given) its signed head.
`make` verifies first, then writes darnit-badge.svg and darnit-badge.json
(shields.io endpoint format) and prints the line to paste into a README.
Signature checks need the optional `cryptography` package.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol.badge import badge_parts, badge_svg, readme_snippet, shields_endpoint  # noqa: E402
from darnit_protocol.results import verify_result  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["verify", "make"])
    ap.add_argument("result")
    ap.add_argument("operator")
    ap.add_argument("--head")
    ap.add_argument("--out", default=".")
    a = ap.parse_args(argv)

    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731
    result, record = load(a.result), load(a.operator)
    ok, reason = verify_result(result, record, load(a.head) if a.head else None)
    if not ok:
        print(f"NOT VALID: {reason}")
        return 1
    n = result["raters"]["distinct"]
    print(f"VALID: {record['name']} ({result['operator_id'][:11]}…) signed this result for study {result['study_id']!r}")
    print(f"  {n} distinct raters at tier {result['raters']['min_tier']}+, {result['reactions']['accepted']} reactions counted, visibility {result['visibility']}")
    if not a.head:
        print("  note: no signed head given, so the link to the operator's log was not checked")
    if a.command == "verify":
        return 0
    try:
        label, message = badge_parts(result)
    except ValueError as e:
        print(f"NO BADGE: {e}")
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "darnit-badge.svg").write_text(badge_svg(result), encoding="utf-8")
    (out / "darnit-badge.json").write_text(json.dumps(shields_endpoint(result), indent=2) + "\n", encoding="utf-8")
    print(f"  wrote {out / 'darnit-badge.svg'} and {out / 'darnit-badge.json'}:  {label} | {message}")
    print("  README line:  " + readme_snippet(result, result_path=Path(a.result).name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
