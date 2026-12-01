"""Stopping the service when the window that started it goes away.

The student starts CAMPUS.PU from a console window.  When that window is
closed the service has to go with it.  A service that keeps running holds
port 8077, and the next launch then finds "something is already there" --
which looks like a broken install rather than a leftover process.

Three things can ask the service to stop, and all three end the same way:

* **Ctrl+C** in the console.  Uvicorn already handles this one.
* **The console window being closed.**  On Windows the system sends
  CTRL_CLOSE_EVENT to every process attached to that console.  Python
  does not handle that event by default -- the process is killed without
  a chance to tidy up -- so it is handled here, explicitly.
* **The launcher going away.**  A service started detached (by a script,
  a scheduler, a test run) has no console to close, and it would keep
  running forever.  It watches the process that started it and stops when
  that process is gone.

Every failure here is swallowed on purpose.  A shutdown path that raises
would leave the process alive, and keeping the process alive is the one
thing this module exists to prevent.
"""

from __future__ import annotations

import atexit
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

# The console handler has to stay referenced for as long as the process
# lives: when the callback is garbage collected, Windows forgets about it
# and the service stops being a well-behaved console citizen.
_CONSOLE_HANDLERS: list[Any] = []


# ----------------------------------------------------------------------
# the pid file
# ----------------------------------------------------------------------

def pid_path(settings: Any) -> Path:
    """Where this installation records the pid of its running service.

    It is **this installation's** own file and not the shared place
    where the accounts live: the student runs a copy per port, and two
    copies sharing one pid file would stop each other's service.
    """

    return Path(settings.root) / "data" / "server.pid"


def write_pid(settings: Any) -> None:
    path = pid_path(settings)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass


def clear_pid(settings: Any, *, force: bool = False) -> None:
    """Remove the pid file.

    By default only when it is still ours: the file of a service that is
    still running belongs to that service.  With ``force`` the file is
    removed whatever it says -- which is right when the service it names
    is already gone and the file is only litter.
    """

    path = pid_path(settings)
    try:
        if force or path.read_text(encoding="utf-8").strip() == str(os.getpid()):
            path.unlink()
    except (OSError, ValueError):
        pass


def running_pid(settings: Any) -> int:
    """The pid of a service started from this installation, or 0."""

    try:
        text = pid_path(settings).read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    try:
        pid = int(text)
    except ValueError:
        return 0
    if pid <= 0:
        return 0
    return pid if process_alive(pid) else 0


# ----------------------------------------------------------------------
# processes
# ----------------------------------------------------------------------

def process_alive(pid: int) -> bool:
    """Is that process still running?

    ``os.kill(pid, 0)`` would be the obvious way to ask, but on Windows
    ``os.kill`` *terminates* the process -- signal 0 becomes exit code 0
    -- so it is never used there.
    """

    if pid <= 0:
        return False
    if os.name == "nt":
        return _windows_alive(pid)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _windows_alive(pid: int) -> bool:
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001 - a failed check means "do not touch it"
        return True


def terminate(pid: int, wait: float = 8.0) -> bool:
    """Stop a process, and everything it started."""

    if pid <= 0 or not process_alive(pid):
        return False
    if os.name == "nt":
        os.system(f'taskkill /PID {pid} /T /F >nul 2>&1')
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return False

    deadline = time.time() + wait
    while time.time() < deadline:
        if not process_alive(pid):
            return True
        time.sleep(0.2)
    return not process_alive(pid)


# ----------------------------------------------------------------------
# the console
# ----------------------------------------------------------------------

def _install_console_handler(on_close: Callable[[int], None]) -> bool:
    """Handle CTRL_CLOSE_EVENT, so closing the window ends the service.

    Windows gives a process a few seconds to react to the close of its
    console and then kills it.  Handling the event means the service can
    shut down in an orderly way instead of being cut off mid-request.
    """

    if os.name != "nt":
        return False
    try:
        import ctypes
    except ImportError:  # pragma: no cover
        return False

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        prototype = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)

        def _handler(event):
            try:
                on_close(int(event))
            except Exception:  # noqa: BLE001
                pass
            return 1

        callback = prototype(_handler)
        ok = kernel32.SetConsoleCtrlHandler(callback, 1)
        if ok:
            _CONSOLE_HANDLERS.append(callback)
        return bool(ok)
    except Exception:  # noqa: BLE001 - no handler is better than a crash
        return False


