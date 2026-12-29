import unittest
from unittest.mock import MagicMock

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError

from app import create_app, validate_book

BOOK = {"isbn": "9780000000002", "title": "Example"}
AUTH = {"Authorization": "Bearer test-token"}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.collection = MagicMock()
        self.ping = MagicMock()
        self.client = create_app(
            collection=self.collection, ping=self.ping, write_token="test-token"
        ).test_client()

    def test_live_is_independent_of_database(self):
        self.ping.side_effect = ServerSelectionTimeoutError("offline")
        self.assertEqual(self.client.get("/live").status_code, 200)
        self.ping.assert_not_called()
        self.assertEqual(self.client.get("/health").status_code, 503)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json, {"status": "ok", "mongo": "ok"})
        self.ping.assert_called_once()

    def test_write_requires_token(self):
        for method, path in [("POST", "/books"), ("PATCH", "/books/9780000000002"), ("DELETE", "/books/9780000000002")]:
            self.assertEqual(self.client.open(path, method=method, json=BOOK).status_code, 401)
        self.collection.insert_one.assert_not_called()
        self.collection.find_one_and_update.assert_not_called()
        self.collection.delete_one.assert_not_called()

    def test_post_serializes_without_object_id(self):
        def mutate(book):
            book["_id"] = ObjectId()
        self.collection.insert_one.side_effect = mutate
        response = self.client.post("/books", json=BOOK, headers=AUTH)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json, BOOK)
        self.assertEqual(response.headers["Location"], "/books/9780000000002")

    def test_duplicate_is_conflict(self):
        self.collection.insert_one.side_effect = DuplicateKeyError("duplicate")
        self.assertEqual(self.client.post("/books", json=BOOK, headers=AUTH).status_code, 409)

    def test_bad_payloads_do_not_write(self):
        for payload in ([], {}, {"isbn": "bad", "title": "A"}, dict(BOOK, price=True),
                        dict(BOOK, price=-1), dict(BOOK, price=float("nan")), dict(BOOK, year=1.2),
                        dict(BOOK, title="  "), dict(BOOK, **{"$set": {}}), dict(BOOK, page=0)):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/books", json=payload, headers=AUTH).status_code, 400)
        self.collection.insert_one.assert_not_called()

    def test_malformed_json_and_large_body(self):
        self.assertEqual(self.client.post("/books", data="{", content_type="application/json", headers=AUTH).status_code, 400)
        self.assertEqual(self.client.post("/books", json=dict(BOOK, title="X" * 70000), headers=AUTH).status_code, 413)

    def test_list_pagination(self):
        cursor = self.collection.find.return_value
        cursor.sort.return_value.skip.return_value.limit.return_value = iter([BOOK])
        response = self.client.get("/books?limit=2&offset=1")
        self.assertEqual(response.json, {"items": [BOOK], "limit": 2, "offset": 1})
        cursor.sort.assert_called_once_with("isbn", 1)
        cursor.sort.return_value.skip.assert_called_once_with(1)
        cursor.sort.return_value.skip.return_value.limit.assert_called_once_with(2)

    def test_invalid_pagination(self):
        for query in ("limit=0", "limit=101", "offset=-1", "limit=invalid", "offset=100001"):
            self.assertEqual(self.client.get("/books?" + query).status_code, 400)
        self.collection.find.assert_not_called()

    def test_get_and_not_found(self):
        self.collection.find_one.return_value = BOOK
        self.assertEqual(self.client.get("/books/" + BOOK["isbn"]).json, BOOK)
        self.collection.find_one.return_value = None
        self.assertEqual(self.client.get("/books/" + BOOK["isbn"]).status_code, 404)

    def test_patch(self):
        self.collection.find_one_and_update.return_value = dict(BOOK, title="Updated")
        response = self.client.patch("/books/" + BOOK["isbn"], json={"title": "Updated"}, headers=AUTH)
        self.assertEqual(response.json["title"], "Updated")
        self.collection.find_one_and_update.assert_called_once_with(
            {"isbn": BOOK["isbn"]}, {"$set": {"title": "Updated"}},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER,
        )

    def test_patch_rejects_isbn(self):
        self.assertEqual(self.client.patch("/books/" + BOOK["isbn"], json={"isbn": BOOK["isbn"]}, headers=AUTH).status_code, 400)
        self.collection.find_one_and_update.assert_not_called()

    def test_patch_missing(self):
        self.collection.find_one_and_update.return_value = None
        self.assertEqual(self.client.patch("/books/" + BOOK["isbn"], json={"title": "New"}, headers=AUTH).status_code, 404)

    def test_delete(self):
        self.collection.delete_one.return_value.deleted_count = 1
        self.assertEqual(self.client.delete("/books/" + BOOK["isbn"], headers=AUTH).json, {"deleted": True})
        self.collection.delete_one.return_value.deleted_count = 0
        self.assertEqual(self.client.delete("/books/" + BOOK["isbn"], headers=AUTH).status_code, 404)

    def test_database_failure(self):
        self.collection.find_one.side_effect = ServerSelectionTimeoutError("internal connection detail")
        response = self.client.get("/books/" + BOOK["isbn"])
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json, {"error": "Database unavailable."})

    def test_validation_normalizes_title(self):
        self.assertEqual(validate_book(dict(BOOK, title="  Example  ")), BOOK)

    def test_empty_token_fails_closed(self):
        with self.assertRaises(ValueError):
            create_app(collection=self.collection, ping=self.ping, write_token="")


if __name__ == "__main__":
    unittest.main()
