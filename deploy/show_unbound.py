PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\feature_audit.py"
src = open(PATH, encoding="utf-8").read()
idx = src.find("UNBOUND_REMOTE")
print(src[max(0, idx - 700): idx + 500])
