"""Shared fixtures."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

# The aiohttp mocker ignores blank query values, so "?next" must be told apart by regex.
RE_TODAY = re.compile(r"/shutdowns/$")
RE_NEXT = re.compile(r"/shutdowns/\?next$")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading custom_components in every test."""
    yield


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def make_page(date_text: str, as_of: str, groups: dict[int, str]) -> str:
    """Build a page in the site's markup from compact slot strings."""
    tag = {"1": "<u>з</u>", "0": "<o>в</o>", "m": "<s>мз</s>"}
    rows = "".join(
        f'<div id="inf{g}" data-id="{g}">' + "".join(tag[c] for c in s) + "</div>"
        for g, s in groups.items()
    )
    return (
        f'<div id="gsv_t" class="gsv_info"><div><b>{date_text}</b></div></div>'
        f'<div id="gsv_a" class="gsv_info"><p>Графік актуальний станом на <b>{as_of}</b></p></div>'
        f'<div id="gsv" highlight="0"><ul><p>{date_text}</p></ul><div><p></p>{rows}</div></div>'
    )


def shift(day_slots: str) -> str:
    """Normalise whitespace in slot strings used by tests."""
    return re.sub(r"\s+", "", day_slots)
