"""Constants of the ISTAT data."""

from __future__ import annotations

import datetime as dt
from typing import Final
from zoneinfo import ZoneInfo

ROME_TZ: Final = ZoneInfo("Europe/Rome")
"""Time zone of ISTAT: the territory changes at the start of an Italian day."""

SITUAS_URL: Final = "https://situas-servizi.istat.it/publish/reportspooljson"
"""Address of the reports of SITUAS, the ISTAT system of the administrative
units, as listed on its "API detail" page (https://situas.istat.it/web/)."""

CODE_CHANGES_SINCE: Final = dt.date(1991, 1, 1)
"""The first day the report of the changes of codes covers: asked from an
earlier day (31 December 1990, 1980 or 1861), SITUAS answers "REPORT NON
DISPONIBILE" (measured on 10 December 2026)."""

DEFAULT_REQUEST_TIMEOUT: Final = 30.0
"""Default timeout of each HTTP request, in seconds: the largest report, of
the municipalities, is 3.4 MB and took 2.3 s on 10 December 2026."""

REQUEST_INTERVAL: Final = 1.0
"""Pause between two requests to SITUAS, in seconds. SITUAS publishes no
limit and did not throttle 12 requests 1 to 3 s apart; the pause keeps a
download of the territory (five reports) polite."""

ATTRIBUTION: Final = "ISTAT - Istituto Nazionale di Statistica, SITUAS"
"""Attribution required by the CC BY 4.0 license of the ISTAT data."""

BOUNDARIES_ATTRIBUTION: Final = (
    "ISTAT - Istituto Nazionale di Statistica,"
    " Confini delle unità amministrative a fini statistici"
)
"""Attribution of the boundaries, under the same license, from another
publication of ISTAT than SITUAS."""

DATA_LICENSE_URL: Final = "https://creativecommons.org/licenses/by/4.0/"
"""License of the ISTAT data (https://www.istat.it/note-legali/)."""
