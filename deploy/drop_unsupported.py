PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

old = '''_RETRY_CONTRACT = (
    "OUTPUT REQUIREMENTS: Return the complete Luau file as ONE program inside a single ```lua code fence; "
    "no planning, no analysis and no prose before the program. "
    "MANDATORY: load Snowy-Ui-Library from its documented URL, call Library:Window({...}), "
    "create the UI Settings tab, and define getgenv().SnowyStudiosUnload for cleanup. "
    "Keep the program compact and working; do not output incomplete snippets, TODOs, or another UI library."
)'''

new = '''_RETRY_CONTRACT = (
    "OUTPUT REQUIREMENTS: Return the complete Luau file as ONE program inside a single ```lua code fence; "
    "no planning, no analysis and no prose before the program. "
    "MANDATORY: load Snowy-Ui-Library from its documented URL, call Library:Window({...}), "
    "create the UI Settings tab, and define getgenv().SnowyStudiosUnload for cleanup. "
    "Keep the program compact and working; do not output incomplete snippets, TODOs, or another UI library. "
    "DROP UNSUPPORTED FEATURES: if a requested feature needs a remote or instance you have not "
    "evidence-bound, omit its toggle or button completely and say it was skipped. A control whose "
    "callback does nothing, or that calls a remote you never bound, fails the audit and the whole "
    "delivery; fewer working features is always better than a placeholder."
)'''

assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("retry contract: drop unsupported features")
