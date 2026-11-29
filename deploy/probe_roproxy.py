import socket
import ssl
import sys
import time


def get(host, path):
    ctx = ssl.create_default_context()
    start = time.time()
    try:
        raw = socket.create_connection((host, 443), timeout=10)
        sock = ctx.wrap_socket(raw, server_hostname=host)
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
            "User-Agent: scriptbot/1.0\r\nConnection: close\r\n\r\n"
        )
        sock.sendall(req.encode())
        sock.settimeout(10)
        data = b""
        while len(data) < 4000:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        status = head.split(b"\r\n")[0] if head else b"?"
        print(f"{host}{path[:60]} -> {status.decode(errors='replace')} {time.time()-start:.1f}s body {len(body)}B")
        print("body:", body[:300])
    except Exception as exc:
        print(f"{host}{path[:40]} EXC {type(exc).__name__} {time.time()-start:.1f}s")


def main() -> int:
    get("search.roproxy.com", "/search-api/omni-search?searchQuery=blox%20fruits&sessionId=x&pageType=all")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
