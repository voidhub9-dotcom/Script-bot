import socket
import ssl
import sys
import time


def main() -> int:
    ctx = ssl.create_default_context()
    start = time.time()
    try:
        raw = socket.create_connection(("games.roblox.com", 443), timeout=10)
        sock = ctx.wrap_socket(raw, server_hostname="games.roblox.com")
        req = (
            "GET /v1/games/list?model.keyword=blox%20fruits&model.maxRows=3 HTTP/1.1\r\n"
            "Host: games.roblox.com\r\n"
            "User-Agent: scriptbot/1.0\r\n"
            "Connection: close\r\n\r\n"
        )
        sock.sendall(req.encode())
        sock.settimeout(10)
        data = b""
        while len(data) < 6000:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        print(f"got {len(data)}B in {time.time()-start:.1f}s")
        print(data[:900])
    except Exception as exc:
        print(f"EXC {type(exc).__name__} {time.time()-start:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
