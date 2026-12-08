"""Constants for the Chernivtsi Outages integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "chernivtsi_outages"

URL_TODAY = "https://oblenergo.cv.ua/shutdowns/"
URL_NEXT = "https://oblenergo.cv.ua/shutdowns/?next"

TIMEZONE = "Europe/Kyiv"
GROUPS = list(range(1, 13))

CONF_GROUP = "group"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MAYBE_AS_OFF = "maybe_as_off"

DEFAULT_SCAN_MINUTES = 5
MIN_SCAN_MINUTES = 2
MAX_SCAN_MINUTES = 60
DEFAULT_MAYBE_AS_OFF = True

REQUEST_TIMEOUT = 20
# Keep parsed days this long after they pass, so a midnight hiccup on the
# site does not blank out "today".
KEEP_DAYS = timedelta(days=1)

EVENT_SCHEDULE_CHANGED = "schedule_changed"
EVENT_TOMORROW_PUBLISHED = "tomorrow_published"

ATTRIBUTION = "Дані: АТ «Чернівціобленерго», oblenergo.cv.ua"
MANUFACTURER = "АТ «Чернівціобленерго»"
