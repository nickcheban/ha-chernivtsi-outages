"""Data coordinator: fetches both schedule pages and keeps a per-day cache."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_GROUP,
    CONF_MAYBE_AS_OFF,
    CONF_SCAN_INTERVAL,
    DEFAULT_MAYBE_AS_OFF,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    EVENT_SCHEDULE_CHANGED,
    EVENT_TOMORROW_PUBLISHED,
    KEEP_DAYS,
    REQUEST_TIMEOUT,
    URL_NEXT,
    URL_TODAY,
)
from .parser import (
    STATE_MAYBE,
    STATE_OFF,
    STATE_ON,
    DaySchedule,
    ScheduleParseError,
    Window,
    build_windows,
    parse_page,
    slots_to_string,
)

_LOGGER = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": "HomeAssistant-ChernivtsiOutages (+https://github.com/nickcheban/ha-chernivtsi-outages)",
    "Accept": "text/html",
}

type ChernivtsiOutagesConfigEntry = ConfigEntry[ChernivtsiOutagesCoordinator]


@dataclass(slots=True)
class OutagesData:
    """Parsed schedule cache for the configured group."""

    days: dict[date, DaySchedule] = field(default_factory=dict)
    last_change: datetime | None = None
    fetched_at: datetime | None = None


class ChernivtsiOutagesCoordinator(DataUpdateCoordinator[OutagesData]):
    """Fetch the schedule and answer questions about it for one group."""

    config_entry: ChernivtsiOutagesConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ChernivtsiOutagesConfigEntry,
        tz: tzinfo,
    ) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_MINUTES)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_group_{entry.data[CONF_GROUP]}",
            update_interval=timedelta(minutes=minutes),
        )
        self.group: int = entry.data[CONF_GROUP]
        self.maybe_as_off: bool = entry.options.get(
            CONF_MAYBE_AS_OFF, DEFAULT_MAYBE_AS_OFF
        )
        self.tz = tz
        self._session = async_get_clientsession(hass)
        self.pending_events: list[tuple[str, dict[str, Any]]] = []

    # ------------------------------------------------------------------ fetch

    async def _fetch(self, url: str) -> str:
        async with self._session.get(
            url,
            headers=_HEADERS,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            resp.raise_for_status()
            return await resp.text()

    async def _async_update_data(self) -> OutagesData:
        results = await asyncio.gather(
            self._fetch(URL_TODAY), self._fetch(URL_NEXT), return_exceptions=True
        )

        parsed: list[DaySchedule] = []
        errors: list[str] = []
        for url, result in zip((URL_TODAY, URL_NEXT), results, strict=True):
            if isinstance(result, BaseException):
                errors.append(f"{url}: {result!r}")
                continue
            try:
                parsed.append(parse_page(result))
            except ScheduleParseError as err:
                errors.append(f"{url}: {err}")

        if not parsed:
            raise UpdateFailed("; ".join(errors) or "no data")
        if errors:
            _LOGGER.debug("Partial update: %s", "; ".join(errors))

        old = self.data or OutagesData()
        now = dt_util.now(self.tz)
        days = dict(old.days)
        changed = False
        for day_sched in parsed:
            prev = days.get(day_sched.day)
            new_slots = day_sched.slots(self.group)
            prev_slots = prev.slots(self.group) if prev else None
            if new_slots is None and prev_slots is not None:
                # Group row vanished for a date we already know: keep the
                # known slots, it is far more likely a glitch than a reset.
                continue
            if prev is None or new_slots != prev_slots:
                changed = True
                if self.data is not None:  # no events on the very first load
                    self._queue_change(
                        day_sched.day, prev_slots, new_slots, day_sched.as_of, now
                    )
            days[day_sched.day] = day_sched

        cutoff = now.date() - KEEP_DAYS
        days = {d: s for d, s in days.items() if d >= cutoff}

        return OutagesData(
            days=days,
            last_change=now if changed else old.last_change,
            fetched_at=now,
        )

    def _queue_change(
        self,
        day: date,
        prev_slots: list[str] | None,
        new_slots: list[str] | None,
        as_of: str | None,
        now: datetime,
    ) -> None:
        if new_slots is None:
            return
        today = now.date()
        payload = {
            "date": day.isoformat(),
            "as_of": as_of,
            "previous": slots_to_string(prev_slots),
            "current": slots_to_string(new_slots),
        }
        if day > today and prev_slots is None and new_slots is not None:
            self.pending_events.append((EVENT_TOMORROW_PUBLISHED, payload))
        elif day >= today:
            self.pending_events.append((EVENT_SCHEDULE_CHANGED, payload))

    # --------------------------------------------------------------- queries

    def midnight(self, day: date) -> datetime:
        """Local (Kyiv) midnight of a day."""
        return datetime(day.year, day.month, day.day, tzinfo=self.tz)

    def now(self) -> datetime:
        """Current time in Kyiv."""
        return dt_util.now(self.tz)

    def day_schedule(self, offset: int) -> DaySchedule | None:
        """Schedule for today (0) or tomorrow (1), if published."""
        if not self.data:
            return None
        return self.data.days.get(self.now().date() + timedelta(days=offset))

    def slots(self, offset: int) -> list[str] | None:
        """Raw slots of the group for today/tomorrow."""
        sched = self.day_schedule(offset)
        return sched.slots(self.group) if sched else None

    def _effective(self, state: str) -> str:
        """Collapse "maybe" to off or on according to the option."""
        if state == STATE_MAYBE:
            return STATE_OFF if self.maybe_as_off else STATE_ON
        return state

    def state_now(self) -> str | None:
        """Raw state of the current slot: on / off / maybe."""
        slots = self.slots(0)
        if slots is None:
            return None
        now = self.now()
        return slots[now.hour * 2 + (1 if now.minute >= 30 else 0)]

    def power_now(self) -> bool | None:
        """True when the group is scheduled to have power now."""
        state = self.state_now()
        if state is None:
            return None
        return self._effective(state) == STATE_ON

    def _known_days(self) -> list[tuple[datetime, list[str]]]:
        if not self.data:
            return []
        out = []
        for day in sorted(self.data.days):
            slots = self.data.days[day].slots(self.group)
            if slots is not None:
                out.append((self.midnight(day), slots))
        return out

    def windows(self) -> list[Window]:
        """Raw off / maybe windows over all known days."""
        return build_windows(self._known_days())

    def outages(self) -> list[Window]:
        """Outage windows with the "maybe" policy applied (kind = off)."""
        days = [
            (midnight, [self._effective(s) for s in slots])
            for midnight, slots in self._known_days()
        ]
        return [w for w in build_windows(days) if w.kind == STATE_OFF]

    def current_or_next_outage(self) -> Window | None:
        """Outage in progress, otherwise the next one."""
        now = self.now()
        for win in self.outages():
            if win.end > now:
                return win
        return None

    def next_outage_start(self) -> datetime | None:
        """Start of the next outage that has not started yet."""
        now = self.now()
        for win in self.outages():
            if win.start > now:
                return win.start
        return None

    def off_hours(self, offset: int) -> float | None:
        """Scheduled hours without power for today/tomorrow."""
        slots = self.slots(offset)
        if slots is None:
            return None
        return sum(1 for s in slots if self._effective(s) == STATE_OFF) / 2

    def fingerprint(self) -> str:
        """Short hash of the known schedule, handy for automations."""
        raw = "|".join(
            f"{m.date()}:{slots_to_string(s)}" for m, s in self._known_days()
        )
        return hashlib.sha1(raw.encode()).hexdigest()[:10]


__all__ = [
    "STATE_MAYBE",
    "STATE_OFF",
    "STATE_ON",
    "ChernivtsiOutagesConfigEntry",
    "ChernivtsiOutagesCoordinator",
    "OutagesData",
]
