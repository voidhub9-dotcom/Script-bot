import socket
import ssl
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    ctx = ssl.create_default_context()
    raw = socket.create_connection(("apis.roblox.com", 443), timeout=12)
    print("tcp ok", raw.getpeername(), flush=True)
    sock = ctx.wrap_socket(raw, server_hostname="apis.roblox.com")
    print("tls ok", sock.version(), flush=True)
    req = (
        "GET /search-api/omni-search?searchQuery=blox%20fruits&sessionId=x&pageType=all HTTP/1.1\r\n"
        "Host: apis.roblox.com\r\n"
        "User-Agent: scriptbot/1.0\r\n"
        "Connection: close\r\n\r\n"
    )
    sock.sendall(req.encode())
    sock.settimeout(12)
    data = b""
    try:
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > 3000:
                break
    except Exception as exc:
        print("read EXC", type(exc).__name__, exc, flush=True)
    print("bytes:", len(data))
    print(data[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
