import socket
import ssl
import sys
import time


def attempt(label, headers):
    ctx = ssl.create_default_context()
    start = time.time()
    try:
        raw = socket.create_connection(("apis.roblox.com", 443), timeout=8)
        sock = ctx.wrap_socket(raw, server_hostname="apis.roblox.com")
        path = "/search-api/omni-search?searchQuery=test&sessionId=x&pageType=all"
        lines = [f"GET {path} HTTP/1.1", "Host: apis.roblox.com"] + headers + ["Connection: close", "", ""]
        sock.sendall("\r\n".join(lines).encode())
        sock.settimeout(8)
        data = sock.recv(200)
        print(f"{label} -> got {len(data)}B in {time.time()-start:.1f}s: {data[:60]!r}", flush=True)
    except Exception as exc:
        print(f"{label} EXC {type(exc).__name__} {time.time()-start:.1f}s", flush=True)
    finally:
        try:
            sock.close()
        except Exception:
            pass


def main() -> int:
    attempt("minimal", ["User-Agent: scriptbot/1.0"])
    attempt("aio-headers", ["User-Agent: scriptbot/1.0", "Accept: */*", "Accept-Encoding: gzip, deflate"])
    attempt("curl-ua", ["User-Agent: curl/8.0", "Accept: */*"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