def _install_signal_handlers(on_stop: Callable[[int], None]) -> None:
    def _handler(signum, _frame):
        try:
            on_stop(int(signum))
        except Exception:  # noqa: BLE001
            pass

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _handler)
        except (ValueError, OSError, RuntimeError):
            pass


def _watch_parent(parent_pid: int, on_stop: Callable[[str], None]) -> None:
    """Stop when the process that started the service is gone.

    A service that was launched without a console (a script, a
    scheduler, a test) has nobody to close its window.  Watching the
    launcher is what keeps it from outliving the thing that asked for
    it.
    """

    def _run() -> None:
        missing = 0
        while True:
            time.sleep(2.0)
            try:
                current = os.getppid()
            except OSError:  # pragma: no cover
                return
            if current == parent_pid:
                missing = 0
                continue
            missing += 1
            if missing >= 2:
                try:
                    on_stop("the launcher went away")
                except Exception:  # noqa: BLE001
                    pass
                return

    threading.Thread(target=_run, name="campus-pu-parent-watch", daemon=True).start()


def stop_with_console_enabled() -> bool:
    """Should the service stop when the launcher goes away?

    On by default: a service that outlives the window that started it is
    the thing this whole module is about.  ``CAMPUS_PU_STOP_WITH_CONSOLE=0``
    turns it off for the rare setup that wants a long-lived service.
    """

    flag = os.environ.get("CAMPUS_PU_STOP_WITH_CONSOLE", "").strip().lower()
    return flag not in ("0", "off", "false", "no")


class Service:
    """The lifecycle of one running service.

    The service is told to stop by a callback -- usually
    ``server.should_exit = True`` on a uvicorn server -- and everything
    else here is bookkeeping around it.
    """

    def __init__(
        self,
        settings: Any,
        request_stop: Callable[[], None],
        *,
        watch_parent: bool | None = None,
    ) -> None:
        self.settings = settings
        self.request_stop = request_stop
        self.watch_parent = (
            stop_with_console_enabled() if watch_parent is None else watch_parent
        )
        self.stopped = threading.Event()
        self.reason = ""
        self._installed = False

    # -- installing ----------------------------------------------------

    def install(self) -> "Service":
        if self._installed:
            return self
        self._installed = True

        write_pid(self.settings)
        atexit.register(self.finish)

        def _ask_stop(label) -> None:
            self.reason = str(label)
            try:
                self.request_stop()
            except Exception:  # noqa: BLE001
                pass

        _install_signal_handlers(lambda signum: _ask_stop(f"signal {signum}"))
        _install_console_handler(lambda event: _ask_stop(f"console event {event}"))

        if self.watch_parent:
            try:
                _watch_parent(os.getppid(), _ask_stop)
            except Exception:  # noqa: BLE001
                pass
        return self

    # -- finishing -----------------------------------------------------

    def wait_stopped(self, timeout: float = 5.0) -> bool:
        """Wait until the service is down.  True when it is."""

        return self.stopped.wait(timeout)

    def finish(self) -> None:
        """Release the port and forget the pid.  Safe to call twice."""

        clear_pid(self.settings)
        self.stopped.set()


def stop_service(settings: Any) -> tuple[bool, int]:
    """Stop a service that was started from this installation.

    Returns ``(stopped, pid)``.  ``pid`` is 0 when there was nothing to
    stop, which is the answer a student needs as much as the stop.
    """

    pid = running_pid(settings)
    if not pid:
        # Nothing is running.  A pid file that names a process which is
        # gone is litter, and leaving it there makes the next launch
        # think there is a service to find.
        clear_pid(settings, force=True)
        return False, 0
    stopped = terminate(pid)
    if stopped:
        # The service is gone, so the file that named it is litter.
        clear_pid(settings, force=True)
    return stopped, pid


def describe_platform() -> str:
    """A short line about what this machine can do about console closes."""

    if os.name == "nt":
        return "windows: the console close event is handled, and the launcher is watched"
    return "posix: the service stops on SIGINT/SIGTERM, and the launcher is watched"


if __name__ == "__main__":  # pragma: no cover
    print(describe_platform())
    print(sys.platform)
