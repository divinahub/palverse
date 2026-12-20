"""Capture one public HTTPS page in a fresh Chrome context."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
import select
import shutil
import socket
import sys
import threading
from urllib.parse import urlsplit


def public_addresses(host):
    # Connect to a validated numeric address. Never have the socket resolve the name again.
    addresses = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError('Only public HTTPS pages are supported.')
    if not addresses:
        raise ValueError('The page has no public IPv4 address.')
    return addresses


def destination(url):
    if not isinstance(url, str) or len(url) > 2000 or any(ord(c) <= 32 for c in url):
        raise ValueError('Enter a public HTTPS URL.')
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.port not in (None, 443)
            or parsed.username is not None or parsed.password is not None):
        raise ValueError('Enter a public HTTPS URL on port 443.')
    return parsed.hostname


class PublicProxy(BaseHTTPRequestHandler):
    """Tunnel HTTPS only, including redirects and subresources, to public IPv4 addresses."""
    timeout = 8

    def log_message(self, *_args):
        pass

    def do_CONNECT(self):
        try:
            host = destination('https://' + self.path)
            if self.path.lower() != f'{host}:443'.lower():
                raise ValueError('Invalid proxy destination.')
            upstream = self.connect_public(host)
        except (OSError, ValueError):
            self.send_error(403)
            return

        with upstream:
            self.send_response(200, 'Connection established')
            self.end_headers()
            peers = {self.connection: upstream, upstream: self.connection}
            try:
                while True:
                    ready, _, _ = select.select(list(peers), [], [], self.timeout)
                    if not ready:
                        break
                    for source in ready:
                        data = source.recv(65536)
                        if not data:
                            return
                        peers[source].sendall(data)
            except OSError:
                pass

    @staticmethod
    def connect_public(host):
        for family, kind, proto, _, address in public_addresses(host):
            upstream = socket.socket(family, kind, proto)
            try:
                upstream.settimeout(PublicProxy.timeout)
                upstream.connect(address)
                return upstream
            except OSError:
                upstream.close()
        raise OSError('Could not connect to the page.')


def capture(url, screenshot):
    public_addresses(destination(url))

    from playwright.sync_api import sync_playwright

    binary = os.environ.get('PALVERSE_CHROME_BIN') or next(
        (path for name in ('google-chrome', 'chromium', 'chromium-browser') if (path := shutil.which(name))), None
    )
    if not binary:
        raise ValueError('Install Chrome or Chromium, or configure PALVERSE_CHROME_BIN.')
    with ThreadingHTTPServer(('127.0.0.1', 0), PublicProxy) as proxy:
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=binary, headless=True, chromium_sandbox=True, timeout=10000,
                    args=['--disable-quic', '--disable-background-networking',
                          '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
                          '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                          '--proxy-bypass-list=<-loopback>',
                          f'--proxy-server=http://127.0.0.1:{proxy.server_port}'],
                )
                try:
                    context = browser.new_context(accept_downloads=False, service_workers='block',
                                                  viewport={'width': 1280, 'height': 900})
                    context.route_web_socket('**/*', lambda route: route.close())
                    page = context.new_page()
                    response = page.goto(url, wait_until='domcontentloaded', timeout=18000)
                    if not response or not response.ok:
                        status = response.status if response else 'no response'
                        raise ValueError(f'Chrome could not load the page ({status}).')
                    destination(page.url)
                    result = {'url': page.url, 'title': page.title(),
                              'text': page.evaluate('document.body?.innerText.slice(0, 20000) || ""')}
                    if screenshot:
                        image = page.screenshot(timeout=8000, animations='disabled')
                        result['data'] = base64.b64encode(image).decode('ascii')
                    return result
                finally:
                    browser.close()
        finally:
            proxy.shutdown()
            thread.join()


def main():
    try:
        request = json.load(sys.stdin)
        result = capture(request.get('url'), request.get('screenshot') is True)
    except (OSError, ValueError, ImportError) as exc:
        result = {'error': str(exc)}
    except Exception as exc:
        print(f'Chrome capture failed: {type(exc).__name__}', file=sys.stderr)
        result = {'error': 'Chrome could not capture the page. Check that Chrome starts with its sandbox enabled.'}
    print(json.dumps(result))


if __name__ == '__main__':
    main()
