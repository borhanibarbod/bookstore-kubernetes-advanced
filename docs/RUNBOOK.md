# Local run guide

A Flask REST API and React catalog console backed by MongoDB. The project began as a university assignment about containerized deployment. This extension demonstrates local Kubernetes operations, monitoring, scaling and repeatable HTTP load testing.

## Architecture

```mermaid
flowchart TD
    Browser["Catalog console / Swagger UI"] -->|Local port-forward| Service["API Service"]
    Service --> API["Flask + Gunicorn Pods"]
    API --> Mongo["MongoDB StatefulSet"]
    Mongo --> PVC["Persistent volume"]
    Prom["Prometheus"] -->|Scrape each Pod| API
    Grafana["Grafana"] --> Prom
    HPA["CPU-based HPA"] --> API
    Metrics["Metrics Server"] --> HPA
```

The API uses authenticated writes, bounded pagination and a unique ISBN index. The MongoDB initializer inserts one synthetic example record. The console is served from the same Flask image as the API; no separate web server or external CDN is required.

## Run locally

Prerequisites: Docker with Linux containers, Python 3.12+, Kubernetes via Docker Desktop's **kind** cluster or standalone kind, and a default StorageClass. The test builds the frontend in a Node build stage, so Node is not required on your host.

```bash
docker build --provenance=false -t bookstore:advanced-r2 .
python scripts/cluster_smoke.py --context docker-desktop --load desktop --install-metrics-server --keep
```

For standalone kind:

```bash
kind create cluster --name bookstore-demo
python scripts/cluster_smoke.py --context kind-bookstore-demo --load kind --cluster bookstore-demo --install-metrics-server --keep
```

The script loads the image, creates a disposable namespace with randomly generated credentials, tests CRUD and database persistence, exercises observability and applies the CPU-based HPA. It records benchmark results and tests a rolling restart under HTTP traffic. If the Metrics API is missing, the explicit `--install-metrics-server` flag installs a versioned Metrics Server addon for the local cluster; the local-only kubelet TLS bypass is not appropriate for production. Existing Metrics Server deployments are not patched. The installed addon is cluster-wide and remains after namespace cleanup.

After the measurements, a retained demo receives eight clearly synthetic catalog records. The script prints a namespace and an ignored local file containing the write token. Without `--keep` (or on a failed test), it deletes the test namespace and its temporary database. For a preloaded image, use `--load none`.

### Open the application

Use the namespace printed by the script in two separate terminals:

```bash
kubectl --context docker-desktop -n <namespace> port-forward svc/flask-bookstore 8081:80
kubectl --context docker-desktop -n <namespace> port-forward svc/grafana 3001:3000
```

| URL | Purpose |
| --- | --- |
| http://127.0.0.1:8081/ | Catalog management console |
| http://127.0.0.1:8081/docs | Interactive Swagger UI |
| http://127.0.0.1:8081/openapi.json | OpenAPI specification |
| http://127.0.0.1:3001/d/bookstore-ops | Grafana operations dashboard |

The console supports light and dark themes, Motion layout transitions, animated numeric counts and Liquid Glass React refraction in the navigation. Browsers without full filter support retain the frosted-glass styling; reduced-motion preferences disable decorative movement. The build retains production package license notices.

Enter the generated API write token in the catalog console to create, update or delete books. The token stays in page memory and is not saved by the application. Anonymous read-only Grafana access is intended only for the local demo.

## API

| Method | Route | Description |
| --- | --- | --- |
| GET | /live | Process liveness |
| GET | /health | Database readiness |
| GET | /books?limit=50&offset=0 | List records |
| GET | /books/{isbn} | Read book |
| POST | /books | Create book |
| PATCH | /books/{isbn} | Update fields |
| DELETE | /books/{isbn} | Delete book |
| GET | /metrics | Prometheus metrics |

Write methods require a bearer token. A book requires a title and an ISBN-shaped identifier (10 or 13 characters; checksum not enforced). The ISBN is immutable. Optional attributes are author, publisher, category, year, price and page. The catalog UI filters only the currently loaded page. Optional fields cannot be unset by PATCH.

## Monitoring and scaling

Prometheus scrapes individual ready API Pods through a headless Service. Catalog HTTP metrics aggregate across Gunicorn workers using low-cardinality method, route template and status labels. Grafana is provisioned automatically with request rate, 5xx rate, latency percentiles, scrape availability and cgroup CPU/memory metrics when available. Monitoring storage is ephemeral.

The HPA targets average CPU utilization of 50% of the API's CPU request, with one to three replicas. The load test runs from a dedicated Pod using the same service endpoint for baseline, stress, post-scale and rolling-restart measurements. It reports successful requests per second, error counts and successful-response p50/p95 latency. Scale-up depends on actual resource utilization; results vary by hardware and cluster. A preStop delay gives service endpoints time to drain before Gunicorn handles SIGTERM; this is not a guarantee of zero interrupted requests.

For an independent local benchmark after port forwarding:

```bash
python scripts/benchmark.py --url http://127.0.0.1:8081/books --duration 15 --workers 12
```

This is an HTTP workload measurement, not a production throughput guarantee. The recorded run is documented in [VALIDATION.md](VALIDATION.md).

## Tests

Run API unit tests inside the Docker image:

```bash
docker run --rm -v "${PWD}/tests:/tests:ro" bookstore:advanced-r2 python -m unittest discover -s /tests -v
```

The GitHub Actions workflow builds the container, runs unit tests and launches a temporary kind cluster for integration testing. CI limits the load client to 300 request starts per second across all workers to reduce short-lived connection churn on shared runners; local benchmarks remain unpaced unless `--max-rps` is specified. The HPA, persistence and rolling restart checks remain enabled, and unsuccessful requests are counted. The optional `tests/browser_smoke.py` exercises the frontend against an in-memory test double (not a database integration test). To run it outside the image, build the frontend, copy `frontend/dist` into `app/static/ui`, install the Python requirements and Playwright with Chromium, and run it from the repository root with `app` in PYTHONPATH.

## Scope and cleanup

This is a single-database, local deployment. It is not a highly available production service: no TLS termination, external ingress, backups, external identity provider or distributed database. Public deployment requires these controls and appropriate network restrictions. Python and frontend packages are version-pinned; the Node build, Python and MongoDB images are pinned by digest. Other images use version tags. 

Remove a demo namespace only after you no longer need its data:

```bash
kubectl --context docker-desktop delete namespace <namespace>
```

The local-path reclaim policy deletes demo database storage. Delete the corresponding ignored `.local` token file as well.
