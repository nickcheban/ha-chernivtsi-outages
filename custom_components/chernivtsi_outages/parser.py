"""Parser for the hourly outage schedule (ГПВ) page of Chernivtsioblenergo.

Pure Python, no Home Assistant imports, so it can be unit-tested in isolation.

Page layout (oblenergo.cv.ua/shutdowns/ and /shutdowns/?next):

    <div id="gsv_t"> ... <b>08.12.2026</b> ... </div>
    <div id="gsv_a"> ... Графік актуальний станом на <b>15:30</b> ... </div>
    <div id="gsv"> ...
        <div id="inf8" data-id="8"><u>з</u>...<o>в</o>...<s>мз</s>...</div>
    </div>

Each group row holds 48 half-hour cells: <u>з</u> = powered,
<o>в</o> = off, <s>мз</s> = possibly powered.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

SLOTS_PER_DAY = 48

STATE_ON = "on"
STATE_OFF = "off"
STATE_MAYBE = "maybe"

_TAG_TO_STATE = {"u": STATE_ON, "o": STATE_OFF, "s": STATE_MAYBE}
_STATE_TO_CHAR = {STATE_ON: "1", STATE_OFF: "0", STATE_MAYBE: "m"}

_DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})")


class ScheduleParseError(Exception):
    """The page does not look like the outage schedule page."""


@dataclass(slots=True)
class DaySchedule:
    """Schedule of one day for all groups found on the page."""

    day: date
    as_of: str | None  # "HH:MM" from "Графік актуальний станом на"
    groups: dict[int, list[str]] = field(default_factory=dict)

    def slots(self, group: int) -> list[str] | None:
        """Return 48 slot states for a group, or None if the group is absent."""
        return self.groups.get(group)


def slots_to_string(slots: list[str] | None) -> str | None:
    """Compact form used in attributes: 1 = on, 0 = off, m = maybe."""
    if slots is None:
        return None
    return "".join(_STATE_TO_CHAR[s] for s in slots)


class _GsvParser(HTMLParser):
    """Collect date, version time and group rows from the page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._stack: list[str] = []  # ids of open divs ("" for anonymous)
        self._in_bold = False
        self._section: str | None = None  # gsv_t / gsv_a while inside them
        self._section_depth = 0
        self.date_text: str | None = None
        self.as_of_text: str | None = None
        self.rows: dict[int, list[str]] = {}
        self._row_group: int | None = None
        self._row_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "div":
            div_id = attr.get("id") or ""
            self._stack.append(div_id)
            if div_id in ("gsv_t", "gsv_a") and self._section is None:
                self._section = div_id
                self._section_depth = len(self._stack)
            if div_id.startswith("inf") and attr.get("data-id", "").isdigit():
                self._row_group = int(attr["data-id"])  # type: ignore[index]
                self._row_depth = len(self._stack)
                self.rows[self._row_group] = []
            return
        if tag == "b":
            self._in_bold = True
            return
        if self._row_group is not None and tag in _TAG_TO_STATE:
            self.rows[self._row_group].append(_TAG_TO_STATE[tag])

    def handle_endtag(self, tag: str) -> None:
        if tag == "b":
            self._in_bold = False
            return
        if tag != "div" or not self._stack:
            return
        depth = len(self._stack)
        if self._row_group is not None and depth == self._row_depth:
            self._row_group = None
        if self._section is not None and depth == self._section_depth:
            self._section = None
        self._stack.pop()

    def handle_data(self, data: str) -> None:
        if not self._in_bold or self._section is None:
            return
        text = data.strip()
        if not text:
            return
        if self._section == "gsv_t" and self.date_text is None:
            self.date_text = text
        elif self._section == "gsv_a" and self.as_of_text is None:
            self.as_of_text = text


def parse_page(html: str) -> DaySchedule:
    """Parse one schedule page.

    Raises ScheduleParseError if the date header is missing. A page with a
    date but without group rows (for example a day without restrictions)
    returns a DaySchedule with no groups.
    """
    parser = _GsvParser()
    parser.feed(html)
    parser.close()

    if parser.date_text is None or not (m := _DATE_RE.search(parser.date_text)):
        raise ScheduleParseError("Schedule date (#gsv_t b) not found")
    day = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    as_of = None
    if parser.as_of_text and (t := _TIME_RE.search(parser.as_of_text)):
        as_of = f"{int(t.group(1)):02d}:{t.group(2)}"

    groups = {
        grp: cells for grp, cells in parser.rows.items() if len(cells) == SLOTS_PER_DAY
    }
    return DaySchedule(day=day, as_of=as_of, groups=groups)


@dataclass(slots=True, frozen=True)
class Window:
    """A contiguous run of slots with the same non-"on" state."""

    start: datetime
    end: datetime
    kind: str  # STATE_OFF or STATE_MAYBE


def build_windows(
    days: list[tuple[datetime, list[str]]],
) -> list[Window]:
    """Merge slots of consecutive days into windows of off / maybe.

    ``days`` is a list of (local midnight, 48 slots) sorted by date; adjacent
    windows crossing midnight are merged.
    """
    windows: list[Window] = []
    for midnight, slots in days:
        for idx, state in enumerate(slots):
            if state == STATE_ON:
                continue
            start = midnight + _slot_delta(idx)
            end = midnight + _slot_delta(idx + 1)
            if windows and windows[-1].kind == state and windows[-1].end == start:
                windows[-1] = Window(windows[-1].start, end, state)
            else:
                windows.append(Window(start, end, state))
    return windows


def _slot_delta(idx: int) -> timedelta:
    return timedelta(minutes=30 * idx)
