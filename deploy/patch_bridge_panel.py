import io

PATH = "/home/ubuntu/mcp-mobile/src/bridge/handlers/server/primary.ts"
src = open(PATH, encoding="utf-8").read()
old = '''    if (pathname === "/api/admin-session")
        return true;'''
new = '''    if (pathname === "/api/admin-session")
        return true;
    // Public game-selection feed for the JoinKeeper phone app: only the
    // most recently used game channel (place id + title). No client,
    // token, or session details are exposed here.
    if (pathname === "/api/panel")
        return true;'''
assert src.count(old) == 1, src.count(old)
open(PATH, "w", encoding="utf-8", newline="").write(src.replace(old, new, 1))
print("patched")
