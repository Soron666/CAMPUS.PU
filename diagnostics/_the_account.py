import pathlib, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
settings = Settings.from_env()
store = AccountStore(pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key))
user = store.get_user_by_email("241337037@student.presidency.edu.bd")
print("id:", user.id)
print("name:", repr(user.name))
print("email:", repr(user.email))
print("attrs:", [a for a in dir(user) if not a.startswith("_")])
