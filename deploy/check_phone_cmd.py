PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()
for needle in ('name="phone"', "name='phone'", "Phone status", "def _phone", "phone_status"):
    print(repr(needle), "->", src.count(needle))
