"""Name the copy of CAMPUS.PU that the student is talking to.

A student with several copies on the machine signs in to the wrong one
and is told the password is wrong -- for an address that is right, on
the copy where the account lives.  So the service says which copy it
is, and what to do about it.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
TARGET = ROOT / "campus_pu" / "api" / "accounts.py"

OLD_LOGIN = '''        try:
            user = _store().authenticate(payload.email, payload.password)
        except ValueError as error:
            raise HTTPException(status_code=401, detail=str(error)) from error
'''

NEW_LOGIN = '''        try:
            user = _store().authenticate(payload.email, payload.password)
        except ValueError as error:
            # The address may be known to **another copy** of the
            # assistant and not to this one.  Each copy keeps its own
            # accounts, so a student with two copies signs in to the
            # wrong one and is told the password is wrong -- for an
            # address that is right on the copy where the account lives.
            #
            # So this copy says which one it is.
            if _store().get_user_by_email(payload.email) is None:
                raise HTTPException(
                    status_code=401,
                    detail=(
                        "There is no account for that address on this copy of "
                        "CAMPUS.PU. Each copy keeps its own accounts, so you are "
                        "either on a different copy than the one you signed up "
                        "on, or the account has to be created here. This copy "
                        "is: " + str(settings.root)
                    ),
                ) from error
            raise HTTPException(status_code=401, detail=str(error)) from error
'''

OLD_SIGNUP = '''        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
'''

NEW_SIGNUP = '''        except ValueError as error:
            # The address is already here.  That is the one case where
            # the copy matters: the account exists, so the student is
            # on the right copy and only the password was wrong.
            raise HTTPException(
                status_code=400,
                detail=(
                    str(error)
                    + " This copy of CAMPUS.PU is: "
                    + str(settings.root)
                ),
            ) from error
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "_settings().root" in text:
        print("already patched")
        return 0
    for old, new in ((OLD_LOGIN, NEW_LOGIN), (OLD_SIGNUP, NEW_SIGNUP)):
        if old not in text:
            print("NOT FOUND:", old.splitlines()[0][:70])
            return 1
        text = text.replace(old, new, 1)
    TARGET.write_text(text, encoding="utf-8")
    print("patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
