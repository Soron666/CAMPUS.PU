"""The address of SIMS is a setting, not a word in the code.

The connector had the university's student information system written
down in it: the default of the session class, and the two places that
open a session.  So a deployment that keeps its student record
somewhere else could not say so, and the connector could not be pointed
at a SIMS of the test's own making -- which is why the end-to-end test
of the sign-in and the attendance had no way to exist.

So the address is a setting, read from the environment like every other
one (``CAMPUS_PU_SIMS_BASE_URL``), and the two places that open a
session are given it.  The default is the university's own address, so
nothing changes for the student.

The files are patched with the bytes, and each one keeps its line
endings.

Every piece is checked for **being there already** before it is looked
for.  A piece that has been replaced often still contains the text it
replaced -- the new block ends with the old one -- so a script that
only looks for the old text finds it again and patches twice.  That is
what happened the first time this was run, and the file had the setting
in it twice.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "campus_pu" / "config.py"
PERSONAL = ROOT / "campus_pu" / "personal.py"
ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"


def patch(data: bytes, old: str, new: str, eol: str) -> tuple[bytes, bool]:
    """Replace a piece of a file, keeping its line endings."""

    old_b = old.replace("\n", eol).encode("utf-8")
    new_b = new.replace("\n", eol).encode("utf-8")
    if data.count(new_b) >= 1:
        return data, False  # already done
    found = data.count(old_b)
    if found != 1:
        raise SystemExit(
            "the piece to replace was found %d times in %s, so nothing was changed"
            % (found, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b), True


def patch_config() -> None:
    data = CONFIG.read_bytes()

    # 1. The setting.
    data, _ = patch(
        data,
        """    phone_dir: Path = shared_accounts_dir() / "phone"

    # --- who is using it ---------------------------------------------------
""",
        """    phone_dir: Path = shared_accounts_dir() / "phone"

    # --- where the student's record is -----------------------------------
    #: Where SIMS is.  It is a setting and not a word in the code, so a
    #: deployment that keeps its student record somewhere else can say
    #: so -- and so the connector can be pointed at a SIMS of a test's
    #: own making, which is how the end-to-end test of the sign-in and
    #: the attendance is written.
    sims_base_url: str = "http://sims.presidency.edu.bd"

    # --- who is using it ---------------------------------------------------
""",
        "\n",
    )

    # 2. And it is read from the environment like every other one.
    data, _ = patch(
        data,
        """            phone_dir=pick("phone_dir", Path),
            top_k_lexical=pick("top_k_lexical", int),
""",
        """            phone_dir=pick("phone_dir", Path),
            sims_base_url=pick("sims_base_url", str),
            top_k_lexical=pick("top_k_lexical", int),
""",
        "\n",
    )

    CONFIG.write_bytes(data)
    print("config.py patched")


def patch_personal() -> None:
    data = PERSONAL.read_bytes()

    data, _ = patch(
        data,
        """    def _fetch_sims(self, credentials: dict[str, Any]) -> dict[str, Any]:
        \"\"\"Read the student's SIMS record.\"\"\"

        session = sims_api.SimsSession(username=credentials.get("account", ""))
""",
        """    def _sims_base_url(self) -> str:
        \"\"\"Where SIMS is.

        The address is a setting, so a deployment that keeps its student
        record somewhere else can say so.
        \"\"\"

        given = str(getattr(self.settings, "sims_base_url", "") or "")
        return given or sims_api.DEFAULT_BASE_URL

    def _fetch_sims(self, credentials: dict[str, Any]) -> dict[str, Any]:
        \"\"\"Read the student's SIMS record.\"\"\"

        session = sims_api.SimsSession(
            username=credentials.get("account", ""),
            base_url=self._sims_base_url(),
        )
""",
        "\n",
    )

    PERSONAL.write_bytes(data)
    print("personal.py patched")


def patch_accounts() -> None:
    data = ACCOUNTS.read_bytes()

    # 1. The read takes the address.
    data, _ = patch(
        data,
        """def _read_sims(username: str, password: str) -> dict[str, Any]:
""",
        """def _read_sims(username: str, password: str, base_url: str = "") -> dict[str, Any]:
""",
        "\n",
    )

    data, _ = patch(
        data,
        """    session = sims_api.SimsSession(username=username)
    try:
        session.login(password)
        facts = session.read()
""",
        """    session = sims_api.SimsSession(
        username=username, base_url=base_url or sims_api.DEFAULT_BASE_URL
    )
    try:
        session.login(password)
        facts = session.read()
""",
        "\n",
    )

    # 2. And so does the check.
    data, _ = patch(
        data,
        """def _check_sims(username: str, password: str) -> dict[str, Any]:
""",
        """def _check_sims(username: str, password: str, base_url: str = "") -> dict[str, Any]:
""",
        "\n",
    )

    data, _ = patch(
        data,
        """    session = sims_api.SimsSession(username=username)
    try:
        session.login(password)
    except sims_api.SimsAuthError:
""",
        """    session = sims_api.SimsSession(
        username=username, base_url=base_url or sims_api.DEFAULT_BASE_URL
    )
    try:
        session.login(password)
    except sims_api.SimsAuthError:
""",
        "\n",
    )

    # 3. The three places that check and the one that reads are given it.
    data, _ = patch(
        data,
        """            check = _check_sims(payload.sims_username.strip(), payload.sims_password)
            if check["ok"]:
                store.connect(
                    user,
""",
        """            check = _check_sims(
                payload.sims_username.strip(),
                payload.sims_password,
                settings.sims_base_url,
            )
            if check["ok"]:
                store.connect(
                    user,
""",
        "\n",
    )

    data, _ = patch(
        data,
        """            check = _check_sims(payload.sims_username.strip(), payload.sims_password)
            if check["ok"]:
                store.connect(
                    student,
""",
        """            check = _check_sims(
                payload.sims_username.strip(),
                payload.sims_password,
                settings.sims_base_url,
            )
            if check["ok"]:
                store.connect(
                    student,
""",
        "\n",
    )

    data, _ = patch(
        data,
        """                check = _check_sims(account.strip(), secret)
""",
        """                check = _check_sims(account.strip(), secret, settings.sims_base_url)
""",
        "\n",
    )

    data, _ = patch(
        data,
        """            state = _read_sims(account.strip(), secret)
""",
        """            state = _read_sims(account.strip(), secret, settings.sims_base_url)
""",
        "\n",
    )

    ACCOUNTS.write_bytes(data)
    print("api/accounts.py patched")


if __name__ == "__main__":
    patch_config()
    patch_personal()
    patch_accounts()
