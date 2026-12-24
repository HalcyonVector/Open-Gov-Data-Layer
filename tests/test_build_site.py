from analysis.build_site import NAMES, aisle, compare, edit, plain, stock
from ogdl.sources import SOURCES


def text(parts, *kinds):
    return " ".join(part for kind, part in parts if kind in kinds and part)


def test_compare_rebuilds_both_versions():
    before, after = "call Calvin Klein at 470-4477 anytime", "call Kikkerland at 869-1105 anytime"
    parts = compare(before, after)
    assert text(parts, "same", "cut") == before
    assert text(parts, "same", "added") == after


def test_compare_leaves_out_long_unchanged_text_but_not_the_change():
    words = " ".join(f"w{i}" for i in range(100))
    parts = compare(words + " old", words + " new")
    assert parts == [["gap", ""], ["same", " ".join(f"w{i}" for i in range(94, 100))], ["cut", "old"], ["added", "new"]]


def test_compare_shortens_only_when_asked_to():
    words = " ".join(f"w{i}" for i in range(100))
    assert ["gap", ""] in compare("", words)
    assert compare("", words, context=None) == [["added", words]]


def test_compare_ignores_quote_marks():
    assert compare('sold as "OBSESSION" for "men"', "sold as OBSESSION for men") == [
        ["same", "sold as OBSESSION for men"]
    ]


def test_plain_reads_publisher_values():
    assert plain("<p>Fire &amp; burns\u200b</p>") == "Fire & burns"
    assert plain([{"Name": "Candles", "NumberOfUnits": "About 5"}, {"Name": "Lids"}]) == "Candles / About 5; Lids"
    assert plain([]) == plain(None) == ""


def test_an_edit_lists_the_contact_line_right_after_the_description():
    changed = {"before": "old", "after": "new"}
    fields = {name: changed for name in ("Remedies", "LastPublishDate", "ConsumerContact", "Description", "Title")}
    entry = edit("cpsc_recalls:6277", "Candles", "https://example.org", "2026-12-24 06:56", False, fields)
    assert (entry["source"], entry["id"], entry["seen"]) == ("cpsc_recalls", "6277", "2026-12-24")
    assert [f["name"] for f in entry["fields"]] == ["Title", "Description", "Consumer contact", "Remedies"]


def test_every_recall_source_has_a_name_on_the_page():
    assert set(NAMES) == {name for name, source in SOURCES.items() if source.table == "recalls"}


def test_aisle_follows_the_danger_and_not_the_cause():
    assert aisle("The battery can overheat, posing a fall hazard and burns.") == "Falls and crashes"
    assert aisle("The candles can burn with a high flame.") == "Fire and burns"
    assert aisle("The label is wrong.") == "Other dangers"


def test_stock_leaves_out_products_without_a_photo_and_keeps_the_rest():
    items = [{"id": str(i), "photo": f"p{i}"} for i in range(7)]
    photos = {f"p{i}": {"file": f"{i}.webp", "cut": i < 4, "vivid": 0.5} for i in range(6)}
    goods = stock(items, photos)
    assert [g["id"] for g in goods] == ["0", "1", "2", "4", "3", "5"]
    assert "photo" not in goods[0]
