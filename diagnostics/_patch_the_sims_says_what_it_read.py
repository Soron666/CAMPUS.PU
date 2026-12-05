"""A connection that says nothing is not a connection.

The SIMS card showed a green badge and the words "password saved".  The
badge said the credentials were saved, and nothing else: not when the
record was last read, not how much came back, and not why it failed
when it failed.  A student with a working SIMS account and an empty
record could not tell those two apart.

So four things change.

* **The sign-in is the form's own sign-in.**  CakePHP carries a token
  in the hidden fields of its forms and checks it when the form is
  posted.  A post without it is not the post the form makes: the
  sign-in fails quietly, and the page that comes back is neither the
  login form nor the student area -- so there was nothing to say why.
  The form is read first now, and its own fields are sent back with the
  username and the password.

* **Connecting reads the record.**  A sign-in that works is not a
  record that can be read: SIMS accepts the credentials and holds no
  attendance page at all.  So the record is read when the connector is
  connected, and what came back is kept beside it.

* **What came back is kept.**  When it was last read, how many records
  came back, and what went wrong when it did not.

* **The card says it, and the student can ask for it.**  "Connected,
  42 records, last read at 21:14" is an answer; a green badge is not.
  And there is a button that reads the record now, so the student can
  see whether it can be read without having to ask a question about it.

    C:\\Python314\\python.exe diagnostics\\_patch_the_sims_says_what_it_read.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    sims = ROOT / "campus_pu" / "integrations" / "sims.py"
    store = ROOT / "campus_pu" / "accounts.py"
    api = ROOT / "campus_pu" / "api" / "accounts.py"
    web = ROOT / "campus_pu" / "api" / "web" / "app.js"

    # -- 1. the form's own fields -----------------------------------------
    splice(
        sims,
        '''DEFAULT_BASE_URL = "http://sims.presidency.edu.bd"
''',
        '''DEFAULT_BASE_URL = "http://sims.presidency.edu.bd"

#: The inputs of a form, and the hidden ones among them.  CakePHP puts a
#: token in the hidden fields of its forms and checks it when the form is
#: posted, so the sign-in form has to be read before it is posted.
_INPUT_TAG = re.compile(r"<input\\b[^>]*>", re.IGNORECASE)
_INPUT_TYPE = re.compile(r"\\btype\\s*=\\s*[\\"\\']?hidden\\b", re.IGNORECASE)
_INPUT_NAME = re.compile(r"\\bname\\s*=\\s*[\\"\\']([^\\"\\']+)[\\"\\']", re.IGNORECASE)
_INPUT_VALUE = re.compile(r"\\bvalue\\s*=\\s*[\\"\\']([^\\"\\']*)[\\"\\']", re.IGNORECASE)


def _hidden_fields(body: str) -> dict[str, str]:
    """The hidden fields of a form, as the form carries them."""

    fields: dict[str, str] = {}
    for tag in _INPUT_TAG.findall(body or ""):
        if not _INPUT_TYPE.search(tag):
            continue
        name = _INPUT_NAME.search(tag)
        if not name:
            continue
        value = _INPUT_VALUE.search(tag)
        fields[name.group(1)] = value.group(1) if value else ""
    return fields
''',
        why="the hidden fields of a form are found",
    )

    splice(
        sims,
        '''    def login(self, password: str) -> "SimsSession":
        """Sign in with the student's own credentials.

        The form posts ``data[User][username]`` and
        ``data[User][password]``; the cookie that comes back is the
        session.  A failed sign-in raises :class:`SimsAuthError`.
        """

        if not self.username or not password:
            raise SimsAuthError("a SIMS username and password are both needed")
        body = self._post_form(
            "/users/login",
            {
                # The hidden field the real form carries.  CakePHP reads
                # it as the form's own declaration of the method, and a
                # post without it is not the post the form makes.
                "_method": "POST",
                "data[User][username]": self.username,
                "data[User][password]": password,
            },
        )
        if not self._looks_logged_in(body):
            raise SimsAuthError("SIMS did not accept that username and password")
        self._landing = body
        return self
''',
        '''    def login(self, password: str) -> "SimsSession":
        """Sign in with the student's own credentials.

        The form posts ``data[User][username]`` and
        ``data[User][password]``, **and the hidden fields the form itself
        carries**; the cookie that comes back is the session.  A failed
        sign-in raises :class:`SimsAuthError`.
        """

        if not self.username or not password:
            raise SimsAuthError("a SIMS username and password are both needed")
        fields = self._the_form_s_own_fields()
        fields["data[User][username]"] = self.username
        fields["data[User][password]"] = password
        body = self._post_form("/users/login", fields)
        if not self._looks_logged_in(body):
            raise SimsAuthError("SIMS did not accept that username and password")
        self._landing = body
        return self

    def _the_form_s_own_fields(self) -> dict[str, str]:
        """The hidden fields the sign-in form carries.

        CakePHP reads them when the form is posted, and a post without
        them is not the post the form makes.  The sign-in then fails
        quietly: the page comes back, it is neither the login form nor
        the student area, and there was nothing to say why.  So the form
        is read first, and its own fields are sent back with the
        username and the password.
        """

        fields: dict[str, str] = {"_method": "POST"}
        try:
            body = self._get("/users/login")
        except SimsError:
            # The form could not be read.  The sign-in is still tried:
            # a deployment that carries no token in its form works.
            return fields
        fields.update(_hidden_fields(body))
        fields.setdefault("_method", "POST")
        return fields
''',
        why="the sign-in is the form's own sign-in",
    )

    # -- 2. what was read is kept beside the connector --------------------
    splice(
        store,
        '''    @_serialised
    def disconnect(self, user: User, name: str) -> None:
''',
        '''    @_serialised
    def set_connector_extra(self, user: User, name: str, extra: dict[str, Any]) -> None:
        """Change what is kept beside a connector, and nothing else.

        The secret and the day it was connected are not touched: this is
        for what was **read** -- when it was last read, how much came
        back, and what went wrong when it did not -- and not for the
        connection itself.
        """

        import json

        current = self.connector_for(user, name)
        if current is None:
            return
        merged = dict(current.get("extra") or {})
        merged.update(extra)
        self._connection.execute(
            "UPDATE connectors SET extra = ? WHERE user_id = ? AND name = ?",
            (json.dumps(merged), user.id, name),
        )
        self._connection.commit()

    @_serialised
    def disconnect(self, user: User, name: str) -> None:
''',
        why="what was read is kept beside the connector",
    )

    # -- 3. the record is read, and the state kept ------------------------
    splice(
        api,
        '''def _check_sims(username: str, password: str) -> dict[str, Any]:
''',
        '''def _read_sims(username: str, password: str) -> dict[str, Any]:
    """Read the student's SIMS record and say what came back.

    A sign-in that works is not a record that can be read: SIMS can
    accept the credentials and hold no attendance page at all.  So the
    record is read, and what came back -- how many facts, and which
    pages failed -- is kept beside the connection.  The reason is kept
    too, in the reader's own words, so the panel can say "SIMS login
    failed" or "no attendance page found" instead of a badge.
    """

    session = sims_api.SimsSession(username=username)
    try:
        session.login(password)
        facts = session.read()
    except sims_api.SimsAuthError as error:
        return {
            "ok": False,
            "error": str(error) or "SIMS did not accept those credentials.",
            "facts": 0,
            "pages": 0,
        }
    except sims_api.SimsError as error:
        return {"ok": False, "error": str(error), "facts": 0, "pages": 0}
    errors = session.page_errors()
    return {
        "ok": bool(facts),
        "error": "; ".join(errors) if errors else "",
        "facts": len(facts),
        "pages": len(session.pages),
    }


def _the_state_of_a_read(state: dict[str, Any]) -> dict[str, Any]:
    """What a read of the record found, in the shape it is kept in."""

    import time

    return {
        "last_fetched_at": time.time(),
        "last_error": str(state.get("error") or ""),
        "facts_read": int(state.get("facts") or 0),
        "pages_read": int(state.get("pages") or 0),
        "read_ok": bool(state.get("ok")),
    }


def _sims_state(extra: dict[str, Any]) -> dict[str, Any]:
    """What is known about the last read of the student's SIMS record."""

    fetched = float(extra.get("last_fetched_at") or 0)
    facts = int(extra.get("facts_read") or 0)
    error = str(extra.get("last_error") or "")
    return {
        "last_fetched_at": fetched,
        "facts_read": facts,
        "last_error": error,
        "read_ok": bool(extra.get("read_ok")),
        "state": (
            "not read yet"
            if not fetched
            else ("read, " + str(facts) + " records")
            if not error
            else "the last read failed"
        ),
    }


