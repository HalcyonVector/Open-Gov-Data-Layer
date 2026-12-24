"""Writes the data behind the web page: web/public/data.json (shown) and web/public/recent.json (searched)."""

import difflib
import html
import json
import re
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ogdl.config import data_dir
from ogdl.query import Layer
from ogdl.sources import SOURCES
from ogdl.store import Store

ROOT = Path(__file__).parents[1]
OUT = ROOT / "web" / "public"
EVIDENCE = ROOT / "analysis" / "evidence" / "canada_2026-12-23.json"

NAMES = {
    "canada_recalls": ("Canada", "All product types"),
    "us_fda_food": ("United States, food", "Food and Drug Administration"),
    "france_rappelconso": ("France", "RappelConso"),
    "cpsc_recalls": ("United States, products", "Consumer Product Safety Commission"),
    "eu_safety_gate": ("European Union", "Safety Gate"),
    "uk_product_safety": ("United Kingdom, products", "Office for Product Safety and Standards"),
    "uk_food_alerts": ("United Kingdom, food", "Food Standards Agency"),
    "india_bis_recalls": ("India", "Bureau of Indian Standards"),
}

#: The candle recall whose rewrite gave out another company's number, and the recall that number is from.
CANDLES, LIGHTERS = "cpsc_recalls:6277", "cpsc_recalls:6276"

CONTEXT_WORDS = 6
#: Longer cut or added passages are shortened in the middle.
LONGEST_PASSAGE = 24
#: Products written into the page itself; the rest load after it.
FIRST_SHELVES = 48
#: Fields that only record the edit itself.
BOOKKEEPING = {"LastPublishDate", "public_timestamp", "modified", "numero_version"}

CODES = """
CREATE TABLE matched_codes AS
SELECT DISTINCT source, record_id, published_at::DATE AS day, payload->>'title' AS title,
       payload->>'url' AS url, ltrim(barcode, '0') AS gtin
FROM (SELECT *, unnest(from_json(payload->'barcodes', '["VARCHAR"]')) AS barcode FROM history WHERE valid_to IS NULL)
WHERE length(ltrim(barcode, '0')) BETWEEN 11 AND 14
"""


def plain(value: Any) -> str:
    """Publisher values as readable text. Lists of named items become their names."""
    if value is None or value == [] or value == "":
        return ""
    if isinstance(value, list):
        return "; ".join(part for part in map(plain, value) if part)
    if isinstance(value, dict):
        named = [value[k] for k in ("Name", "NumberOfUnits", "URL", "Caption", "label", "title") if value.get(k)]
        return " / ".join(map(plain, named)) if named else "; ".join(filter(None, map(plain, value.values())))
    text = re.sub(r"<[^>]+>", " ", html.unescape(str(value)))
    return " ".join(text.replace("\u200b", "").replace("\ufffd", "'").split())


def compare(before: str, after: str, context: int | None = CONTEXT_WORDS) -> list[list[str]]:
    """Word-level differences as [kind, text], where kind is same, cut, added or gap (skipped text)."""
    old, new = before.split(), after.split()
    parts: list[list[str]] = []
    # A word that only gained or lost quote marks counts as the same word.
    keys = [[word.strip("\"'“”") or word for word in words] for words in (old, new)]
    blocks = difflib.SequenceMatcher(None, *keys, autojunk=False).get_opcodes()
    for number, (kind, a, b, c, d) in enumerate(blocks):
        if kind == "equal":
            words = new[c:d]
            first, last = number == 0, number == len(blocks) - 1
            if context is None or len(words) <= context * 2:
                parts.append(["same", " ".join(words)])
                continue
            if not first:
                parts.append(["same", " ".join(words[:context])])
            parts.append(["gap", ""])
            if not last:
                parts.append(["same", " ".join(words[-context:])])
            continue
        for label, words in (("cut", old[a:b]), ("added", new[c:d])):
            if context is not None and len(words) > LONGEST_PASSAGE:
                half = LONGEST_PASSAGE // 2
                parts += [[label, " ".join(words[:half])], ["gap", ""], [label, " ".join(words[-half:])]]
            elif words:
                parts.append([label, " ".join(words)])
    return parts


