PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\tests\test_mcp.py"
src = open(PATH, encoding="utf-8").read()

old_lines = [
    '''    if "SBSpyRead" in code or "SBSpy" in code:''',
    '''        return ('{"{\\"remote\\":\\"BuyEgg\\",\\"method\\":\\"FireServer\\",''',
    '''                '\\"args\\":[100]}",n=1}')''',
]
old = "\n".join(old_lines)
assert src.count(old) == 1, src.count(old)

new_lines = [
    '''    if "SBSpyRead" in code or "SBSpy" in code:''',
    '''        # Mirror the real bridge: the JSON payload is a JSON-encoded string, ''',
    '''        # so inner quotes arrive backslash-escaped.''',
    '''        return ('{"{\\\\"remote\\\\":\\\\"BuyEgg\\\\",\\\\"method\\\\":\\\\"FireServer\\\\",''',
    '''                '\\\\"args\\\\":[100]}",n=1}')''',
]
new = "\n".join(new_lines)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("mock fixed")
