"""Prints the numbers quoted in the README's Findings section, from the collected tables.

Run after `ogdl collect`:  python analysis/findings.py
"""

import json
from pathlib import Path

from ogdl.config import data_dir
from ogdl.query import Layer
from ogdl.store import Store

EVIDENCE = Path(__file__).parent / "evidence"

NOTICES = """
CREATE TEMP TABLE us AS
SELECT record_id, payload->>'title' AS title, published_at::DATE AS issued,
       try_cast(payload->>'last_updated' AS DATE) AS updated,
       from_json(payload->'related_notice_urls', '["VARCHAR"]') AS links
FROM history WHERE valid_to IS NULL AND source = 'cpsc_recalls';

CREATE TEMP TABLE ca AS
SELECT record_id, payload->>'title' AS title, payload->>'regulator' AS regulator, payload->>'department' AS department,
       rtrim(payload->>'url', '/') AS url, try_cast(payload->>'last_updated' AS DATE) AS updated
FROM history WHERE valid_to IS NULL AND source = 'canada_recalls';

CREATE TEMP TABLE eu AS
SELECT record_id, payload->>'title' AS title, payload->>'country' AS country, published_at::DATE AS issued,
       payload->>'risk_level' AS risk_level, payload->>'category' AS category,
       from_json(payload->'model_numbers', '["VARCHAR"]') AS models,
       from_json(payload->'barcodes', '["VARCHAR"]') AS barcodes
FROM history WHERE valid_to IS NULL AND source = 'eu_safety_gate';

-- Barcodes as 14 digits, so a US 12-digit UPC and a European 13-digit EAN can be compared.
CREATE TEMP TABLE codes AS
SELECT source, record_id, payload->>'title' AS title, published_at::DATE AS issued,
       lpad(code, 14, '0') AS gtin
FROM (
    SELECT *, regexp_replace(unnest(from_json(payload->'barcodes', '["VARCHAR"]')), '[^0-9]', '', 'g') AS code
    FROM history WHERE valid_to IS NULL
)
WHERE length(code) BETWEEN 12 AND 14;

-- One row per link from a US recall to a Canadian government notice.
CREATE TEMP TABLE links AS
SELECT record_id, issued, rtrim(link, '/') AS link
FROM (SELECT record_id, issued, unnest(links) AS link FROM us)
WHERE regexp_matches(link, '^https?://([^/]+\\.)?(canada|gc)\\.ca/');
"""

QUESTIONS = {
    "Notices by source": """
        SELECT 'US CPSC' AS source, count(*) AS notices, min(issued) AS first_date, max(issued) AS last_date,
               count(*) - count(issued) AS undated FROM us
        UNION ALL
        SELECT 'Canada', count(*), min(updated), max(updated), count(*) - count(updated) FROM ca
        UNION ALL
        SELECT 'EU Safety Gate', count(*), min(issued), max(issued), count(*) - count(issued) FROM eu""",
    "Canadian notices by regulator": """
        SELECT regulator, count(*) AS notices FROM ca GROUP BY 1 ORDER BY 2 DESC""",
    "US recalls that link to a Canadian notice, by year": """
        SELECT year(issued) AS year, count(*) AS us_recalls,
               count(*) FILTER (record_id IN (SELECT record_id FROM links)) AS linked,
               round(100.0 * linked / us_recalls, 1) AS percent
        FROM us WHERE year(issued) >= 2009 GROUP BY 1 ORDER BY 1""",
    "Same, all years since 2009": """
        SELECT count(*) AS us_recalls, count(*) FILTER (record_id IN (SELECT record_id FROM links)) AS linked,
               round(100.0 * linked / us_recalls, 1) AS percent FROM us WHERE year(issued) >= 2009""",
    "Where those links point, and how many match a notice in Canada's feed": """
        SELECT split_part(link, '/', 3) AS host, count(*) AS links,
               count(*) FILTER (link IN (SELECT url FROM ca)) AS found_in_feed
        FROM links GROUP BY 1 ORDER BY 2 DESC""",
    "Old US recalls republished more than a year later": """
        SELECT record_id, issued, updated, title
        FROM us WHERE updated > issued + INTERVAL 1 YEAR ORDER BY updated DESC""",
    "US recalls by days between issue and last publication": """
        SELECT count(*) FILTER (updated = issued) AS same_day, count(*) FILTER (updated > issued) AS later,
               count(*) FILTER (updated > issued + INTERVAL 30 DAY) AS over_30_days,
               count(*) FILTER (updated < issued) AS earlier FROM us""",
    "EU alerts with a usable match key": """
        SELECT count(*) AS alerts, count(*) FILTER (len(models) > 0) AS with_model,
               count(*) FILTER (record_id IN (SELECT record_id FROM codes)) AS with_barcode,
               count(*) FILTER (risk_level = 'Serious risk') AS serious FROM eu""",
    "EU alerts by category": "SELECT category, count(*) AS alerts FROM eu GROUP BY 1 ORDER BY 2 DESC LIMIT 6",
    "EU alerts by notifying country": "SELECT country, count(*) AS alerts FROM eu GROUP BY 1 ORDER BY 2 DESC LIMIT 6",
    "Same barcode in a US recall and an EU alert": """
        SELECT us.record_id AS us_record, us.issued AS us_date, eu.record_id AS eu_record, eu.issued AS eu_date,
               us.title AS us_title, eu.title AS eu_title
        FROM codes us JOIN codes eu USING (gtin)
        WHERE us.source = 'cpsc_recalls' AND eu.source = 'eu_safety_gate' ORDER BY eu.issued""",
    "Versions seen by this layer": """
        SELECT source, count(*) AS versions, count(DISTINCT record_id) AS records FROM history GROUP BY 1 ORDER BY 1""",
}


def print_changes(layer: Layer) -> None:
    """Edits and removals since collection began. This is the part that grows with time."""
    print("\nEdits and removals seen by this layer\n  source | change | count | silent")
    for row in layer.changes("recalls", limit=1)["summary"] or ["none yet"]:
        print("  " + (" | ".join(str(v) for v in row.values()) if isinstance(row, dict) else row))


def print_evidence() -> None:
    """The two edits caught during development, from the saved before and after records."""
    for path in sorted(EVIDENCE.glob("*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        times = saved["before"]["feed_built_at"], saved["after"]["feed_built_at"]
        print(
            f"\nSaved edits, feed of {times[0]} against feed of {times[1]}\n"
            "  notice | last updated before | after | fields changed"
        )
        for edit in saved["edits"]:
            old, new = edit["before"], edit["after"]
            fields = ", ".join(k for k in new if old[k] != new[k])
            print(f"  {new['NID']} | {old['Last updated']} | {new['Last updated']} | {fields}")


def main() -> None:
    store = Store(data_dir())
    with store.connect("recalls") as con:
        con.execute(NOTICES)
        for question, sql in QUESTIONS.items():
            table = con.sql(sql).to_arrow_table()
            print(f"\n{question}\n  " + " | ".join(table.column_names))
            for row in table.to_pylist():
                print("  " + " | ".join(str(v) for v in row.values()))
    print_changes(Layer(store))
    print_evidence()


if __name__ == "__main__":
    main()
