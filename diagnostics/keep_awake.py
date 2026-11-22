"""Keep the machine awake while a measurement is running.

The first v9 benchmark produced one question with a **87-minute**
latency, and the answer to it was short and perfectly normal.  The
Windows event log says why: the machine entered Modern Standby at
15:48 and did not come back until 17:10, and the question was in
flight the whole time.  A benchmark that is measured across a sleep is
not a measurement of the system; it is a measurement of the desk.

This helper holds the system awake for as long as it runs, and only
for that long:

    python diagnostics/keep_awake.py 2700

It asks Windows for ``ES_CONTINUOUS | ES_SYSTEM_REQUIRED``, which keeps
the machine from sleeping but still lets the screen turn off.  When
the process ends -- or is stopped -- the request is released and the
machine goes back to its own power settings.  Nothing about the
machine's configuration is changed.

It is a measurement tool, not part of the assistant: a student running
the assistant does not need it, and it is not in the requirements.
"""

from __future__ import annotations

import sys
import time

#: ``ES_CONTINUOUS`` keeps the request alive until it is reset.
ES_CONTINUOUS = 0x80000000
#: ``ES_SYSTEM_REQUIRED`` keeps the system awake.  The display is left
#: alone, so the screen still turns off after the usual idle time.
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


def main() -> int:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 3600.0

    try:
        import ctypes
    except ImportError:  # pragma: no cover - ctypes is in the standard library
        print("ctypes is not available; the machine may sleep.")
        return 1

    kernel32 = ctypes.windll.kernel32
    kernel32.SetThreadExecutionState.restype = ctypes.c_uint
    previous = kernel32.SetThreadExecutionState(
        ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    )
    if previous == 0:
        print("the request was refused; the machine may sleep.")
        return 1

    print(
        f"the machine will be kept awake for {seconds:.0f} s "
        f"(until {time.strftime('%H:%M:%S')})",
        flush=True,
    )
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass
    finally:
        # ES_CONTINUOUS with no flags releases the request.
        kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    print("released.", flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
