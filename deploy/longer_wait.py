PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''        """Wait (JoinKeeper joins can take minutes) for an executor in the game."""
        tries = 18 if wait else 1'''
new = '''        """Wait for an executor in the game; the phone join can take minutes."""
        tries = 40 if wait else 1'''
assert src.count(old) == 1
src = src.replace(old, new, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("executor wait extended to ~6.5 minutes")
