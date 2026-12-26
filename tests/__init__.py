from carreralib.connection import Connection


class FakeConnection(Connection):
    """Connection with scripted `recv()` results and recorded `send()` calls."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.sent = []
        self.closed = False

    def close(self):
        self.closed = True

    def recv(self, maxlength=None):
        res = self.responses.pop(0)
        if isinstance(res, Exception):
            raise res
        return res

    def send(self, buf, offset=0, size=None):
        self.sent.append(bytes(buf))
