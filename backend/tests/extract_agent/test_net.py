import socket

import httpx
import pytest

from app.extract_agent.net import FetchRefused, fetch, page_text


def resolve(host, port, *args, **kwargs):
    address = host if host in {"127.0.0.1", "192.168.1.2", "10.0.0.1", "169.254.169.254", "::1"} else "8.8.8.8"
    return [(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_STREAM, 0, '', (address, port))]


def test_public_url_is_fetched():
    def handler(request):
        assert request.headers['user-agent'] == 'Tsumugi/1.0'
        return httpx.Response(200, stream=httpx.ByteStream(b'hello'), headers={'content-type': 'text/plain'})
    assert fetch('https://example.com/', max_bytes=5, transport=httpx.MockTransport(handler), resolve=resolve) == ('https://example.com/', b'hello', 'text/plain')


@pytest.mark.parametrize('host', ['127.0.0.1', '192.168.1.2', '10.0.0.1', '169.254.169.254', '::1'])
def test_loopback_private_and_link_local_hosts_are_refused(host):
    url = f'http://[{host}]/' if ':' in host else f'http://{host}/'
    with pytest.raises(FetchRefused):
        fetch(url, max_bytes=100, transport=httpx.MockTransport(lambda request: pytest.fail('request sent')), resolve=resolve)


def test_a_redirect_to_a_private_host_is_refused():
    def handler(request):
        assert request.headers['host'] == 'example.com'
        return httpx.Response(302, headers={'location': 'http://127.0.0.1:8765/api/settings'})
    with pytest.raises(FetchRefused):
        fetch('http://example.com/', max_bytes=100, transport=httpx.MockTransport(handler), resolve=resolve)


def test_more_than_five_redirects_is_refused():
    transport = httpx.MockTransport(lambda request: httpx.Response(302, headers={'location': '/next'}))
    with pytest.raises(FetchRefused):
        fetch('http://example.com/', max_bytes=100, transport=transport, resolve=resolve)


def test_body_over_the_cap_is_refused():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'123456')))
    with pytest.raises(FetchRefused, match='larger than'):
        fetch('http://example.com/', max_bytes=5, transport=transport, resolve=resolve)


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'ftp://example.com/file'])
def test_file_and_ftp_schemes_are_refused(url):
    with pytest.raises(FetchRefused):
        fetch(url, max_bytes=100, resolve=resolve)


def test_page_text_drops_script_and_tags():
    assert page_text(b'<p>Hello <b>world</b></p><script>bad()</script><style>bad</style>', 'text/html; charset=utf-8').strip() == 'Hello world'
    assert page_text(b'plain\xff', 'text/plain') == 'plain\ufffd'


def test_connection_uses_checked_ip_and_preserves_host_and_tls_name():
    def handler(request):
        assert request.url.host == '8.8.8.8'
        assert request.headers['host'] == 'example.com:8443'
        assert request.extensions['sni_hostname'] == 'example.com'
        return httpx.Response(200, stream=httpx.ByteStream(b'ok'))
    assert fetch('https://example.com:8443/path', max_bytes=2, transport=httpx.MockTransport(handler), resolve=resolve)[0] == 'https://example.com:8443/path'


def test_compressed_body_is_refused_before_decompression():
    import gzip

    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, stream=httpx.ByteStream(gzip.compress(b'x' * 10_000_000)),
        headers={'content-encoding': 'gzip'},
    ))
    with pytest.raises(FetchRefused, match='encoding'):
        fetch('http://example.com/', max_bytes=1, transport=transport, resolve=resolve)
