"""
Publish annual.py outputs under the published file names that pages, maps and
models read (localsite/js/naics.js reads country/), after checking each file.

    county-update/GA/US-GA-naics2-county-2021.csv -> counties/GA/US-GA-census-naics2-counties-2021.csv
    state-update/GA/US-GA-naics2-2021.csv         -> states/GA/US-GA-census-naics2-2021.csv
    country-update/US-naics2-country-2021.csv     -> country/US-census-naics2-2021.csv (State -> 2-digit Fips)

A file is published only when it passes the same checks as validate.py
(level-2 files must include sectors 31, 44 and 48). Unchanged files are
skipped, so reruns only touch what changed.

    python publish.py
    python publish.py --years 2023 --dry-run
"""

import csv
import io
import sys
from pathlib import Path

from common import HERE, RANGE_SECTORS, common_args, describe, parse_list, parse_years, read_rows, resolve_root


def state_fips():
    with open(HERE.parent / "state-fips.csv", newline="") as f:
        return {r["State"]: r["FIPS"].zfill(2) for r in csv.DictReader(f)}


def render(fields, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def main():
    ap, config = common_args(__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", default=str(config.get("DRY_RUN", "false")).lower() == "true")
    args = ap.parse_args()
    root = resolve_root(args.root)
    years, levels = set(parse_years(args.years)), {int(l) for l in parse_list(args.levels)}
    fips = state_fips()
    plan = []
    for path in sorted((root / "county-update").glob("*/US-*-naics*-county-*.csv")):
        st = path.parent.name
        level, year = describe(path)
        plan.append((path, root / "counties" / st / f"US-{st}-census-naics{level}-counties-{year}.csv", None))
    for path in sorted((root / "state-update").glob("*/US-*-naics*-*.csv")):
        st = path.parent.name
        level, year = describe(path)
        plan.append((path, root / "states" / st / f"US-{st}-census-naics{level}-{year}.csv", None))
    for path in sorted((root / "country-update").glob("US-naics*-country-*.csv")):
        level, year = describe(path)
        plan.append((path, root / "country" / f"US-census-naics{level}-{year}.csv", "state_to_fips"))

    written = skipped = refused = 0
    for src, dest, transform in plan:
        level, year = describe(src)
        if year not in years or level not in levels:
            continue
        fields, rows = read_rows(src)
        if level == 2 and RANGE_SECTORS - {r.get("Naics") for r in rows}:
            print(f"  refused (missing sectors): {src.relative_to(root)}")
            refused += 1
            continue
        if transform == "state_to_fips":
            rows = [{"Fips": fips.get(r["State"], r["State"]), **{k: v for k, v in r.items() if k != "State"}} for r in rows]
            fields = ["Fips"] + [f for f in fields if f != "State"]
        text = render(fields, rows)
        if dest.exists() and dest.read_text() == text:
            skipped += 1
            continue
        print(f"  {'would write' if args.dry_run else 'wrote'} {dest.relative_to(root)}")
        if not args.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
        written += 1
    print(f"{'Would publish' if args.dry_run else 'Published'} {written} files; {skipped} unchanged; {refused} refused")
    sys.exit(1 if refused else 0)


if __name__ == "__main__":
    main()
