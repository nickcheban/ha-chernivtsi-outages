"""Parser unit tests (no Home Assistant needed)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.chernivtsi_outages.parser import (
    ScheduleParseError,
    build_windows,
    parse_page,
    slots_to_string,
)

from .conftest import load, make_page

KYIV = ZoneInfo("Europe/Kyiv")


def test_real_page_2026_12_08() -> None:
    sched = parse_page(load("today_2026-12-08.html"))
    assert sched.day == date(2026, 12, 8)
    assert sched.as_of == "15:30"
    assert sorted(sched.groups) == list(range(1, 13))
    assert all(len(s) == 48 for s in sched.groups.values())
    # Cross-checked against the live HA Scrape sensor and the bot API on 08.12.2026.
    assert slots_to_string(sched.slots(8)) == (
        "1111111111110000m111111111000000m1110000m1111100"
    )
    # Groups 1 and 12 too, to catch row-boundary mistakes.
    assert slots_to_string(sched.slots(1)).startswith("1" * 20 + "0" * 7 + "m")
    assert slots_to_string(sched.slots(12)).endswith("00000m1")


def test_missing_date_raises() -> None:
    with pytest.raises(ScheduleParseError):
        parse_page("<html><body>Технічні роботи</body></html>")


def test_page_without_rows() -> None:
    sched = parse_page(make_page("09.12.2026", "21:30", {}))
    assert sched.day == date(2026, 12, 9)
    assert sched.groups == {}


def test_short_row_is_dropped() -> None:
    sched = parse_page(make_page("09.12.2026", "21:30", {8: "1" * 47}))
    assert sched.slots(8) is None


def test_windows_merge_across_midnight() -> None:
    d1 = datetime(2026, 12, 8, tzinfo=KYIV)
    d2 = datetime(2026, 12, 9, tzinfo=KYIV)
    s1 = list("1" * 46 + "00")
    s2 = list("00m" + "1" * 45)
    tr = {"1": "on", "0": "off", "m": "maybe"}
    wins = build_windows([(d1, [tr[c] for c in s1]), (d2, [tr[c] for c in s2])])
    assert [(w.start.hour, w.end.hour, w.end.minute, w.kind) for w in wins] == [
        (23, 1, 0, "off"),
        (1, 1, 30, "maybe"),
    ]
    assert wins[0].start.day == 8 and wins[0].end.day == 9
