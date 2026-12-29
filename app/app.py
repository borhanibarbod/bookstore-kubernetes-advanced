"""Book catalog HTTP API."""
import hmac
import math
import os
import re
from functools import wraps

from flask import Flask, request, send_from_directory
from telemetry import configure_telemetry
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

ISBN = re.compile(r"^(?:[0-9]{9}[0-9X]|[0-9]{13})$")
TEXT_LIMITS = {"title": 200, "author": 160, "publisher": 160, "category": 80}
FIELDS = {"isbn", "year", "price", "page", *TEXT_LIMITS}


def validate_book(payload, *, partial=False):
    if not isinstance(payload, dict) or not payload:
        raise ValueError("Expected a non-empty JSON object.")
    if set(payload) - FIELDS:
        raise ValueError("Unknown book field.")
    if partial and "isbn" in payload:
        raise ValueError("ISBN cannot be changed.")
    if not partial and not {"isbn", "title"} <= payload.keys():
        raise ValueError("ISBN and title are required.")
    result = {}
    for key, value in payload.items():
        if key == "isbn":
            if not isinstance(value, str) or not ISBN.fullmatch(value):
                raise ValueError("ISBN must have 10 or 13 characters in ISBN format.")
        elif key in TEXT_LIMITS:
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > TEXT_LIMITS[key]:
                raise ValueError(f"Invalid {key}.")
            value = value.strip()
        elif key in {"year", "page"}:
            low, high = (1, 9999) if key == "year" else (1, 100000)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Invalid {key}.")
        elif key == "price":
            if type(value) not in (int, float) or not 0 <= value <= 1_000_000 or not math.isfinite(value):
                raise ValueError("Invalid price.")
        result[key] = value
    return result


def create_app(*, collection=None, ping=None, write_token=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    if write_token is None:
        write_token = os.environ["BOOKSTORE_API_TOKEN"]
    if not write_token:
        raise ValueError("A non-empty write token is required.")
    if collection is None:
        db_name = os.getenv("MONGO_DATABASE", "BOOKSTORE")
        client = MongoClient(
            host=os.environ["MONGO_HOST"],
            port=int(os.getenv("MONGO_PORT", "27017")),
            username=os.environ["MONGO_APP_USERNAME"],
            password=os.environ["MONGO_APP_PASSWORD"],
            authSource=db_name,
            serverSelectionTimeoutMS=2000,
            connectTimeoutMS=2000,
            socketTimeoutMS=3000,
            connect=False,
        )
        database = client[db_name]
        collection = database["books"]
        ping = lambda: database.command("ping")
        app.extensions["mongo_client"] = client
    if ping is None:
        raise ValueError("A database health check is required.")

    def protected(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            supplied = request.headers.get("Authorization", "")
            expected = f"Bearer {write_token}"
            if not hmac.compare_digest(supplied.encode(), expected.encode()):
                return {"error": "Write authorization required."}, 401, {
                    "WWW-Authenticate": "Bearer"
                }
            return view(*args, **kwargs)
        return wrapper

    def body(partial=False):
        if not request.is_json:
            raise ValueError("Content-Type must be application/json.")
        return validate_book(request.get_json(silent=True), partial=partial)

    @app.errorhandler(PyMongoError)
    def database_error(_error):
        app.logger.warning("Database operation failed")
        return {"error": "Database unavailable."}, 503

    @app.errorhandler(DuplicateKeyError)
    def duplicate(_error):
        return {"error": "ISBN already exists."}, 409

    @app.errorhandler(413)
    def too_large(_error):
        return {"error": "Request body exceeds 64 KiB."}, 413

    @app.route("/live")
    def live():
        return {"status": "ok"}

    @app.route("/health")
    def health():
        ping()
        return {"status": "ok", "mongo": "ok"}

    @app.route("/books", methods=["GET"])
    def get_books():
        try:
            limit = int(request.args.get("limit", "50"))
            offset = int(request.args.get("offset", "0"))
            if not 1 <= limit <= 100 or not 0 <= offset <= 100000:
                raise ValueError
        except ValueError:
            return {"error": "limit must be 1–100; offset must be 0–100000."}, 400
        books = collection.find({}, {"_id": 0}).sort("isbn", 1).skip(offset).limit(limit)
        return {"items": list(books), "limit": limit, "offset": offset}

    @app.route("/books", methods=["POST"])
    @protected
    def add_book():
        try:
            book = body()
        except ValueError as exc:
            return {"error": str(exc)}, 400
        # PyMongo may mutate its input by adding an ObjectId.
        collection.insert_one(dict(book))
        return book, 201, {"Location": f"/books/{book['isbn']}"}

    @app.route("/books/<isbn>", methods=["GET"])
    def get_book(isbn):
        book = collection.find_one({"isbn": isbn}, {"_id": 0})
        if book is None:
            return {"error": "Book not found."}, 404
        return book

    @app.route("/books/<isbn>", methods=["PATCH"])
    @protected
    def update_book(isbn):
        try:
            changes = body(partial=True)
        except ValueError as exc:
            return {"error": str(exc)}, 400
        book = collection.find_one_and_update(
            {"isbn": isbn}, {"$set": changes},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER,
        )
        if book is None:
            return {"error": "Book not found."}, 404
        return book

    @app.route("/books/<isbn>", methods=["DELETE"])
    @protected
    def delete_book(isbn):
        result = collection.delete_one({"isbn": isbn})
        if result.deleted_count == 0:
            return {"error": "Book not found."}, 404
        return {"deleted": True}

    configure_telemetry(app)

    @app.get("/")
    def console():
        return send_from_directory(app.static_folder, "ui/index.html")

    @app.get("/docs")
    def docs():
        return send_from_directory(app.static_folder, "ui/docs.html")

    @app.get("/openapi.json")
    def openapi():
        return send_from_directory(app.static_folder, "openapi.json")

    return app
