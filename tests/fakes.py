"""Stand-ins for requests.Session so tests never touch the network."""


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeSession:
    """Returns the given payloads in order, one per request, and records the params sent."""

    def __init__(self, *payloads):
        self._payloads = list(payloads)
        self.params_seen = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.params_seen.append(params)
        return FakeResponse(self._payloads.pop(0))
