"""Unit tests for the load client's accounting and optional request pacing."""
import errno
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from benchmark import measure


class Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b"{}"


class BenchmarkTests(unittest.TestCase):
    def test_aggregate_rate_limit(self):
        with patch("benchmark.urlopen", return_value=Response()):
            result = measure("http://localhost/books", 1, 4, max_rps=40)
        self.assertGreater(result["requests"], 0)
        self.assertLessEqual(result["requests"], 40)
        self.assertEqual(result["successful"], result["requests"])
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["max_rps"], 40)

    def test_transport_errors_are_counted(self):
        error = URLError(OSError(errno.EADDRNOTAVAIL, "address unavailable"))
        with patch("benchmark.urlopen", side_effect=error):
            result = measure("http://localhost/books", 0.1, 1, max_rps=20)
        self.assertGreater(result["errors"], 0)
        self.assertEqual(result["successful"], 0)
        self.assertEqual(result["status_counts"]["transport_error"], result["requests"])
        self.assertEqual(sum(result["transport_error_types"].values()), result["errors"])

    def test_http_errors_remain_errors(self):
        error = HTTPError("http://localhost/books", 503, "Unavailable", {}, None)
        with patch("benchmark.urlopen", side_effect=error):
            result = measure("http://localhost/books", 0.1, 1, max_rps=20)
        self.assertGreater(result["errors"], 0)
        self.assertEqual(result["status_counts"]["503"], result["requests"])
        self.assertEqual(result["transport_error_types"], {})

    def test_invalid_rates(self):
        for rate in (0, -1, float("inf"), float("nan")):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                measure("http://localhost/books", 1, 1, max_rps=rate)


if __name__ == "__main__":
    unittest.main()
