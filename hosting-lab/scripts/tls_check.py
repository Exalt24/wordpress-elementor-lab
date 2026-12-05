# LIFESPAN: permanent
"""Checks that a site answers over HTTPS with a certificate that is valid for its name, and that plain HTTP is sent to HTTPS.

    python hosting-lab/scripts/tls_check.py <ca-file> www.example.test shop.example.test [--https 127.0.0.1:8443] [--http 127.0.0.1:8081] [--min-days 7]

The connection goes to the local address but names each host in the handshake (SNI), so Python's own chain and hostname checks run against the
certificate authority file given. For each name the script asks for: a completed handshake, a certificate whose alternative names include the name,
at least --min-days (default 7) left before expiry (Caddy's local authority issues certificates that last about twelve hours and renews them itself, so the lab runs with 0.1), a page that answers (200, or a redirect inside the site), and a second handshake under a name that is NOT
on the certificate, which must be refused (by the client's name check or by the server). `cert_problems` and `redirect_problems` are the pure rules the tests call.
"""
import socket
import ssl
import sys
import time

MIN_DAYS = 7
GOOD_STATUS = (200, 301, 302, 303, 307, 308)


def cert_problems(cert, host, now=None, min_days=MIN_DAYS):
    found = []
    names = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
    if not any(n == host or (n.startswith("*.") and "." in host and host.split(".", 1)[1] == n[2:]) for n in names):
        found.append("the certificate names %s, not %s" % (names or "nothing", host))
    left = (ssl.cert_time_to_seconds(cert["notAfter"]) - (now if now is not None else time.time())) / 86400.0
    if left < min_days:
        found.append("the certificate has %.1f days left, the floor is %g" % (left, min_days))
    return found


def redirect_problems(status, location, host):
    if status not in (301, 302, 307, 308):
        return ["plain HTTP answered %s, expected a redirect" % status]
    if not (location or "").startswith("https://" + host):
        return ["plain HTTP redirects to %r, expected https://%s" % (location, host)]
    return []


def https_get(address, ca_file, host):
    """Returns (certificate, status line). The handshake is verified against ca_file under the name `host`."""
    ip, _, port = address.rpartition(":")
    ctx = ssl.create_default_context(cafile=ca_file)
    with socket.create_connection((ip, int(port)), timeout=10) as raw:
        with ctx.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
            tls.sendall(("GET / HTTP/1.1\r\nHost: %s:%s\r\nConnection: close\r\n\r\n" % (host, port)).encode())
            first = tls.recv(200).split(b"\r\n", 1)[0].decode("latin-1")
    return cert, first


def http_get(address, host):
    ip, _, port = address.rpartition(":")
    with socket.create_connection((ip, int(port)), timeout=10) as s:
        s.sendall(("GET / HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n" % host).encode())
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 8000:
            chunk = s.recv(2000)
            if not chunk:
                break
            data += chunk
    head = data.decode("latin-1").split("\r\n\r\n", 1)[0].split("\r\n")
    status = int(head[0].split()[1]) if head and len(head[0].split()) > 1 else 0
    location = next((h.split(":", 1)[1].strip() for h in head[1:] if h.lower().startswith("location:")), "")
    return status, location


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    opts = {argv[i]: argv[i + 1] for i in range(len(argv) - 1) if argv[i].startswith("--")}
    args = [a for a in args if a not in opts.values()]
    if len(args) < 2:
        print(__doc__)
        return 2
    ca_file, hosts = args[0], args[1:]
    https_addr, http_addr = opts.get("--https", "127.0.0.1:8443"), opts.get("--http", "127.0.0.1:8081")
    min_days = float(opts.get("--min-days", MIN_DAYS))
    bad = 0
    for host in hosts:
        problems = []
        try:
            cert, status_line = https_get(https_addr, ca_file, host)
            problems += cert_problems(cert, host, min_days=min_days)
            code = int(status_line.split()[1]) if len(status_line.split()) > 1 else 0
            if code not in GOOD_STATUS:
                problems.append("the page answered %r" % status_line)
        except (ssl.SSLError, OSError) as e:
            problems.append("the HTTPS handshake failed: %s" % e)
        try:
            https_get(https_addr, ca_file, "not-on-the-certificate." + host)
            problems.append("a handshake under a name that is not on the certificate was accepted")
        except (ssl.SSLError, OSError):
            pass   # refused, either by the client's name check or by the server alerting on an unknown name
        try:
            problems += redirect_problems(*http_get(http_addr, host), host)
        except OSError as e:
            problems.append("plain HTTP did not answer: %s" % e)
        print(("PASS  " if not problems else "FAIL  ") + host + ("" if not problems else ": " + "; ".join(problems)))
        bad += bool(problems)
    print("%d of %d hosts pass" % (len(hosts) - bad, len(hosts)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
