"""Deploy into a fresh namespace, exercise the API and verify PVC persistence."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "bookstore:advanced-r2"


def run(*args, input_text=None, capture=False):
    result = subprocess.run(
        args, input=input_text, text=True,
        stdout=subprocess.PIPE if capture else None,
        cwd=ROOT, check=True
    )
    return result.stdout if capture else None


def load_image(mode, context, cluster):
    if mode == "kind":
        run("kind", "load", "docker-image", IMAGE, "--name", cluster)
    elif mode == "desktop":
        nodes = json.loads(run("kubectl", "--context", context, "get", "nodes", "-o", "json", capture=True))
        for node in nodes["items"]:
            name = node["metadata"]["name"]
            run("docker", "inspect", "--type", "container", name, capture=True)
            # Binary stream bypasses Windows PowerShell's text pipeline.
            with subprocess.Popen(["docker", "image", "save", IMAGE], stdout=subprocess.PIPE) as save:
                with save.stdout:
                    imported = subprocess.run(
                        ["docker", "exec", "-i", name, "ctr", "-n", "k8s.io", "images", "import", "-"],
                        stdin=save.stdout,
                    )
                saved = save.wait()
            if imported.returncode or saved:
                raise RuntimeError(f"Could not import the local image into {name}.")


def request(base, path, *, method="GET", payload=None, token=None, expected=200):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(base + path, data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=6) as response:
            status, raw = response.status, response.read()
    except HTTPError as exc:
        status, raw = exc.code, exc.read()
    if status != expected:
        raise RuntimeError(f"{method} {path}: expected {expected}, got {status} ({raw[:300]!r})")
    return json.loads(raw)


def require(value, message):
    if not value:
        raise RuntimeError(message)


def wait_for(predicate, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if predicate():
                return
        except (RuntimeError, URLError, TimeoutError, ConnectionError, subprocess.CalledProcessError):
            pass
        time.sleep(2)
    raise RuntimeError("Timed out waiting for the expected state.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True)
    parser.add_argument("--load", choices=["desktop", "kind", "none"], required=True)
    parser.add_argument("--cluster", default="bookstore-ci")
    parser.add_argument("--keep", action="store_true", help="Keep a successful demo namespace and save its token locally.")
    parser.add_argument("--install-metrics-server", action="store_true", help="Install metrics-server on a local kind cluster only if absent.")
    parser.add_argument("--max-rps", type=int, help="Optional aggregate request-start rate limit for benchmark stages.")
    args = parser.parse_args()
    if args.max_rps is not None and args.max_rps <= 0:
        parser.error("--max-rps must be positive")
    ns = "bookstore-test-" + secrets.token_hex(4)
    token = secrets.token_urlsafe(32)
    kubectl = ["kubectl", "--context", args.context]
    def k(*tail, **options):
        return run(*kubectl, "-n", ns, *tail, **options)

    created = False
    passed = False
    forward = None
    try:
        load_image(args.load, args.context, args.cluster)
        run(*kubectl, "create", "namespace", ns)
        created = True
        print(f"Namespace: {ns}", flush=True)
        secret = {
            "apiVersion": "v1", "kind": "Secret",
            "metadata": {"name": "bookstore-secrets"},
            "type": "Opaque",
            "stringData": {"mongo-root-password": secrets.token_urlsafe(32),
                           "mongo-app-password": secrets.token_urlsafe(32),
                           "api-token": token, "grafana-admin-password": secrets.token_urlsafe(32)},
        }
        k("create", "-f", "-", input_text=json.dumps(secret))
        k("apply", "-k", str(ROOT / "k8s"))
        k("rollout", "status", "statefulset/mongodb", "--timeout=300s")
        k("rollout", "status", "deployment/flask-bookstore", "--timeout=300s")
        k("get", "pods", "-o", "wide")
        k("get", "pvc")
        print("Resolved container images:", flush=True)
        for pod in json.loads(k("get", "pods", "-o", "json", capture=True))["items"]:
            for container in pod.get("status", {}).get("containerStatuses", []):
                print(pod["metadata"]["name"], container["imageID"], flush=True)

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryFile(mode="w+b") as log:
            forward = subprocess.Popen(
                [*kubectl, "-n", ns, "port-forward", "--address", "127.0.0.1", "service/flask-bookstore", f"{port}:80"],
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_for(lambda: request(base, "/health").get("mongo") == "ok", 60)
                for route, needle in [("/", b"Catalog console"), ("/docs", b"swagger-ui"), ("/static/ui/app.js", b"Book catalog"), ("/static/ui/swagger/swagger-ui-bundle.js", b"SwaggerUIBundle")]:
                    with urlopen(base + route, timeout=10) as response:
                        require(needle in response.read(), f"Missing frontend asset: {route}")
                require("/books" in request(base, "/openapi.json")["paths"], "OpenAPI paths missing")
                print("PASS: catalog frontend, Swagger UI and OpenAPI served", flush=True)
                require(request(base, "/live") == {"status": "ok"}, "Incorrect liveness response")
                require(request(base, "/books/0000000000000")["title"] == "Example catalog entry", "Seed missing")
                book = {"isbn": "9780000000002", "title": "Integration test", "price": 10.5}
                path = "/books/" + book["isbn"]
                request(base, "/books", method="POST", payload=book, expected=401)
                request(base, "/books", method="POST", payload={"title": "Missing ISBN"}, token=token, expected=400)
                require(request(base, "/books", method="POST", payload=book, token=token, expected=201) == book, "Create differs")
                require(request(base, path) == book, "Read differs")
                request(base, "/books", method="POST", payload=book, token=token, expected=409)
                request(base, path, method="PATCH", payload={"isbn": "0000000000000"}, token=token, expected=400)
                updated = dict(book, title="Updated book")
                require(request(base, path, method="PATCH", payload={"title": "Updated book"}, token=token) == updated, "Update differs")
                require(request(base, "/books?limit=1")["items"] == [request(base, "/books/0000000000000")], "Pagination differs")
                request(base, "/books?limit=101", expected=400)
                print("PASS: API CRUD (create/read/update), auth, validation, duplicate key, pagination", flush=True)

                pvc_name = "data-mongodb-0"
                uid = k("get", "pvc", pvc_name, "-o", "jsonpath={.metadata.uid}", capture=True)
                old = k("get", "pod", "mongodb-0", "-o", "jsonpath={.metadata.uid}", capture=True)
                k("delete", "pod", "mongodb-0", "--wait=true", "--timeout=120s")
                def replacement_ready():
                    pod = json.loads(k("get", "pod", "mongodb-0", "-o", "json", capture=True))
                    return pod["metadata"]["uid"] != old and any(
                        condition["type"] == "Ready" and condition["status"] == "True"
                        for condition in pod["status"].get("conditions", [])
                    )
                wait_for(replacement_ready, 240)
                new_uid = k("get", "pvc", pvc_name, "-o", "jsonpath={.metadata.uid}", capture=True)
                require(uid == new_uid, "PVC identity changed")
                wait_for(lambda: request(base, "/health").get("mongo") == "ok", 120)
                require(request(base, path) == updated, "Book did not survive MongoDB Pod replacement")
                print("PASS: PVC identity and stored book survive MongoDB Pod replacement", flush=True)
                request(base, path, method="DELETE", expected=401)
                require(request(base, path, method="DELETE", token=token) == {"deleted": True}, "Delete failed")
                request(base, path, expected=404)
                request(base, path, method="DELETE", token=token, expected=404)
                print("PASS: delete and missing record", flush=True)
            finally:
                forward.terminate()
                try:
                    forward.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    forward.kill()
                    forward.wait()
                forward = None

        from advanced_smoke import exercise
        exercise(k, kubectl, ns, args, run, require, wait_for)

        if args.keep:
            # Synthetic demo data is added only after all benchmark measurements.
            demo_records = json.loads((ROOT / "scripts/demo_records.json").read_text())
            seed = """import json
