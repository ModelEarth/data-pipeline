# Agent Guidance

This file provides guidance when working in `data-pipeline/industries/naics`.

## Overview

Use `annual.py` for all NAICS pulls. It supports:
- Scopes: `zip`, `county`, `state`, `country`, or `all`
- Multiple scopes: comma-separated in `config.yaml` or `--scope`
- NAICS level filtering: `--naics-level <level>` or `all`
- Default to a use a 30-minute runtime per leg.

ZIP scope uses ZBP for years ≤ 2018 and CBP for 2019+.

County, state and country scopes read Census County Business Patterns from
`--source`:
- `bulk`: the yearly CBP files at www2.census.gov (no key; cached in `cache/`). Default in `config.yaml`.
- `api`: the Census API, which now requires `API_KEY`.
- `auto`: `api` when a key is set, else `bulk`.

Census publishes CBP about 18 months after the reference year: 2023 is the
latest as of October 2026. Asking for a later year prints that it isn't
published yet and leaves the folder's results file unchanged.

## Checks and publishing (qa/)

After a run, check and publish with the `qa/` scripts (or `manage_pipelines.py chain naics_validate`):

```bash
python qa/validate.py          # every naics2 file has 31, 44, 48; codes, duplicates, county vs state sums
python qa/publish.py           # copy validated *-update files to the published counties/, states/, country/ names
```

`validate.py` exits 1 on errors, so a chain stops before publishing. Its
report is at `community-data/industries/naics/US/validation/report.md`.

Past bug, now fixed: level 2 used to filter codes by string length, which
dropped the range sectors 31-33 (manufacturing), 44-45 (retail) and 48-49
(transportation). They are written as 31, 44 and 48.

## Common Commands

```bash
python annual.py
python annual.py 2023 --scope county
python annual.py 2023 --scope state,country
python annual.py 2018 --scope zip --naics-level all
python annual.py 2016,2017,2018,2019,2020,2021,2022,2023 --scope county,state,country --source bulk
```

## For Openai Codex, users will need to grant permission in their .codex/config.toml file for the CLI to access external APIs. Check that this is already set when initially reading these guidelines if you are Openai Codex.

[sandbox_workspace_write]
network_access = true

## Config

`annual.py` reads defaults from `config.yaml` when CLI params are not provided. CLI args always override config values.

Key fields:
- `YEAR`
- `NAICS_LEVEL` (use `all` for multiple levels)
- `STATE` (optional)
- `OUTPUT_PATH`
- `API_KEY` (optional; for rate limits)
- `SOURCE.selected` (`bulk`, `api` or `auto`)
- `SCOPE.selected` (single or comma-separated)

Local state FIPS file: `state-fips.csv`

## Environment

```bash
python3 -m venv env
source env/bin/activate
python -m pip install --upgrade pip
pip install "numpy<2" pandas pyarrow requests pyyaml
```
