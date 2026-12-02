"""Shared settings and helpers for the NAICS QA scripts."""

import argparse
import csv
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RANGE_SECTORS = {"31", "44", "48"}  # 31-33, 44-45, 48-49


def load_config():
    path = HERE / "config.yaml"
    config = {}
    if not path.exists():
        return config
    try:
        import yaml
        return yaml.safe_load(path.read_text()) or {}
    except ImportError:
        # Flat KEY: value lines are all this config uses.
        for line in path.read_text().splitlines():
            m = re.match(r"^([A-Z_]+):\s*(.*?)\s*$", line)
            if m:
                config[m.group(1)] = m.group(2)
        return config


def parse_years(value):
    years = []
    for part in str(value).split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            years += list(range(int(a), int(b) + 1))
        elif part:
            years.append(int(part))
    return years


def parse_list(value):
    return [p.strip() for p in str(value).split(",") if p.strip()]


def common_args(description):
    config = load_config()
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--root", default=config.get("ROOT", "../../../../community-data/industries/naics/US"),
                    help="community-data/industries/naics/US folder")
    ap.add_argument("--years", default=str(config.get("YEARS", "2016-2023")), help="e.g. 2016-2023 or 2021,2023")
    ap.add_argument("--levels", default=str(config.get("LEVELS", "2,4,6")))
    ap.add_argument("--folders", default=str(config.get("FOLDERS", "")))
    return ap, config


def resolve_root(root):
    path = Path(root)
    return path if path.is_absolute() else (HERE / path).resolve()


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


LEVEL_RE = re.compile(r"naics(\d)")
YEAR_RE = re.compile(r"(\d{4})\.csv$")


def describe(path):
    """(level, year) from a NAICS output filename."""
    name = os.path.basename(path)
    lm, ym = LEVEL_RE.search(name), YEAR_RE.search(name)
    return (int(lm.group(1)) if lm else None, int(ym.group(1)) if ym else None)
