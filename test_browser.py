"""
Integration tests for browser.py keep-alive socket caching (Exercise 1-6).

These tests make real network requests. They verify two things:
  1. Socket reuse: two requests to the same host use the same socket.
  2. Content reading: both transfer-encoding paths return correct content.
     - example.org responds with Transfer-Encoding: chunked (no Content-Length)
     - info.cern.ch responds with Content-Length (no Transfer-Encoding)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
