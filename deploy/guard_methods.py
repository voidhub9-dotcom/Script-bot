PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''        (bool(re.search(r"\\bCallback\\s*=\\s*function\\s*\\([^)]*\\)\\s*end\\b", code)),
         "empty UI callback found"),
    )
    return [message for failed, message in checks if failed]'''

new = '''        (bool(re.search(r"\\bCallback\\s*=\\s*function\\s*\\([^)]*\\)\\s*end\\b", code)),
         "empty UI callback found"),
        # Methods that do not exist on the Snowy v2 objects. The model likes to
        # invent these, and they only fail once the script runs in game.
        (bool(re.search(r"\\:\\s*(?:Update|UpdateLabel|SetTitle|SetSubtitle|SetText)\\s*\\(", code)),
         "calls an undefined Snowy method (Update/UpdateLabel/SetTitle/SetText)"),
    )
    return [message for failed, message in checks if failed]'''

assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("static guard against invented Snowy methods added")
