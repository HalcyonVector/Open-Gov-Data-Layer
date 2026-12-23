# Open Gov Data Layer: What Did the Government Page Say Before It Was Edited?

Governments publish safety recalls as living web records. Notices get corrected, extended, archived and sometimes deleted, and the public feeds only ever show the latest version. This project collects those feeds, keeps every version of every record, and makes it possible to ask what a dataset looked like on any past date. It starts with 48,742 product recalls and safety alerts from the United States, Canada and the European Union, cleaned into one shared set of fields.

Built with Python, DuckDB and Parquet on open data from the US Consumer Product Safety Commission, the Government of Canada and the EU Safety Gate.

> **What it's for:** a base for studying how official records change. Compare recall timing between countries, find notices that were edited without a new date, or build a model using only what was known on a given day.

**Live dataset, updated daily:** [Sagnik606/open-gov-data-layer on Hugging Face](https://huggingface.co/datasets/Sagnik606/open-gov-data-layer)

![Generated API documentation listing the five endpoints: sources, query, changes, record and asof](docs/screenshots/api-docs.png)

---

## Disclaimer

This is a student project and is not affiliated with any government agency. Do not use it to decide whether a product is safe: check the regulator's own site, which is linked from every record. An edited or missing notice is not evidence of wrongdoing. Agencies correct records for ordinary reasons.

---

## Findings

Numbers are from the collection on 23 December 2026 (UTC). Reproduce the counts with `python analysis/findings.py`; they will move as new notices arrive.

**Notices are edited without a new date.** Canada's feed of 23 December 2026 differs from the previous day's by four new notices and two edited ones. Neither edited notice had a new "Last updated" date:

| Notice | Dated | What changed |
|---|---|---|
| Klean Strip Denatured Alcohol Fuel | 2026-11-24 | A further Amazon.ca seller was added, with a statement that it had not responded to recall requests |
| Health products made by Eco-Med Pharmaceuticals | 2021-12-20 | Marked as archived |

Both versions of each notice are saved in [analysis/evidence](analysis/evidence/canada_2026-12-23.json). Two edits are an example, not a rate. Measuring how often this happens needs months of collection, which is what the daily job is for.

**Old US recalls are being republished.** Eight CPSC recalls carry a publication date more than a year after they were issued. All eight were issued between 25 March and 13 April 1999 and republished between 17 and 23 December 2026. The feed does not say what changed. For seven of them the earlier text was gone before collection began.

The eighth, a recall of novelty lighters (`cpsc_recalls:6276`), was caught with both versions:

| Field | Before | After |
|---|---|---|
| Description | The 1999 press release pasted as one block | A short description of the product |
| Hazard | "Fire & Fire-Related Burn" | A full sentence about the missing child-resistant mechanism |
| Units, remedy, retailers, injuries, photo | Empty | Filled in, including "About 20,000" units |

This looks like an old press release being converted to the current format, not a change to the recall itself. One example cannot show that the other seven were edited for the same reason.

**About a quarter of US recalls point to a Canadian counterpart.** Of 5,761 US recalls issued since 2009, 1,313 (22.8%) link to a Canadian government notice. The share peaked at 35.3% in 2018 and is 12.5% so far in 2026. The number of linked recalls fell from 102 in 2023 to 72 in 2026, while US recalls rose from 324 to 576.

**Most of those links cannot be matched directly.** Of 1,314 links, 836 point to the older healthycanadians.gc.ca site and 82 to an older Transport Canada address, and none of these appear in Canada's current feed. Of the 396 links to the current site, 366 match a notice exactly. Linking the rest needs product matching rather than URLs.

**Barcodes do not link US recalls to EU alerts.** Of 4,020 EU alerts from the past year, 1,837 (45.7%) carry a usable barcode and 3,093 (76.9%) a model number. CPSC gives barcodes for only 458 of its 10,144 recalls, and not one barcode appears on both sides. Matching has to rely on brand, model and description.

**An outdated cache can look like a mass deletion.** Canada's server alternates between today's file and yesterday's. Reading the older copy after the newer one appeared to remove four notices and undo both edits. The collector now compares file dates and refuses the older copy.

---

## Features

### Change history

- Every version of a record is kept, with the period during which it was the current one
- Each version lists the publisher fields that changed
- A list of recent edits and removals shows the text before and after, and can be limited to silent edits, where the publisher's own date did not move
- Deleted records are detected and marked, and their last version stays available
- Any table can be read as it was at a past moment

### Provenance

- Every record carries its source URL, fetch time, licence and the SHA-256 of the exact bytes it came from
- The original bytes are stored, so every table can be rebuilt and checked
- Every answer includes a citation block

### Access

- An HTTP API with five endpoints and generated documentation
- An MCP server with the same five operations, for use from an AI assistant
- Plain Parquet files that open in DuckDB, pandas or polars

---

## Data Source

| Source | Coverage | Records | How it is collected | Licence |
|---|---|---|---|---|
| [US CPSC recalls](https://www.cpsc.gov/Recalls/CPSC-Recalls-Application-Program-Interface-API-Information) | Consumer products, 1973 to today | 10,144 | Daily for recently published records, weekly in full | US public domain |
| [Government of Canada recalls and safety alerts](https://open.canada.ca/data/en/dataset/d38de914-c94c-429b-8ab1-8776c31643e3) | Vehicles, medical devices, food, drugs and consumer products, 1991 to today | 34,578 | Daily in full | [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada) |
| [EU Safety Gate](https://ec.europa.eu/safety-gate-alerts/screen/webReport) | Dangerous non-food products, December 2025 to today | 4,020 | Weekly reports: one year at first, then the last five weeks daily | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) |

Contains information licensed under the Open Government Licence - Canada.

### Cleaning and joining

- All sources map to the same fields: regulator, department, country, title, product names, category, hazard, risk level, model numbers, barcodes, manufacturer countries, related notices and last update. The publisher's original record is kept beside them.
- Canada's feed has no publication date, only "Last updated". `published_at` is left empty for it instead of being filled with a date that means something else. 2,715 Canadian notices have no date at all. When a date filter leaves out undated records, the answer says how many.
- Canada's "Organization" mixes agencies with branches of Health Canada. `regulator` names the agency and `department` keeps the original value.
- EU country names become two-letter codes, and barcodes and model numbers are split into lists.
- Zero-width characters are stripped from Canadian titles, and the `--` placeholder is treated as missing.
- CPSC sometimes answers with a success code and a fake recall whose title is a database error. Those responses are rejected and retried.

---

## Tech Stack

| Area | Tools |
|---|---|
| Collection | Python 3.12, httpx, pydantic |
| Storage | Parquet (pyarrow), zstandard |
| Analysis | DuckDB |
| Access | FastAPI, MCP Python SDK |
| Automation | GitHub Actions, Hugging Face Datasets |
| Quality | pytest, ruff, uv |

---

## Prerequisites

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

No API keys are needed.

---

## Quick Start

```bash
uv sync
uv run ogdl collect                  # download all sources into data/
uv run ogdl status                   # record counts and collector health
uv run python analysis/findings.py   # the numbers quoted above
uv run ogdl serve                    # API at http://127.0.0.1:8000/docs
```

To start from the published history instead of an empty folder, run this in place of `collect`:

```bash
OGDL_HF_REPO=Sagnik606/open-gov-data-layer uv run ogdl pull
```

Some questions to ask the API:

```
/query/recalls?q=battery&filter=country:US&published_after=2026-01-01
/changes?table=recalls&silent=true
/record/cpsc_recalls:6276
/asof?table=recalls&ts=2027-01-01T00:00:00Z&source=canada_recalls
```

To use it from Claude Code, run this in the project folder:

```bash
claude mcp add open-gov-data -- uv run ogdl mcp
```

---

## Project Structure

```
ogdl/
  sources/          one file per source, found automatically
    base.py         what a source must provide
    cpsc_recalls.py
    canada_recalls.py
    eu_safety_gate.py
  http.py           downloads and retries
  collect.py        comparison with stored records, rebuild from raw bytes
  store.py          files on disk and the history view
  query.py          the five read operations
  api.py            HTTP API
  mcp_server.py     MCP server
  publish.py        copy to and from a Hugging Face dataset
analysis/
  findings.py       the queries behind the Findings section
  weekly_report.py  writes weekly.md, the list of recent edits and removals
  evidence/         saved before and after versions of edited notices
tests/              tests and saved sample responses
```

---

## Architecture

```mermaid
flowchart LR
    A[Government feed] --> B[Raw bytes, hashed]
    B --> C{Compare with<br/>stored records}
    C -->|added, changed, removed| D[Change file]
    C -->|same| E[Nothing written]
    D --> F[History view in DuckDB]
    F --> G[HTTP API]
    F --> H[MCP server]
    F --> I[Analysis]
```

**Change files.** Each fetch writes one small Parquet file holding only the records that were added, changed or removed. The current table, the full history and any past state are all computed from these files, so nothing is ever rewritten.

**What counts as a change.** The comparison hashes the publisher's own fields, not the cleaned ones. Improving the cleaning code therefore never looks like a government edit. After such an improvement, `ogdl rebuild <folder>` replays the raw files into new tables.

**Deletions.** Only a full download can show that a record is gone, so incremental fetches never mark anything as removed. A full download that lacks more than 2% of the known records is refused as broken, unless a person has checked and passes `--accept-removals`. The EU source has no full download, so its deletions are not detected.

**Outdated copies.** A file with an older `Last-Modified` date than the one already stored is retried and then refused. The fetch is logged as stale and changes nothing.

**Failures.** Each download is attempted up to four times with growing waits. A source that still fails is logged in the manifest and the others continue.

**Freshness.** A source with no success for two and a half days is reported as stale by `/sources`. The daily job ends with this check and fails when a source is stale, so GitHub emails the owner.

**Automation.** A daily GitHub Actions job restores the published tables, collects, and uploads the new files to a Hugging Face dataset. It stays off until the repository variable `OGDL_HF_REPO` and the secret `HF_TOKEN` are set. Set the variable `OGDL_CONTACT` to an address that publishers can write to; it is sent in the User-Agent.

**Weekly report.** Every Monday a second job writes [analysis/weekly.md](analysis/weekly.md), a list of the notices edited or removed in the past week, and commits it. The regular commit also keeps GitHub from pausing the schedules, which it does after 60 days without repository activity.

**Adding a source.** Create one file in `ogdl/sources/` with a class that says how to fetch and how to map a record, and save a sample response in `tests/fixtures/<name>.json`.

---

## Testing

```bash
uv run pytest
uv run ruff check .
```

The tests use saved sample responses and a simulated publisher, and make no network requests. They cover edits, deletions, restored records, truncated downloads, outdated cached copies, retries, past states, citations on every endpoint, the MCP tools, and rebuilding identical tables from the raw files.

---

## Honest Limitations

- History starts when collection starts. Edits made before that cannot be recovered, and `/asof` returns nothing for earlier dates.
- Times show when a change was seen, not when it was made. With a daily job the difference can be up to a day, and an edit reversed within the day is missed.
- A CPSC edit that does not move its publication date is only seen by the weekly full download.
- Canada's feed gives no model numbers, barcodes or publication dates, so recall timing against the other sources cannot be measured from these fields alone.
- The Canadian link counts rely on CPSC filling in its related notices field. A missing link does not mean the product was not recalled in Canada.
- Whether an edit is silent can only be judged where the publisher gives an update date. The EU weekly reports do not.
- EU coverage starts in December 2025, although reports exist back to 2005.

---

## Suggested Future Features

- openFDA and NHTSA recalls, and older EU reports
- Economic data with past vintages from ALFRED and the OECD
- A study of how often, and how soon, notices are edited, once several months are collected

---

## Author

**Sagnik**

GitHub: [@HalcyonVector](https://github.com/HalcyonVector)

---

## License

MIT License. See [LICENSE](./LICENSE). Collected data stays under each publisher's licence, listed under Data Source.
