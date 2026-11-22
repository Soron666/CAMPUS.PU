"""The connectors: the outside world, behind the student's own keys.

Each module here talks to one service and only with credentials the
student supplied:

* :mod:`campus_pu.integrations.sims` -- the student's own SIMS record;
* :mod:`campus_pu.integrations.google` -- Classroom, Calendar, Meet;
* :mod:`campus_pu.integrations.whatsapp` -- sharing and the Cloud API;
* :mod:`campus_pu.integrations.zoom` -- meetings.

None of them can reach another student's data, and each of them says so
when it is not connected rather than pretending to work.
"""

from __future__ import annotations

__all__ = ["google", "sims", "whatsapp", "zoom"]
