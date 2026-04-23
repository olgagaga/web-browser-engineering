"""
Integration tests for browser.py. All tests make real network requests.

  1. Socket reuse (Exercise 1-6): two requests to the same host reuse the socket.
  2. Content reading (Exercise 1-6): chunked and Content-Length paths both work.
     - example.org  → Transfer-Encoding: chunked, no Content-Length
     - info.cern.ch → Content-Length, no Transfer-Encoding
  3. Redirects (Exercise 1-7): 3xx responses are followed, relative Location
     headers are resolved against the original host, and the redirect limit raises.
     - httpbin.org/redirect/1   → one hop, relative Location (/get)
     - httpbin.org/redirect/3   → three hops via relative Locations
"""

import unittest
import browser


def _close_cached_sockets():
    for s in browser._socket_cache.values():
        try:
            s.close()
        except Exception:
            pass
    browser._socket_cache.clear()


class TestSocketReuse(unittest.TestCase):
    """Socket created on first request is reused on subsequent requests to the same host."""

    def setUp(self):
        _close_cached_sockets()
        self.sockets_created = 0
        self._original_socket = browser.socket.socket

        def counting_socket(*args, **kwargs):
            self.sockets_created += 1
            return self._original_socket(*args, **kwargs)

        browser.socket.socket = counting_socket

    def tearDown(self):
        browser.socket.socket = self._original_socket
        _close_cached_sockets()

    def test_first_request_creates_one_socket(self):
        browser.URL("http://example.org/").request()
        self.assertEqual(self.sockets_created, 1)

    def test_second_request_to_same_host_reuses_socket(self):
        browser.URL("http://example.org/").request()
        before = self.sockets_created
        browser.URL("http://example.org/").request()
        self.assertEqual(self.sockets_created, before, "second request should not open a new socket")

    def test_different_hosts_create_separate_sockets(self):
        browser.URL("http://example.org/").request()
        browser.URL("http://info.cern.ch/").request()
        self.assertEqual(self.sockets_created, 2)


class TestChunkedEncoding(unittest.TestCase):
    """example.org returns Transfer-Encoding: chunked with no Content-Length."""

    def setUp(self):
        _close_cached_sockets()

    def tearDown(self):
        _close_cached_sockets()

    def test_response_is_non_empty_string(self):
        body = browser.URL("http://example.org/").request()
        self.assertIsInstance(body, str)
        self.assertGreater(len(body), 0)

    def test_response_contains_html(self):
        body = browser.URL("http://example.org/").request()
        self.assertIn("<html", body.lower())


class TestContentLength(unittest.TestCase):
    """info.cern.ch returns Content-Length with no Transfer-Encoding."""

    def setUp(self):
        _close_cached_sockets()

    def tearDown(self):
        _close_cached_sockets()

    def test_response_length_matches_content_length_header(self):
        import socket as sock
        s = sock.socket(sock.AF_INET, sock.SOCK_STREAM, sock.IPPROTO_TCP)
        s.connect(("info.cern.ch", 80))
        s.send(b"GET / HTTP/1.1\r\nHost: info.cern.ch\r\nConnection: close\r\nUser-Agent: test\r\n\r\n")
        r = s.makefile("rb")
        r.readline()  # status line
        headers = {}
        while True:
            line = r.readline().decode("utf8")
            if line == "\r\n":
                break
            k, v = line.split(":", 1)
            headers[k.casefold()] = v.strip()
        declared = int(headers["content-length"])
        s.close()

        body = browser.URL("http://info.cern.ch/").request()
        self.assertEqual(len(body.encode("utf8")), declared)

    def test_response_contains_html(self):
        body = browser.URL("http://info.cern.ch/").request()
        self.assertIn("<html", body.lower())


class TestRedirects(unittest.TestCase):
    """
    Redirect following (Exercise 1-7).

    httpbin.org/redirect/N responds with 302 and a relative Location header
    (e.g. Location: /get), so these tests also cover relative URL resolution.
    """

    def setUp(self):
        _close_cached_sockets()

    def tearDown(self):
        _close_cached_sockets()

    def test_single_redirect_is_followed(self):
        """A single 302 with a relative Location is followed and returns content."""
        body = browser.URL("http://httpbin.org/redirect/1").request()
        self.assertIsInstance(body, str)
        self.assertGreater(len(body), 0)

    def test_redirect_chain_is_followed(self):
        """Three consecutive redirects are all followed before returning content."""
        body = browser.URL("http://httpbin.org/redirect/3").request()
        self.assertIsInstance(body, str)
        self.assertGreater(len(body), 0)

    def test_redirect_limit_raises(self):
        """Raises when the allowed redirect count is exhausted."""
        with self.assertRaises(Exception) as ctx:
            browser.URL("http://httpbin.org/redirect/1").request(redirects=0)
        self.assertIn("Too many redirects", str(ctx.exception))

    def test_redirect_limit_allows_exact_count(self):
        """A chain of N redirects succeeds when redirects=N."""
        body = browser.URL("http://httpbin.org/redirect/3").request(redirects=3)
        self.assertIsInstance(body, str)
        self.assertGreater(len(body), 0)

    def test_redirect_limit_raises_on_one_too_few(self):
        """A chain of N redirects fails when redirects=N-1."""
        with self.assertRaises(Exception):
            browser.URL("http://httpbin.org/redirect/3").request(redirects=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
