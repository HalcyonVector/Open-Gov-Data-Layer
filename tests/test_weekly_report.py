import importlib.util
from datetime import timedelta
from pathlib import Path

from conftest import START, items

from ogdl.query import Layer

SCRIPT = Path(__file__).parent.parent / "analysis" / "weekly_report.py"
spec = importlib.util.spec_from_file_location("weekly_report", SCRIPT)
weekly_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(weekly_report)


def test_report_covers_only_the_last_week_and_escapes_publisher_text(world):
    world.publish(items("a", "b"))
    world.publish(items("old edit", "b"), days=1)
    world.publish(items("old edit", "x | [bad](http://evil.test)"), days=20)
    text = weekly_report.build(Layer(world.store), START + timedelta(days=22))
    week, total = text.split("## Since Collection Began")
    assert "old edit" not in week
    assert r"x \| \[bad\](http://evil.test)" in week
    assert "| toy | changed | 1 |" in week and "| toy | changed | 2 |" in total


def test_quiet_week(world):
    world.publish(items("a"))
    assert "## This Week\n\nNone." in weekly_report.build(Layer(world.store), START + timedelta(days=1))
