import socket
import ssl
import sys
import time


def get(host, path):
    ctx = ssl.create_default_context()
    start = time.time()
    try:
        raw = socket.create_connection((host, 443), timeout=10)
        sock = ctx.wrap_socket(server_hostname=host)
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
            "User-Agent: scriptbot/1.0\r\nConnection: close\r\n\r\n"
        )
        sock.sendall(req.encode())
        sock.settimeout(10)
        data = b""
        while len(data) < 3000:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        print(f"{host} -> {head[:40]!r} {time.time()-start:.1f}s")
        print(body[:500].decode(errors="replace"))
    except Exception as exc:
        print(f"{host} EXC {type(exc).__name__} {time.time()-start:.1f}s")


def main() -> int:
    get("apis.roblox.com", "/universes/v1/places/77900175935766/universe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