def split_joined(text: str) -> str:
    """Canada's feed drops the line breaks, gluing a sentence to the next heading."""
    return re.sub(
        r"(?<=[a-z\)])\.(?=[A-Z])|(?<=[a-z\)])(?=(?:Consumers|The product|For more|Please|Fastmedia) )", ". ", text
    )


#: The order in which a printed notice would give these; other fields follow, body text first.
FIRST_FIELDS = ("Title", "Description", "ConsumerContact")


def edit(record_id: str, title: str, url: str, seen: str, silent: bool, fields: dict[str, dict]) -> dict[str, Any]:
    order = {name: i for i, name in enumerate(FIRST_FIELDS)}
    rows = []
    for name, values in sorted(fields.items(), key=lambda item: order.get(item[0], len(order))):
        if name in BOOKKEEPING:
            continue
        before, after = plain(values["before"]), plain(values["after"])
        if before != after:
            label = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", name).capitalize()
            rows.append({"name": label, "parts": compare(before, after)})
    source, _, native_id = record_id.partition(":")
    return {
        "source": source, "id": native_id, "title": plain(title), "url": url, "seen": seen[:10], "silent": silent,
        "dated": None, "updated": None, "fields": rows,
    }  # fmt: skip


def captured(layer: Layer, con: Any) -> list[dict[str, Any]]:
    dates = """
        SELECT published_at::DATE::VARCHAR, payload->>'last_updated' FROM history
        WHERE record_id = ? AND valid_to IS NULL"""
    edits = []
    for c in layer.changes("recalls", limit=60)["changes"]:
        if c["change"] == "changed":
            entry = edit(c["record_id"], c["title"], c["url"], str(c["seen_at"]), c["silent"], c["fields"])
            entry["dated"], updated = con.execute(dates, [c["record_id"]]).fetchone() or (None, None)
            entry["updated"] = updated[:10] if updated else None
            edits.append(entry)
    saved = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    for pair in saved["edits"]:
        old, new = pair["before"], pair["after"]
        fields = {k: {"before": split_joined(old[k]), "after": split_joined(new[k])} for k in new if old[k] != new[k]}
        if "Archived" in fields:
            fields = {"Status": {"before": "Active", "after": "Archived"}}
        silent = old["Last updated"] == new["Last updated"]
        built = saved["after"]["feed_built_at"]
        entry = edit(f"canada_recalls:{new['NID']}", new["Title"], new["URL"], built, silent, fields)
        edits.append(entry | {"updated": new["Last updated"]})
    return sorted((e for e in edits if e["fields"]), key=lambda e: e["seen"], reverse=True)


def candles(con: Any, checked: datetime) -> dict[str, Any]:
    """Both versions of the candle recall's contact line, and whether the wrong one is still published."""
    query = "SELECT payload->'original', valid_from FROM history WHERE record_id = ? ORDER BY valid_from"
    versions = [(json.loads(p), seen) for p, seen in con.execute(query, [CANDLES]).fetchall()]
    lighters = json.loads(con.execute(query, [LIGHTERS]).fetchall()[-1][0])
    old = plain(versions[0][0]["Description"])
    wrong = next(i for i, (record, _) in enumerate(versions) if "Kikkerland" in (record["ConsumerContact"] or ""))
    contact = versions[wrong][0]["ConsumerContact"]
    fixed = next((seen for record, seen in versions[wrong:] if record["ConsumerContact"] != contact), None)
    return {
        "before": re.search(r"For more information, consumers should call .*", old).group(0),
        "after": contact,
        "same_as_lighters": contact == lighters["ConsumerContact"],
        "units": versions[wrong][0]["Products"][0]["NumberOfUnits"],
        "hazard": plain(versions[wrong][0]["Hazards"]),
        "url": versions[-1][0]["URL"],
        "lighters_url": lighters["URL"],
        "seen": f"{versions[wrong][1]:%Y-%m-%d}",
        "published": versions[wrong][0]["LastPublishDate"][:10],
        "checked": f"{checked:%Y-%m-%d}",
        "fixed": f"{fixed:%Y-%m-%d}" if fixed else None,
    }


