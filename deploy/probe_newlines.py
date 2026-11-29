PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\store.py"
raw = open(PATH, "rb").read()
print("crlf count:", raw.count(b"\r\n"))
print("lf count:", raw.count(b"\n"))

s = open(PATH, encoding="utf-8").read()
target = "        self.sessions_dir = os.path.join(root, \"sessions\")\n        os.makedirs(self.sessions_dir, exist_ok=True)"
print("match without cr:", s.count(target))
s_cr = open(PATH, encoding="utf-8", newline="").read()
print("match with cr:", s_cr.count(target.replace("\n", "\r\n")))