def _check_sims(username: str, password: str) -> dict[str, Any]:
''',
        why="the record is read and the state kept",
    )

    splice(
        api,
        '''            store.connect(user, "sims", secret=secret, account=account.strip())
''',
        '''            store.connect(user, "sims", secret=secret, account=account.strip())
            # **The connection is not the record.**  The record is read
            # now, and what came back is kept beside the connection, so
            # the card can say "42 records, last read at 21:14" instead
            # of a green badge and nothing else.  A sign-in that works
            # and a record that cannot be read are two different
            # things, and the student has to be able to tell them apart.
            state = _read_sims(account.strip(), secret)
            store.set_connector_extra(user, "sims", _the_state_of_a_read(state))
''',
        why="connecting reads the record",
    )

    splice(
        api,
        '''            if name == "sims":
                # The account is the username, which is safe to show.
                # The password is *not* shown, not even partly: four
                # characters of somebody's SIMS password is four
                # characters of their password.
                entry["hint"] = "password saved"
''',
        '''            if name == "sims":
                # The account is the username, which is safe to show.
                # The password is *not* shown, not even partly: four
                # characters of somebody's SIMS password is four
                # characters of their password.
                entry["hint"] = "password saved"
                # What was read, and when.  The badge says the
                # credentials are saved; this says whether the record
                # can be read, which is the thing the student actually
                # wants to know.
                entry.update(_sims_state(extra))
