PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

old = """- Load only Snowy UI from
  https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi
  with the CDN equivalent as a fallback. Guard fetch/load failures and show a
  clear error. Do not fetch a second UI library or execute unrelated code."""

new = """- Load only Snowy UI, trying sources in this order and falling back on failure:
  1) `getgenv().BridgeURL .. "/snowy.luau"` when BridgeURL is set (same host as
     the connector, always reachable from the phone),
  2) https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi
  3) https://cdn.jsdelivr.net/gh/0x1s2s/Snowy-Ui-Library@main/SnowyUi
  Wrap each attempt in pcall with a short timeout guard; if every source fails,
  show a clear error and do not continue building the UI. Do not fetch a second
  UI library or execute unrelated code."""

assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("prompt prefers the bridge-hosted library")