def holdings(con: Any) -> list[dict[str, Any]]:
    query = """
        SELECT source, year(coalesce(published_at, try_cast(payload->>'last_updated' AS DATE))) AS year, count(*)
        FROM history WHERE valid_to IS NULL GROUP BY ALL ORDER BY ALL"""
    years: dict[str, dict[int | None, int]] = {}
    for source, year, count in con.execute(query).fetchall():
        years.setdefault(source, {})[year] = count
    rows = [
        {
            "id": source, "name": NAMES[source][0], "agency": NAMES[source][1], "total": sum(counts.values()),
            "undated": counts.get(None, 0), "years": [[y, n] for y, n in counts.items() if y],
            "home": SOURCES[source].homepage,
        }
        for source, counts in years.items()
    ]  # fmt: skip
    return sorted(rows, key=lambda row: -row["total"])


def pairs(con: Any) -> list[dict[str, Any]]:
    """UK notices whose barcode is also in a French notice, with the first date in each country."""
    rows = con.execute("""
        SELECT uk.title, uk.url, uk.day, arg_min(fr.url, fr.day), min(fr.day)
        FROM matched_codes uk JOIN matched_codes fr USING (gtin)
        WHERE uk.source = 'uk_product_safety' AND fr.source = 'france_rappelconso'
        GROUP BY uk.record_id, uk.title, uk.url, uk.day ORDER BY min(fr.day) - uk.day, uk.title""").fetchall()
    clean = lambda t: re.sub(r"\s*\([\d\-, and]+\)\s*$|^Product (Recall|Safety Report):\s*", "", t.strip()).strip()  # noqa: E731
    return [
        {"title": clean(clean(t)), "uk": str(uk), "fr": str(fr), "days": (fr - uk).days, "url": url, "fr_url": fr_url}
        for t, url, uk, fr_url, fr in rows
    ]


def fda_delay(con: Any) -> list[list[float]]:
    """Median days by year. A year counts once it has 200 reports, so January does not rest on a handful."""
    query = """
        SELECT year(published_at), median(date_diff('day', (payload->>'recall_started')::DATE, published_at::DATE))
        FROM history WHERE valid_to IS NULL AND source = 'us_fda_food' AND payload->>'recall_started' IS NOT NULL
        GROUP BY 1 HAVING count(*) >= 200 ORDER BY 1"""
    return [list(row) for row in con.execute(query).fetchall()]


#: Aisles of the shop, by the words that name a danger. The danger named first decides.
AISLES = {
    "Fire and burns": r"fire|burn|ignit|overheat|explo|smoke|scald",
    "Swallowing and poison": r"ingest|swallow|poison|toxic|lead ",
    "Choking and trapping": r"chok|suffoc|asphyx|strang|entrap|breathing|obstruct",
    "Falls and crashes": r"fall|tip-over|tip over|crash|collaps|collision",
    "Drowning": r"drown",
    "Cuts and shocks": r"lacerat|cut |amputat|shock|electrocut|impact|projectile",
}


def aisle(hazard: str) -> str:
    """The danger a notice names first, looking at what the product poses before how it fails."""
    text = hazard.lower()
    for part in (text.partition("posing")[2], text):
        found = [(m.start(), name) for name, words in AISLES.items() if (m := re.search(words, part))]
        if found:
            return min(found)[1]
    return "Other dangers"