''',
        why="the card is told what was read",
    )

    # -- 4. the student can ask for a read now ---------------------------
    splice(
        api,
        '''    @router.get("/me/connectors")
''',
        '''    @router.post("/me/connectors/{name}/test")
    def test_connector(name: str, request: Request) -> dict[str, Any]:
        """Read the connector's record now, and say what came back.

        The student presses one button and sees whether the record can
        be read -- without having to ask a question about it and wait
        for an answer that may not come.
        """

        if name != "sims":
            raise HTTPException(
                status_code=404, detail="Only the SIMS record can be tested."
            )
        user = _require_user(request)
        store = _store()
        credentials = store.connector_for(user, "sims")
        if not credentials or not credentials.get("secret"):
            raise HTTPException(status_code=400, detail="SIMS is not connected.")
        state = _read_sims(
            credentials.get("account", ""), credentials.get("secret", "")
        )
        store.set_connector_extra(user, "sims", _the_state_of_a_read(state))
        kept = store.connector_for(user, "sims") or {}
        return {"sims": _sims_state(kept.get("extra") or {})}

    @router.get("/me/connectors")
''',
        why="the student can ask for a read now",
    )

    # -- 5. the card says it ---------------------------------------------
    splice(
        web,
        '''      status.sims && status.sims.connected
        ? { hint: status.sims.account + (status.sims.hint ? " · " + status.sims.hint : "") }
        : null
    ));
''',
        '''      status.sims && status.sims.connected
        ? { hint: simsHint(status.sims) }
        : null,
      null,
      // A button that reads the record now, so the student can see
      // whether it can be read without asking a question about it.
      status.sims && status.sims.connected
        ? {
            label: "Test now",
            onClick: function (hint) {
              hint.textContent = "Reading the record\\u2026";
              api("/me/connectors/sims/test", { method: "POST" })
                .then(function (data) {
                  hint.textContent = simsHint((data && data.sims) || {});
                })
                .catch(function (error) {
                  hint.textContent = error.message;
                });
            }
          }
        : null
    ));
''',
        why="the card says what was read",
    )

    splice(
        web,
        '''  function connectorCard(name, title, description, formFields, onSubmit, connected, note, extraButton, connectedFields) {
''',
        '''  // What the SIMS card says about the record.
  //
  // "connected" says the credentials are saved.  It does not say the
  // record can be read -- and SIMS can accept a sign-in and hold no
  // attendance page at all.  So the card says when the record was last
  // read, how many records came back, and what went wrong when it did
  // not.  A green badge is not an answer; this is.
  function simsHint(sims) {
    var parts = [];
    if (sims.account) parts.push(sims.account);
    if (!sims.last_fetched_at) {
      parts.push("the record has not been read yet");
    } else {
      parts.push("last read " + momentOf(sims.last_fetched_at));
      parts.push(sims.facts_read + " records");
      if (sims.last_error) parts.push("last error: " + sims.last_error);
    }
    return parts.join(" · ");
  }

  function connectorCard(name, title, description, formFields, onSubmit, connected, note, extraButton, connectedFields) {
''',
        why="what the SIMS card says",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
