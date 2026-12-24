import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import Mock
from cloudpilot import Handler


class LocalAPI(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        server.host = f"127.0.0.1:{server.server_port}"
        server.token = "test-session"
        server.profiles, server.regions = ["sample"], ["ap-south-1"]
        server.profile, server.control = "sample", False
        server.fleet = Mock(account="000000000000", region="ap-south-1", control=False)
        server.fleet.list.return_value = []
        self.server = server
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        self.conn = HTTPConnection(*server.server_address, timeout=3)
        self.addCleanup(self.conn.close)

    def test_page(self):
        self.conn.request("GET", "/")
        response = self.conn.getresponse()
        self.assertEqual(response.status, 200)
        page = response.read()
        self.assertIn(b"test-session", page)
        self.assertNotIn(b"/*CONFIG*/null", page)

    def test_session_and_origin(self):
        local = "http://" + self.server.host
        for origin, token, expected in [
            ("https://example.org", self.server.token, 403),
            (local, "wrong", 403),
            (local, self.server.token, 200),
        ]:
            self.conn.request("POST", "/api", json.dumps({"action": "list"}),
                              {"Origin": origin, "X-Session": token})
            response = self.conn.getresponse()
            self.assertEqual(response.status, expected)
            response.read()
        self.server.fleet.list.assert_called_once()

    def test_connect_disconnect(self):
        from unittest.mock import patch
        self.server.fleet = None
        self.server.session = Mock()
        def send(action, profile="sample"):
            self.conn.request("POST", "/api", json.dumps(dict(action=action, profile=profile,
                              region="ap-south-1")), {"Origin": "http://" + self.server.host,
                              "X-Session": self.server.token})
            response = self.conn.getresponse()
            data = json.loads(response.read())
            return response.status, data
        with patch("cloudpilot.Fleet") as fleet:
            fleet.return_value.account = "000000000000"
            fleet.return_value.list.return_value = []
            self.assertEqual(send("connect", "unknown")[0], 400)
            self.assertEqual(send("connect")[1]["pcs"], [])
            self.assertNotEqual(self.server.token, "test-session")
            self.assertEqual(send("disconnect")[0], 200)
            self.assertIsNone(self.server.fleet)
            self.assertEqual(send("list")[0], 400)
