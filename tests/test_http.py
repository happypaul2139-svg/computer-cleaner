"""An idle browser connection must not stall the local dashboard."""
import http.client
from pathlib import Path
import socket
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import cleaner


class DashboardServerTest(unittest.TestCase):
    def test_idle_connection(self):
        with cleaner.ThreadingHTTPServer(("127.0.0.1", 0), cleaner.Handler) as server:
            host, port = server.server_address
            with patch.object(cleaner, "address", f"{host}:{port}", create=True):
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    with socket.create_connection((host, port)) as idle:
                        idle.sendall(b"GET / HTTP/1.1\r\n")
                        client = http.client.HTTPConnection(host, port, timeout=3)
                        try:
                            client.request("GET", "/")
                            response = client.getresponse()
                            self.assertEqual(response.status, 200)
                            self.assertIn(b"app.js", response.read())
                        finally:
                            client.close()
                finally:
                    server.shutdown()
                    worker.join()
