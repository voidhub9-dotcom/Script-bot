PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\llm.py"
src = open(PATH, encoding="utf-8").read()

anchor = "- A load check can catch startup errors, but cannot prove a feature works."
extra = (
    "- Runtime safety rules (a startup error fails the whole delivery):\n"
    "  Never call `:Disconnect()` or `:Destroy()` on a value that may be nil.\n"
    "  Always guard: `if connection then connection:Disconnect() end`. Assign\n"
    "  every connection/variable before it is used, and never index a result\n"
    "  that can be nil (use `pcall` or an `if` check).\n"
)

assert src.count(anchor) == 1
src = src.replace(anchor, extra + anchor, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("runtime safety rules added to the system prompt")
