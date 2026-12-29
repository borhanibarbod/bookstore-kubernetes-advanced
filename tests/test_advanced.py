import unittest
from unittest.mock import MagicMock

from app import create_app


class AdvancedTests(unittest.TestCase):
    def setUp(self):
        collection = MagicMock()
        collection.find_one.return_value = None
        self.client = create_app(collection=collection, ping=lambda: True, write_token="demo-test-token").test_client()

    def test_metrics_use_templates_and_status(self):
        self.client.get("/books/9780000000001")
        self.client.get("/books/9780000000002")
        self.client.post("/books", json={"title": "A"})
        text = self.client.get("/metrics").get_data(as_text=True)
        self.assertIn('bookstore_http_requests_total{method="GET",route="/books/<isbn>",status="404"} 2.0', text)
        self.assertIn('bookstore_http_requests_total{method="POST",route="/books",status="401"} 1.0', text)
        self.assertIn("bookstore_http_request_duration_seconds_bucket", text)
        self.assertNotIn("9780000000001", text)
        self.assertNotIn("demo-test-token", text)

    def test_openapi_matches_routes_and_auth(self):
        with self.client.get("/openapi.json") as response:
            doc = response.json
        self.assertEqual(doc["openapi"], "3.0.3")
        self.assertIn("get", doc["paths"]["/books"])
        self.assertEqual(doc["paths"]["/books"]["post"]["security"], [{"bearerAuth": []}])
        self.assertNotIn("isbn", doc["components"]["schemas"]["BookPatch"]["properties"])

    def test_metrics_scrapes_not_counted(self):
        self.client.get("/live")
        self.client.get("/health")
        self.client.get("/metrics")
        self.assertNotIn('route="/metrics"',self.client.get("/metrics").get_data(as_text=True))
