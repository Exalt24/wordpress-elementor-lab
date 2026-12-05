# LIFESPAN: permanent
"""The scope rule for every request this lab sends: only the lab's own WordPress. A host outside the allowlist is refused before any socket opens."""
from urllib.parse import urlsplit

# 127.0.0.1 and localhost are the published loopback port, "wordpress" is the service name on the stack's own Docker network.
ALLOWED_HOSTS = ("127.0.0.1", "localhost", "wordpress")


class OutOfScope(Exception):
    pass


def host_of(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def in_scope(url):
    try:
        parts = urlsplit(url)
        # A URL with a user name in front of the host (http://a@b@127.0.0.1/) is refused outright: parsers disagree about which host it means.
        return parts.scheme in ("http", "https") and parts.username is None and parts.password is None and host_of(url) in ALLOWED_HOSTS
    except ValueError:
        return False


def require(url):
    if not in_scope(url):
        raise OutOfScope("refusing %s: only %s are in scope for this lab" % (url, ", ".join(ALLOWED_HOSTS)))
    return url
