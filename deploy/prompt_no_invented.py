PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

anchor = "- Section methods (every control also takes Info and Flag):"
assert src.count(anchor) == 1

rule = (
    "- Call ONLY the methods listed above. `:Update()`, `:UpdateLabel()`,\n"
    "  `:SetTitle()`, `:SetSubtitle()` and `:SetText()` do not exist and crash at\n"
    "  runtime; wrap any optional call in `if window.SetFooter then ... end`.\n"
    "  A runtime error fails the whole delivery, so prefer a missing feature over\n"
    "  an invented method.\n"
)

src = src.replace(anchor, rule + anchor, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("prompt: only documented Snowy methods")
