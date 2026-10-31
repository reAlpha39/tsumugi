"""Fetch public web pages for the extract agent."""

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from app.translation.runners import USER_AGENT


class FetchRefused(ValueError):
    pass


def fetch(url: str, *, max_bytes: int, transport: httpx.BaseTransport | None = None,
          resolve=socket.getaddrinfo, check=lambda: None) -> tuple[str, bytes, str]:
    with httpx.Client(transport=transport, follow_redirects=False,
                      headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}, trust_env=False,
                      limits=httpx.Limits(max_keepalive_connections=0)) as client:
        for hop in range(6):
            check()
            parsed = urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise FetchRefused("Only HTTP and HTTPS URLs are allowed")
            addresses = resolve(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
            check()
            if not addresses:
                raise FetchRefused("Host has no addresses")
            for address in addresses:
                ip = ipaddress.ip_address(address[4][0])
                if (ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast
                        or ip.is_reserved or ip.is_unspecified):
                    raise FetchRefused("Host resolves to a non-public address")
            original = httpx.URL(url)
            pinned = original.copy_with(host=addresses[0][4][0])
            with client.stream("GET", pinned, headers={"Host": original.netloc.decode("ascii")},
                               extensions={"sni_hostname": parsed.hostname}) as response:
                if response.is_redirect and "location" in response.headers:
                    if hop == 5:
                        raise FetchRefused("More than five redirects")
                    url = urljoin(str(original), response.headers["location"])
                    continue
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
                    raise FetchRefused("Unsupported content encoding")
                body = bytearray()
                for chunk in response.iter_raw():
                    check()
                    if len(chunk) > max_bytes - len(body):
                        raise FetchRefused(f"larger than {max_bytes} bytes")
                    body.extend(chunk)
                check()
                return str(original), bytes(body), response.headers.get("content-type", "")
    raise FetchRefused("More than five redirects")


class _PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def page_text(body: bytes, content_type: str) -> str:
    text = body.decode("utf-8", errors="replace")
    if content_type.split(";", 1)[0].strip().lower() != "text/html":
        return text
    parser = _PageText()
    parser.feed(text)
    parser.close()
    return "".join(parser.parts)
