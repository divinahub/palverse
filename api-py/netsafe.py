"""Outgoing requests to URLs a workspace gives us (its MCP servers and their sign-in servers): never to this server's own network.

check(url) refuses anything but https to a host whose every address is public (no loopback, private, link-local such as the
cloud metadata address 169.254.169.254, multicast or reserved ranges). urlopen() checks the URL and every redirect again, and
never follows https to http. A self-hosted copy that runs its MCP servers on a private network sets PV_ALLOW_PRIVATE_URLS=1.

DNS can change between the check and the connection (rebinding); the https requirement (a valid certificate for the name) is
what keeps that from reaching plain internal services."""
import ipaddress, os, socket, urllib.parse, urllib.request

ALLOW_PRIVATE = os.environ.get('PV_ALLOW_PRIVATE_URLS') == '1'


class UnsafeURL(ValueError):
    pass


def check(url):
    """-> url, or UnsafeURL with a reason a person can act on."""
    u = urllib.parse.urlsplit(str(url or ''))
    if u.scheme != 'https' or not u.hostname: raise UnsafeURL('only https addresses are allowed')
    if u.username or u.password: raise UnsafeURL('the address cannot contain a user name or password')
    if ALLOW_PRIVATE: return url
    try: infos = socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError): raise UnsafeURL(f'{u.hostname} could not be found') from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if getattr(ip, 'ipv4_mapped', None): ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise UnsafeURL(f'{u.hostname} points to a private or local network address, which is not allowed')
    return url


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl)  # https only, public addresses only: a redirect cannot lead into our own network
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_Redirects)


def urlopen(req, timeout=20):
    """urllib.request.urlopen for an untrusted URL (a Request or a str)."""
    check(req.full_url if isinstance(req, urllib.request.Request) else req)
    return _opener.open(req, timeout=timeout)
