import socket
import ssl

_socket_cache = {}

class URL:
    def __init__(self, url: str):
        if not url:
            url = "file:///home/olga/Downloads/test_txt.txt"

        self.scheme, url = url.split(":", 1)
        if url.startswith("//"):
            url = url[2:]
        assert self.scheme in ["http", "https", "file", "data", "view-source"]

        if self.scheme == "https":
            self.port = 443
        elif self.scheme == "http":
            self.port = 80

        if "/" not in url and self.scheme in ["http", "https"]:
            url += "/"
        
        if self.scheme in ["http", "https"]:
            self.host, url = url.split("/", 1)
            if ":" in self.host:
                self.host, port = self.host.split(":", 1)
                self.port = int(port)
            self.path = "/" + url
        elif self.scheme == "file":
            self.path = url
        elif self.scheme == "data":
            self.type, self.data = url.split(",", 1) # type is parsed but not used yet
        elif self.scheme == "view-source":
            self.inner = URL(url)

    def request(self, headers={}, redirects=10):
        if self.scheme == "file":
            with open(self.path, "r", encoding="utf8") as f:
                return f.read()
        elif self.scheme == "data":
            return self.data
        elif self.scheme == "view-source":
            return self.inner.request(headers)

        cache_key = (self.scheme, self.host, self.port)
        if cache_key not in _socket_cache:
            print("Creating new socket for {}://{}:{}".format(self.scheme, self.host, self.port))
            s = socket.socket(
                family=socket.AF_INET,
                type=socket.SOCK_STREAM,
                proto=socket.IPPROTO_TCP,
            )
            s.connect((self.host, self.port))
            if self.scheme == "https":
                ctx = ssl.create_default_context()
                s = ctx.wrap_socket(s, server_hostname=self.host)
            _socket_cache[cache_key] = s
        else:
            print("Reusing socket for {}://{}:{}".format(self.scheme, self.host, self.port))
        s = _socket_cache[cache_key]

        request = "GET {} HTTP/1.1\r\n".format(self.path)
        request += "Host: {}\r\n".format(self.host)
        request += "Connection: keep-alive\r\n"
        request += "User-Agent: CustomBrowser/1.0\r\n"
        for header, value in headers.items():
            request += "{}: {}\r\n".format(header, value)
        request += "\r\n"
        s.send(request.encode("utf8"))

        response = s.makefile("rb")

        statusline = response.readline().decode("utf8")
        version, status, explanation = statusline.split(" ", 2)

        response_headers = {}
        while True:
            line = response.readline().decode("utf8")
            if line == "\r\n":
                break
            header, value = line.split(":", 1)
            response_headers[header.casefold()] = value.strip()

        if status.startswith("3") and "location" in response_headers:
            if redirects == 0:
                raise Exception("Too many redirects")
            new_url = response_headers["location"]
            if new_url.startswith("/"):
                new_url = "{}://{}{}".format(self.scheme, self.host, new_url)
            return URL(new_url).request(headers, redirects=redirects - 1)
        
        assert "content-encoding" not in response_headers

        if response_headers.get("transfer-encoding") == "chunked":
            body = b""
            while True:
                size = int(response.readline().strip(), 16)
                if size == 0:
                    break
                body += response.read(size)
                response.readline()  # consume trailing \r\n after chunk data
        else:
            body = response.read(int(response_headers["content-length"]))

        return body.decode("utf8")

def show(body):
    in_tag = False
    in_entity = False
    entity = ""
    for c in body:
        if c == "<":
            in_tag = True
        elif c == ">":
            in_tag = False
        elif not in_tag:
            if c == "&":
                in_entity = True
                entity += c
            elif c == ";" and in_entity:
                in_entity = False
                entity += c
                if entity == "&lt;":
                    print("<", end="")
                elif entity == "&gt;":
                    print(">", end="")
                entity = ""
            elif in_entity:
                entity += c
            elif not in_entity:
                print(c, end="")

def load(url):
    body = url.request()
    if url.scheme == "view-source":
        print(body)
    else:
        show(body)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        url = URL("file:///home/olga/Downloads/test_txt.txt")
    else:
        url = URL(sys.argv[1])
    load(url)