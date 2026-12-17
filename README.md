# Research Reference Checker

Research Reference Checker is a local review tool for academic reference lists.
It helps you spot incomplete references, warning-list matches, missing journal details,
and other issues before submission, supervision, or internal review.

## What it does

The app can:
- review one reference per line in a Streamlit interface
- flag matches against bundled journal and publisher warning lists
- expand abbreviated journal titles before matching
- optionally check whether a parsed journal is listed in DOAJ
- optionally add a Norwegian register search link
- let users keep a local custom watchlist in `data/custom_watchlist.csv`
- triage registry candidates in a manual review queue and export reviewer decisions
- export review results to CSV or Excel

Important:
- a match is a warning signal, not a verdict
- `No registry match` is not a clearance result
- `Not listed in DOAJ` is not a verdict by itself
- the tool supports review and does not replace subject expertise or policy

## For end users

This repository is the source version of the project.
If you publish a packaged Windows release separately, end users do not need Python or an IDE.

See [USER_QUICKSTART.md](./USER_QUICKSTART.md) for the short handout version.

## Run from source

You need a full checkout (or GitHub's **Download ZIP**) and Python 3.11+.
The required registry and abbreviation files are included; no API key or data
rebuild is needed. Run the commands below from the extracted repository root.

On Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe run_app.py
```

On macOS or Linux:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python run_app.py
```

The app runs locally. If your browser does not open automatically, open the
local URL printed in the terminal. Click **Load sample**, turn off **DOAJ lookup**
to try the bundled checks without an external request, then click
**Review references**.

## Manual review queue

After **Review references**, open **Manual review queue** to inspect a candidate,
its matched text, source and reason. **Exact match** means direct equality
between a parsed name and a listed name after normalization, with no detected
type/domain conflict. **Possible match** covers similar names, aliases,
abbreviations, domains, raw-text mentions and detected conflicts.
**Not verified** means no candidate was produced; the reason distinguishes
checks that found no candidate from checks that were disabled or unavailable.
These statuses are about list matching, not article existence, quality, or
publisher legitimacy.

Use **Confirm match** or **Dismiss match** for a specific candidate; this never
edits the registries or changes the match evidence. Different candidate records
and duplicate references are reviewed separately. **Download review queue CSV**
includes all queue entries with their evidence and decisions, regardless of
filters. Download before running another check or closing the session; decisions
are not stored on disk by the app.

## Demo helpers

The repo includes helper scripts for demo prep:

```powershell
.\scripts\prepare_demo.ps1
.\scripts\run_demo.ps1
```

`prepare_demo.ps1`:
- creates `.venv` if missing
- installs the project in editable mode, with test dependencies unless `-SkipTests` is used
- uses the bundled data by default; pass `-RebuildData` only when refreshing the datasets from their online sources
- runs tests unless `-SkipTests` is used

`run_demo.ps1` launches the local app, or prints the launch command with `-NoLaunch`.

For a presenter checklist, see [DEMO_RUNBOOK.md](./DEMO_RUNBOOK.md).

## CLI usage

The project also includes a CLI entrypoint for manuscript files:

```powershell
.\.venv\Scripts\python.exe -m reference_checker.cli your_manuscript.docx --json-output results.json
```

Optional outputs include:
- `--updated-docx`
- `--bibtex-output`
- `--ris-output`
- `--endnote-output`

Supported manuscript parsing depends on the file containing a references section such as:
- `References`
- `Reference List`
- `Bibliography`
- `Works Cited`
- `Literature Cited`

## Data and local files

Bundled project data includes:
- warning-list CSVs in the project root and `data/`
- abbreviation datasets in `data/abbr_to_full.json` and `data/abbr_to_full.sqlite`
- an enriched registry file in `data/predatory_db_v7_with_norwegian_levels_enriched.csv`

User-generated local data:
- custom watchlist entries are stored in `data/custom_watchlist.csv`

External data/services used by the project:
- DOAJ API for journal listing checks
- warning-list data collected from `predatoryjournals.org`
- abbreviation sources used by `scripts/build_journal_abbreviation_db.py`

## Project structure

- `app.py`: Streamlit user interface
- `run_app.py`: local launcher for the web app
- `src/reference_checker/`: core parsing, matching, validation, export, and CLI logic
- `scripts/build_journal_abbreviation_db.py`: abbreviation/enrichment data builder
- `data/`: generated and bundled data assets
- `tests/`: automated tests

## Developer validation

Install the test extra, then run the suite from the repository root
(use `.venv/bin/python` on macOS/Linux):

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q tests --ignore-glob=pytest-cache-files-*
```

Rebuild abbreviation/enrichment data:

```powershell
.\.venv\Scripts\python.exe scripts\build_journal_abbreviation_db.py
```

## Troubleshooting

App does not start:
- run `.\.venv\Scripts\python.exe run_app.py`
- if a packaged build fails, check `ReferenceChecker.log` next to the launcher

Warning-list files not found:
- keep the bundled `data/` folder next to `ReferenceChecker.exe`

No references detected:
- use one full reference per line in the web app
- for CLI parsing, make sure the manuscript includes a references heading

PowerShell script blocked:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare_demo.ps1
```
