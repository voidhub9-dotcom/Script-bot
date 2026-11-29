import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RAW = '{"{"remote":"BuyEgg","method":"FireServer","args":[100]}",n=1}'

BODY = RAW[1:]
m = re.search(r",n=\d+\}$", RAW)
print("tail match:", m.group(0) if m else None)
body = RAW[1:m.start()] if m else RAW[1:-1]
print("BODY:", ascii(body))

import pipeline

# replicate with prints
text = RAW.strip()
mm = re.search(r",n=\d+\}$", text)
b2 = text[1:mm.start()] if mm else text[1:-1]
print("body2:", ascii(b2[:60]))
for mm2 in re.finditer(r'"((?:[^"\\]|\\.)*)"', b2):
    print("MATCH:", ascii(mm2.group(0))[:60], "-> GROUP:", ascii(mm2.group(1))[:60])
