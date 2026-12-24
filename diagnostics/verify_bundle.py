"""Verify the packaged bundle from a clean extraction.

A bundle that has not been unpacked and run is a hypothesis.  This script
unpacks `CAMPUS.PU.zip` into a temporary directory and checks the things
a supervisor would do in the first five minutes:

    1. private uploaded records and their derived index are absent;
    2. the shipped corpus can build a fresh index;
    3. the test suite passes;
    4. the teaching loop works against the corpus that shipped;
    5. the chat service starts and answers a real question.

Nothing is taken from the working copy: the checks run inside the
extracted directory, with the working copy out of the way.

Usage:
    python diagnostics/verify_bundle.py [path-to-zip]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: The bundle, wherever it is.  The path is worked out from this file
#: rather than written down, so the check runs on any machine.
PROJECTS = Path(__file__).resolve().parents[2]
DEFAULT_ZIP = Path(os.environ.get("CAMPUS_PU_BUNDLE", PROJECTS / "CAMPUS.PU.zip"))

FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        FAILURES.append(label)


#: The complaints the doctor may make about the **machine** rather than
#: about the bundle.  A key that was never shipped is not a defect of
#: the bundle; neither is a machine whose packages differ from the ones
#: the index was built with -- that machine simply answers by keyword
#: until the index is rebuilt there.  Every other complaint is a defect.
MACHINE_COMPLAINTS = ("no Gemini API key", "different embedding model")


def doctor_problems(out: str) -> list[str]:
    """The doctor's complaints, and nothing else.

    The doctor answers two probe questions and prints the answers, and an
    answer is markdown: it carries its own ``- `` bullets.  Reading every
    line that starts with a dash therefore found the *answers*, not the
    problems, and a bundle that was perfectly fine failed the check with
    the doctor's own answer about the credit hours.  The complaints live
    under the PROBLEMS heading, so that is where they are read from --
    and when the heading is not there, the doctor had no complaints.
    """

    problems: list[str] = []
    under = False
    for line in out.splitlines():
        stripped = line.strip()
        if stripped == "PROBLEMS":
            under = True
            continue
        if not under:
            continue
        if stripped.startswith("- "):
            problems.append(stripped[2:].strip())
        elif stripped and set(stripped) != {"-"}:
            # The rule under the heading is a line of dashes; anything
            # else after the complaints means the section has ended.
            break
    return problems


def run(cmd: list[str], cwd: Path, timeout: int = 900) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(cwd)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 1, "timed out"
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def _free_port() -> int:
    """A port nobody is using.

    The check used to take a fixed one, and a student with a tab open
    on that address was looking at the check's own throwaway service --
    no account, no Gemini key, and a sign-in that failed the moment the
    check stopped.  The operating system is asked for a port instead, so
    the check never takes an address the student may be using.
    """

    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def main() -> int:
    archive = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ZIP
    if not archive.exists():
        print(f"{archive} not found")
        return 1

    print(f"bundle: {archive}  ({archive.stat().st_size / 1_048_576:.1f} MB)")

    # The extraction directory is removed by hand rather than by
    # `TemporaryDirectory`, because a file handle that Windows has not
    # released yet would make the cleanup raise -- and a verification
    # that dies in its cleanup reports nothing at all.  A leftover
    # directory is a nuisance; a check that never printed is a lie.
    folder = tempfile.mkdtemp(prefix="campuspu-verify-")
    root = Path(folder)
    try:
        with zipfile.ZipFile(archive) as zf:
            names = zf.namelist()
            zf.extractall(root)
        project = root / "CAMPUS.PU"
        if not project.is_dir():
            print("the archive does not contain CAMPUS.PU/")
            return 1
        print(f"extracted {len(names)} entries to {project}\n")

        # The accounts live in one place on the machine now, so every copy
        # reads and writes the same place -- this extracted copy included.
        # The check would then make its throwaway account in the
        # student's own database, and the second run of the check would
        # find that account already there and refuse to make it again,
        # which takes down every personal layer check with it.  The check
        # gets a place of its own, and the bundle is then checked the way
        # a new student finds it: no key, no account, no connection, and
        # nothing left behind.
        normalized_names = [name.replace("\\", "/").casefold() for name in names]
        check(
            "no uploaded personal records are in the bundle",
            not any(name.startswith("campus.pu/corpus/manual/") for name in normalized_names),
        )
        check(
            "no derived local index is in the bundle",
            not any(name.startswith("campus.pu/index/") for name in normalized_names),
        )

        accounts_dir = root / "accounts"
        accounts_dir.mkdir(parents=True, exist_ok=True)
        os.environ["CAMPUS_PU_ACCOUNTS_DIR"] = str(accounts_dir)

        print("-- first-run index build --")
        code, out = run(
            [sys.executable, "-m", "campus_pu", "ingest"],
            project,
        )
        check(
            "the shipped corpus builds a fresh index",
            code == 0 and (project / "index" / "manifest.json").exists(),
            " | ".join(line.strip() for line in out.splitlines()[-3:]),
        )

        print("-- the project sees itself --")
        code, out = run(
            [sys.executable, "-m", "campus_pu", "doctor"],
            project,
        )
        # A clean extraction has **no API key**: the key is never
        # shipped, and the doctor is right to say so.  What must not
        # happen is a problem with the project itself -- a missing
        # index, a corpus that will not load, a service that will not
        # start.  So the key is the one complaint that is allowed.
        problems = doctor_problems(out)
        allowed = [
            line for line in problems if any(c in line for c in MACHINE_COMPLAINTS)
        ]
        check(
            "doctor passes",
            len(problems) == len(allowed),
            "; ".join(problems) if problems else out.strip().splitlines()[-1],
        )
        manifest_path = project / "index" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        check(
            "the rebuilt index has passages",
            manifest.get("chunks", 0) > 0,
            f"{manifest.get('documents')} documents, {manifest.get('chunks')} chunks",
        )
        check(
            "the proposal is in the bundle",
            any(n.endswith("CAMPUS.PU_Capstone_Proposal.pdf") for n in names),
        )

        # The student accounts must not travel with the bundle.  The
        # encrypted SIMS passwords are useless without the key, but the
        # key must not be in the same archive as the ciphertext either.
        secrets_in_bundle = [
            n for n in names if Path(n).name in ("master.key", "accounts.db")
        ]
        check(
            "no student account or key is in the bundle",
            not secrets_in_bundle,
            ", ".join(secrets_in_bundle),
        )
        check(
            "no accounts directory is in the bundle",
            not any("/data/" in n.replace("\\", "/") for n in names),
        )

        # The linked phone must not travel either.  The ``whatsapp``
        # directory holds the WhatsApp session, the token the bridge
        # answers to, and the messages that have come in -- and the
        # messages are in the clear.  The bridge's packages must not
        # travel either: they are a few hundred megabytes of downloads
        # that the interface installs with one line.
        linked_in_bundle = [
            n
            for n in names
            if "/whatsapp/" in n.replace("\\", "/")
            or n.replace("\\", "/").endswith("/whatsapp")
        ]
        check(
            "no linked phone is in the bundle",
            not linked_in_bundle,
            ", ".join(linked_in_bundle[:5]),
        )
        check(
            "no downloaded packages are in the bundle",
            not any("/node_modules/" in n.replace("\\", "/") for n in names),
        )

        print("\n-- the tests --")
        code, out = run([sys.executable, "run_tests.py"], project)
        tail = [line for line in out.splitlines() if "tests," in line or "failed" in line]
        check("the test suite passes", code == 0, tail[-1].strip() if tail else out[-200:])

        print("\n-- the teaching loop --")
        code, out = run(
            [sys.executable, str(Path("diagnostics") / "verify_teach_loop.py")], project
        )
        tail = [line for line in out.splitlines() if line.strip()][-3:]
        check("the teaching loop works", code == 0, " | ".join(t.strip() for t in tail))

        print("\n-- the chat service --")
        # **A free port, not a fixed one.**  The check used to take 8123,
        # and a student with a tab open on that address was looking at
        # the check's own throwaway service: no account, no Gemini key,
        # and a sign-in that failed the moment the check stopped.  The
        # port is asked of the operating system, so the check never
        # takes an address the student may be using.
        port = _free_port()
        env = dict(os.environ)
        env["PYTHONPATH"] = str(project)
        env["PYTHONIOENCODING"] = "utf-8"
        # The check gets an accounts directory of its own, a new one for
        # every run.  Without this the service out of the extracted copy
        # takes the *student's* accounts directory from the environment,
        # creates "bundle-check" in it, and the second run is answered
        # with "400 Bad Request" when it tries to create it again.
        env["CAMPUS_PU_ACCOUNTS_DIR"] = tempfile.mkdtemp(prefix="campus-pu-check-")
        server = subprocess.Popen(
            [sys.executable, "-m", "campus_pu", "web", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(project),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            base = f"http://127.0.0.1:{port}"
            payload = None
            for _ in range(60):
                try:
                    with urllib.request.urlopen(base + "/health", timeout=5) as response:
                        payload = json.loads(response.read().decode("utf-8"))
                    break
                except (urllib.error.URLError, OSError):
                    time.sleep(1.0)
            check("the service starts", payload is not None, base)
            if payload:
                check(
                    "the service reports the shipped index",
                    payload.get("indexed") is True,
                    f"{payload.get('corpus', {}).get('documents')} documents, "
                    f"{payload.get('corpus', {}).get('chunks')} chunks",
                )
                check(
                    "the service says which backend answers",
                    bool(payload.get("provider")),
                    f"{payload.get('provider')} / {payload.get('model')}",
                )

            body = json.dumps(
                {"question": "What is the tuition fee for the BSc in CSE programme?"}
            ).encode("utf-8")
            request = urllib.request.Request(
                base + "/ask", data=body, headers={"Content-Type": "application/json"}
            )
            answer = {}
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    answer = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                answer = {"error": str(error)}
            text = str(answer.get("answer") or "")
            check("the service answers a real question", bool(text), text[:120])
            names_fee = "4,700" in text or "4700" in text
            has_labels = "Total Fee" in text or "Credit" in text or "|" in text
            check(
                "the answer names the fee",
                names_fee,
                "" if names_fee else "no per-credit figure in the answer",
            )
            check(
                "the answer is not a bare list of numbers",
                has_labels,
                "" if has_labels else "no labels in the answer",
            )
            check(
                "the answer carries a source",
                bool(answer.get("sources")),
                f"{len(answer.get('sources') or [])} sources",
            )

            # -- the door for files ---------------------------------------
            #
            # The upload door is new, and a door that works in the
            # working copy and not in the bundle is a door that does not
            # work.  The file is posted as multipart -- the same way the
            # browser posts it -- and the reply must say it was saved.
            print("\n-- the door for files --")
            boundary = "----campus-pu-bundle-verify"
            body = b""
            for name, value in (
                ("title", "Bundle check upload"),
                ("source", "the bundle verification"),
            ):
                body += (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                    f"{value}\r\n"
                ).encode("utf-8")
            body += (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="notice.txt"\r\n'
                "Content-Type: text/plain\r\n\r\n"
            ).encode("utf-8")
            body += b"The CSE322 laboratory registration code is CSE-LAB-441."
            body += f"\r\n--{boundary}--\r\n".encode("utf-8")

            request = urllib.request.Request(
                base + "/knowledge/upload",
                data=body,
                headers={
                    "Content-Type": f"multipart/form-data; boundary={boundary}"
                },
            )
            uploaded = {}
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    uploaded = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                uploaded = {"error": str(error)}

            check(
                "a file can be uploaded",
                bool(uploaded.get("saved")),
                str(uploaded.get("message") or uploaded.get("error"))[:160],
            )
            check(
                "the uploaded file is labelled as the student's",
                (uploaded.get("item") or {}).get("authority") == "supplied",
                str((uploaded.get("item") or {}).get("authority")),
            )

            # The file must have landed inside the *extracted* copy, not
            # in the working copy the bundle was built from.
            landed = list((project / "corpus" / "manual").rglob("*bundle-check-upload*"))
            check(
                "the uploaded file is in the extracted corpus",
                bool(landed),
                ", ".join(str(p.relative_to(project)) for p in landed[:3]),
            )

            # And a format that cannot be read must be refused by name.
            body = b""
            body += (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="notes.doc"\r\n'
                "Content-Type: application/msword\r\n\r\n"
            ).encode("utf-8")
            body += b"legacy word bytes"
            body += f"\r\n--{boundary}--\r\n".encode("utf-8")
            request = urllib.request.Request(
                base + "/knowledge/upload",
                data=body,
                headers={
                    "Content-Type": f"multipart/form-data; boundary={boundary}"
                },
            )
            refused = {}
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    refused = json.loads(response.read().decode("utf-8"))
                    status = 200
            except urllib.error.HTTPError as error:
                status = error.code
                refused = json.loads(error.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                refused = {"error": str(error)}
                status = 0
            check(
                "an unreadable format is refused by name",
                status == 400 and ".doc" in str(refused.get("detail", "")),
                str(refused.get("detail") or refused.get("error"))[:120],
            )

            # -- the personal layer ---------------------------------------
            #
            # A bundle that cannot make an account is a bundle of the
            # old product.  These checks are made against the extracted
            # copy, so the account database is created inside the
            # temporary folder and nothing is left behind.
            print("\n-- the personal layer --")

            def call(path: str, body=None, opener=None):
                """A request that keeps the session cookie.

                ``build_opener`` returns an OpenerDirector, which has
                ``open`` and not ``urlopen``.
                """

                data = json.dumps(body).encode("utf-8") if body is not None else None
                request = urllib.request.Request(
                    base + path,
                    data=data,
                    headers={"Content-Type": "application/json"},
                )
                if opener is not None:
                    return opener.open(request, timeout=120)
                return urllib.request.urlopen(request, timeout=120)

            jar = opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor()
            )

            signed_up = {}
            try:
                with call(
                    "/signup",
                    {
                        "name": "Bundle Check",
                        "email": "bundle-check@pu.edu.bd",
                        "password": "hunter2hunter2",
                    },
                    opener,
                ) as response:
                    signed_up = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                signed_up = {"error": str(error)}

            check(
                "an account can be created",
                bool(signed_up.get("user", {}).get("email")),
                str(signed_up)[:160],
            )

            try:
                with call("/me", opener=opener) as response:
                    me = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                me = {"error": str(error)}
            check(
                "the session is signed in",
                me.get("signed_in") is True,
                str(me)[:160],
            )

            try:
                with call("/me/connectors", opener=opener) as response:
                    connectors = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                connectors = {"error": str(error)}
            connector_map = connectors.get("connectors") or {}
            check(
                "the connectors are reported as not connected",
                bool(connector_map)
                and all(not entry.get("connected") for entry in connector_map.values()),
                str(connectors)[:160],
            )

            try:
                with call("/personal/summary", opener=opener) as response:
                    summary = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                summary = {"error": str(error)}
            check(
                "the personal summary is served",
                "sims" in summary and "connectors" in summary,
                str(summary)[:160],
            )

            # A personal question with no connection must say so, and
            # must not be answered from somebody else's record.
            body = json.dumps({"question": "What is my attendance?"}).encode("utf-8")
            request = urllib.request.Request(
                base + "/ask", data=body, headers={"Content-Type": "application/json"}
            )
            personal = {}
            try:
                with opener.open(request, timeout=300) as response:
                    personal = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                personal = {"error": str(error)}
            check(
                "a personal question with no connection is answered honestly",
                any(
                    "SIMS is not connected" in note
                    for note in (personal.get("personal_notes") or [])
                ),
                str(personal.get("personal_notes"))[:200],
            )

            try:
                with call("/personal/share", {"text": "hello"}, opener) as response:
                    share = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                share = {"error": str(error)}
            check(
                "the WhatsApp link works with no configuration",
                str(share.get("url", "")).startswith("https://wa.me/"),
                str(share.get("url"))[:120],
            )
        finally:
            # The service is stopped **properly**, not only killed.
            #
            # `python -m campus_pu web` starts a launcher that watches a
            # service process, so terminating the process that was started
            # here leaves the *child* running -- holding the extracted
            # directory open -- and the temporary directory then cannot be
            # removed on Windows.  The check that reported nothing because
            # of a lock is worse than a check that failed.
            stop_env = dict(os.environ)
            stop_env["PYTHONPATH"] = str(project)
            stop_env["PYTHONIOENCODING"] = "utf-8"
            try:
                subprocess.run(
                    [sys.executable, "-m", "campus_pu", "stop"],
                    cwd=str(project),
                    env=stop_env,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            except Exception:  # noqa: BLE001 - the kill below is the backstop
                pass
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
            # A moment for the handles to be released.
            time.sleep(1.0)
    finally:
        import shutil

        for _ in range(3):
            try:
                shutil.rmtree(root, ignore_errors=False)
                break
            except OSError:
                time.sleep(2.0)
        else:
            print(f"note: the extracted copy at {root} could not be removed")

    print()
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} check(s): {FAILURES}")
        return 1
    print("The bundle works from a clean extraction.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
