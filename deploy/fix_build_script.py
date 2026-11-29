PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\deploy\build_companion_apk.ps1"
src = open(PATH, encoding="utf-8").read()

old = "    -nowarn -source 8 -target 8 `\n    -bootclasspath $Jar `\n    -classpath $Jar `"
new = "    -nowarn -source 8 -target 8 `\n    -classpath $Jar `"
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("javac args fixed")