def shelf(con: Any, now: datetime) -> list[dict[str, Any]]:
    """The past year's US product recalls that come with a photo."""
    query = """
        SELECT native_id, published_at::DATE::VARCHAR, payload->'original' FROM history
        WHERE valid_to IS NULL AND source = 'cpsc_recalls' AND published_at >= ?
          AND json_array_length(payload->'original'->'Images') > 0 ORDER BY published_at DESC, native_id"""
    items = []
    for native_id, day, original in con.execute(query, [now - timedelta(days=365)]).fetchall():
        record = json.loads(original)
        first = {k: plain((record[k] or [{}])[0].get("Name")) for k in ("Products", "Hazards", "Injuries", "Remedies")}
        units = plain((record["Products"] or [{}])[0].get("NumberOfUnits"))
        items.append(
            {
                "id": native_id, "day": day, "name": first["Products"] or plain(record["Title"]),
                "aisle": aisle(first["Hazards"]), "hazard": first["Hazards"], "injuries": first["Injuries"],
                "remedy": first["Remedies"], "units": units, "url": record["URL"], "photo": record["Images"][0]["URL"],
            }
        )  # fmt: skip
    return items


def stock(items: list[dict[str, Any]], photos: dict[str, dict]) -> list[dict[str, Any]]:
    """Add the prepared photos, with a full picture after every three cut-out products while both last.

    The most colourful products fill the first shelves, because a shop dresses its window. The rest are newest first.
    """
    ready = [item | photos[item["photo"]] for item in items if item["photo"] in photos]
    window = {id(item) for item in sorted(ready, key=lambda item: -item["vivid"])[:FIRST_SHELVES]}
    ready.sort(key=lambda item: id(item) not in window)
    cuts, prints = ([i for i in ready if i["cut"] is kind] for kind in (True, False))
    mixed = []
    while cuts or prints:
        mixed += cuts[:3] + prints[:1]
        cuts, prints = cuts[3:], prints[1:]
    return [{k: v for k, v in item.items() if k not in ("photo", "vivid")} for item in mixed]


def recent(con: Any, now: datetime) -> dict[str, Any]:
    query = """
        SELECT source, payload->>'title', coalesce(published_at::DATE, try_cast(payload->>'last_updated' AS DATE)) AS d,
               payload->>'url', payload->>'hazard'
        FROM history WHERE valid_to IS NULL AND d >= ? ORDER BY d DESC, record_id"""
    order = list(NAMES)
    since = (now - timedelta(days=365)).date()
    rows = [
        [
            order.index(source),
            textwrap.shorten(plain(title), 140, placeholder="…"),
            str(day),
            url,
            textwrap.shorten(plain(hazard), 110, placeholder="…"),
        ]
        for source, title, day, url, hazard in con.execute(query, [since]).fetchall()
    ]
    return {"since": str(since), "sources": [NAMES[s][0] for s in order], "rows": rows}


def build(store: Store, now: datetime) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    layer = Layer(store)
    checked = max(f.fetched_at for f in store.fetches("cpsc_recalls") if f.status == "ok")
    with store.connect("recalls") as con:
        con.execute(CODES)
        search = recent(con, now)
        page = {
            "built": f"{now:%Y-%m-%d}",
            "candles": candles(con, checked),
            "edits": captured(layer, con),
            "holdings": holdings(con),
            "pairs": pairs(con),
            "fda_delay": fda_delay(con),
            "recent": {"since": search["since"], "count": len(search["rows"])},
        }
        items = shelf(con, now)
    return page, search, items


def main() -> None:
    # Pillow is only installed for building the page, so it is not needed to import this module.
    from analysis.photos import prepare_all

    page, search, items = build(Store(data_dir()), datetime.now(UTC))
    OUT.mkdir(parents=True, exist_ok=True)
    photos = prepare_all([item["photo"] for item in items], OUT / "photos")
    goods = stock(items, photos)
    page["shelf"] = goods[:FIRST_SHELVES]
    page["aisles"] = [[name, sum(g["aisle"] == name for g in goods)] for name in [*AISLES, "Other dangers"]]
    print(f"{len(goods)} of {len(items)} products have a usable photo")
    for name, content in (("data.json", page), ("recent.json", search), ("shelf.json", goods)):
        text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        (OUT / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"{name}: {len(text) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
