"""
Validate NAICS industry outputs in community-data.

Checks every CSV under the configured folders for:
  missing_range_sectors  level-2 file without 31 (manufacturing), 44 (retail) or 48 (transportation)
  bad_code_length        a code whose digits don't match the file's level (e.g. 31-33 left as a range)
  duplicate_key          the same Fips/State + Naics twice
  negative_value         a negative count or payroll
  missing_columns        a file without the expected columns
  county_exceeds_state   county rows for a state sum to more than the state file (should be <=)
  county_far_below_state county rows sum to under 80% of the state file (rows lost)
  pay_per_employee       payroll per employee outside $5K-$1M (flags units or parsing errors)

Writes validation/report.json and validation/report.md under the root and
exits 1 when any error-level problem is found, so agents and the admin Run
button can stop a chain.

    python validate.py
    python validate.py --years 2021,2023 --folders county-update,states
"""

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from common import RANGE_SECTORS, common_args, describe, parse_list, parse_years, read_rows, resolve_root

ERRORS = {"missing_range_sectors", "bad_code_length", "duplicate_key", "negative_value", "missing_columns", "county_exceeds_state"}
NUMS = ("Establishments", "Employees", "Payroll")


def check_file(path, problems):
    level, year = describe(path)
    fields, rows = read_rows(path)
    rel = str(path)
    if "Naics" not in fields:
        if "totals" not in path.name:
            problems.append(("missing_columns", rel, f"columns: {','.join(fields)}"))
        return level, year, rows
    if level == 2 and rows:
        missing = RANGE_SECTORS - {r["Naics"] for r in rows}
        if missing:
            problems.append(("missing_range_sectors", rel, f"lacks {', '.join(sorted(missing))}"))
    if level:
        bad = [r["Naics"] for r in rows if not (r["Naics"].isdigit() and len(r["Naics"]) == level)]
        if bad:
            problems.append(("bad_code_length", rel, f"{len(bad)} codes, e.g. {bad[0]}"))
    key_cols = [c for c in ("Fips", "State", "Zip") if c in fields] + ["Naics"]
    dupes = [k for k, n in Counter(tuple(r[c] for c in key_cols) for r in rows).items() if n > 1]
    if dupes:
        problems.append(("duplicate_key", rel, f"{len(dupes)} keys, e.g. {dupes[0]}"))
    neg = sum(1 for r in rows for c in NUMS if c in r and r[c].lstrip().startswith("-"))
    if neg:
        problems.append(("negative_value", rel, f"{neg} values"))
    odd = 0
    for r in rows:
        try:
            emp, pay = float(r.get("Employees") or 0), float(r.get("Payroll") or 0)
        except ValueError:
            continue
        if emp >= 20 and not (5 <= pay / emp <= 1000):
            odd += 1
    if odd:
        problems.append(("pay_per_employee", rel, f"{odd} rows outside $5K-$1M per employee"))
    return level, year, rows


def main():
    ap, config = common_args(__doc__.split("\n\n")[0])
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    root = resolve_root(args.root)
    years, levels = set(parse_years(args.years)), {int(l) for l in parse_list(args.levels)}
    folders = parse_list(args.folders) or sorted(p.name for p in root.iterdir() if p.is_dir())
    if not root.exists():
        sys.exit(f"Root not found: {root}")

    problems, checked = [], Counter()
    sums = defaultdict(lambda: defaultdict(float))  # (folder_kind, state, year, level) -> totals
    for folder in folders:
        base = root / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.csv")):
            level, year = describe(path)
            if (year and year not in years) or (level and level not in levels):
                continue
            level, year, rows = check_file(path, problems)
            checked[folder] += 1
            state = path.parent.name if path.parent != base else None
            if folder in ("county-update", "state-update") and state and level:
                kind = "county" if folder == "county-update" else "state"
                for r in rows:
                    try:
                        sums[(kind, state, year, level)][r["Naics"]] += float(r["Establishments"] or 0)
                    except (KeyError, ValueError):
                        pass

    for (kind, state, year, level), county in sums.items():
        if kind != "county":
            continue
        st = sums.get(("state", state, year, level))
        if not st:
            continue
        c_total, s_total = sum(county.values()), sum(st.values())
        if s_total and c_total > s_total * 1.001:
            problems.append(("county_exceeds_state", f"county-update/{state} {year} naics{level}", f"{c_total:,.0f} > {s_total:,.0f}"))
        elif s_total and c_total < s_total * 0.8:
            problems.append(("county_far_below_state", f"county-update/{state} {year} naics{level}", f"{c_total:,.0f} vs {s_total:,.0f}"))

    # Paths relative to root, for readable reports.
    problems = [(code, str(Path(p).relative_to(root)) if str(p).startswith(str(root)) else p, d) for code, p, d in problems]
    counts = Counter(code for code, _, _ in problems)
    errors = sum(n for code, n in counts.items() if code in ERRORS)
    report = {
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root), "years": sorted(years), "levels": sorted(levels),
        "files_checked": dict(checked), "problem_counts": dict(counts.most_common()),
        "errors": errors, "warnings": sum(counts.values()) - errors,
        "problems": [{"code": c, "file": f, "detail": d, "level": "error" if c in ERRORS else "warning"} for c, f, d in problems],
    }
    out = root / "validation"
    out.mkdir(exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=1))
    lines = [f"# NAICS validation report", "", f"Checked {report['checked_at']} by `data-pipeline/industries/naics/qa/validate.py`.", "",
             f"- Files checked: {sum(checked.values()):,} ({', '.join(f'{k} {v}' for k, v in checked.items())})",
             f"- Years: {min(years)}-{max(years)}; levels: {', '.join(map(str, sorted(levels)))}",
             f"- Errors: {errors:,}; warnings: {report['warnings']:,}", "", "| Check | Count | Level |", "|---|---|---|"]
    lines += [f"| {c} | {n:,} | {'error' if c in ERRORS else 'warning'} |" for c, n in counts.most_common()] or ["| none | 0 | |"]
    lines += ["", "## First 50 problems", ""] + [f"- **{c}** `{f}`: {d}" for c, f, d in problems[:50]]
    (out / "report.md").write_text("\n".join(lines) + "\n")

    print(f"Checked {sum(checked.values()):,} files: {errors:,} errors, {report['warnings']:,} warnings")
    for c, n in counts.most_common():
        print(f"  {c}: {n:,}")
    print(f"Report: {out / 'report.md'}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