from urllib.request import Request, urlopen
records, token = DATA
for record in records:
    req = Request("http://flask-bookstore/books", data=json.dumps(record).encode(),
                  headers={"Content-Type":"application/json","Authorization":"Bearer " + token},
                  method="POST")
    with urlopen(req, timeout=10) as response:
        assert response.status == 201
print(f"PASS: added {len(records)} synthetic demo catalog records after benchmark")
"""
            seed = seed.replace("DATA", repr((demo_records, token)), 1)
            k("exec", "-i", "deployment/flask-bookstore", "--", "python", "-", input_text=seed)
            local = ROOT / ".local"
            local.mkdir(exist_ok=True)
            file = local / (ns + ".json")
            # Store only the short-lived demo API credential; never commit .local.
            fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as stream:
                json.dump({"namespace": ns, "api_token": token}, stream)
            print(f"Demo retained. Local token file: {file}", flush=True)
            print(f"Start: kubectl --context {args.context} -n {ns} port-forward svc/flask-bookstore 8081:80", flush=True)
            print(f"Grafana: kubectl --context {args.context} -n {ns} port-forward svc/grafana 3001:3000", flush=True)
            print(f"Cleanup: kubectl --context {args.context} delete namespace {ns} (deletes demo data)", flush=True)
        passed = True
    except Exception:
        if created:
            print("Diagnostics (no Secret values):", flush=True)
            for tail in [("get", "pods", "-o", "wide"), ("get", "pvc"), ("get", "events", "--sort-by=.lastTimestamp"),
                         ("logs", "deployment/flask-bookstore", "--tail=50"), ("logs", "statefulset/mongodb", "--tail=50")]:
                try:
                    k(*tail)
                except subprocess.CalledProcessError:
                    pass
        raise
    finally:
        if forward:
            forward.terminate()
        if created and not (passed and args.keep):
            run(*kubectl, "delete", "namespace", ns, "--wait=true", "--timeout=180s")
    print("CLUSTER SMOKE TEST PASSED", flush=True)


if __name__ == "__main__":
    main()
