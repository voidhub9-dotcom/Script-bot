PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

# 1. drop the duplicated ANTI_AFK constant (the served connector owns it now)
start = src.index("ANTI_AFK = ")
end = src.index("class VerificationFailed", start)
src = src[:start] + src[end:]

# 2. enable the connector's built-in guard instead of appending dead code
old = """        lines = []
        if self.config.mcp_token:
            lines.append(f'getgenv().MCP_AUTH_TOKEN = {json.dumps(self.config.mcp_token)}')
        lines.append(f'getgenv().BridgeURL = {json.dumps(target)}')
        lines.append(
            f'loadstring(game:HttpGet({json.dumps(target + "/mobile-connector.luau")}))({json.dumps(target)})'
        )
        lines.append(ANTI_AFK)
        return "\\n".join(lines)"""
new = """        lines = []
        if self.config.mcp_token:
            lines.append(f'getgenv().MCP_AUTH_TOKEN = {json.dumps(self.config.mcp_token)}')
        lines.append('getgenv().MCP_EnableAntiAFK = true')
        lines.append(f'getgenv().BridgeURL = {json.dumps(target)}')
        lines.append(
            f'loadstring(game:HttpGet({json.dumps(target + "/mobile-connector.luau")}))({json.dumps(target)})'
        )
        return "\\n".join(lines)"""
if old in src:
    src = src.replace(old, new, 1)
    print("connector template updated")
else:
    print("WARN: connector template shape changed; inspect manually")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("pipeline normalised")
