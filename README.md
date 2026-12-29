# Bookstore on Kubernetes

**A containerized Python catalog with a React console and a monitored Kubernetes deployment.**

I started this project as a university assignment to deploy a Flask application with MongoDB on Kubernetes. The extended version adds an interactive catalog, monitoring, autoscaling and repeatable load tests.

![Bookstore catalog in dark mode, running on Kubernetes](assets/screenshots/catalog-dark.webp)

The [core implementation](https://github.com/borhanibarbod/bookstore-kubernetes) focuses on the API, database and Kubernetes deployment.

## Features

- Flask REST API with authenticated writes, validation, unique ISBNs and pagination.
- React catalog console with light/dark themes, Liquid Glass and animated data updates.
- MongoDB StatefulSet and persistent storage, with recovery tested after Pod replacement.
- Interactive Swagger UI, Prometheus metrics and a provisioned Grafana dashboard.
- CPU-based Horizontal Pod Autoscaler, rolling updates and automated integration tests.

| Light mode | Create a book |
| :---: | :---: |
| [![Light catalog console](assets/screenshots/catalog-light.webp)](assets/screenshots/catalog-light.webp) | [![Catalog editor](assets/screenshots/catalog-editor.webp)](assets/screenshots/catalog-editor.webp) |

## Architecture

```mermaid
flowchart TD
    Client["React UI / Swagger"] -->|Local port-forward| Service["API Service"]
    Service --> API["Flask / Gunicorn Pods"]
    API --> Mongo["MongoDB StatefulSet"]
    Mongo --> PVC["Persistent volume"]
    Prometheus -->|Scrape API Pods| API
    Grafana --> Prometheus
    Metrics["Metrics Server"] --> HPA["CPU-based HPA"]
    HPA --> API
```

The console is built into the same container as the API. The database uses a separate application user and a unique ISBN index. Services remain internal to the cluster, and demo credentials are generated at deployment.

## Local validation

Tested on a single-node Docker Desktop kind cluster with Kubernetes v1.36.1 on a Windows 11 laptop. All 20 API unit tests passed in the container. Integration tests verified CRUD, authorization, validation, MongoDB persistence, monitoring and scaling from one to three ready API replicas.

| Workload | Workers | Requests | Successful req/s | P95 latency | Errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 12 | 8,268 | 550.71 | 73.32 ms | 0 |
| Sustained load | 32 | 62,994 | 572.47 | 118.74 ms | 0 |
| After scale-up | 12 | 16,275 | 1,084.45 | 46.31 ms | 0 |
| During rolling restart | 12 | 51,900 | 691.55 | 83.07 ms | 0 |

**139,437 successful HTTP requests** were observed in these four stages. The load test used a small synthetic catalog. These are single-run local measurements, not a production SLA or a controlled proof of scaling gains. See the [benchmark method and complete results](docs/VALIDATION.md).

![Grafana dashboard showing real catalog traffic, API latency, CPU and memory](assets/screenshots/grafana.webp)

Grafana shows application-side latency; the benchmark table measures end-to-end latency from the load client.

<details>
<summary>Interactive API reference</summary>

![Swagger UI for the Bookstore REST API](assets/screenshots/swagger.webp)

</details>

## Run locally

Requirements: Docker with Linux containers, Python 3.12+, kubectl and a running Docker Desktop **kind** cluster (or standalone kind) with a default StorageClass.

From the repository root:

```bash
docker build --provenance=false -t bookstore:advanced-r2 .
python scripts/cluster_smoke.py --context docker-desktop --load desktop --install-metrics-server --keep
```

This uses a new disposable namespace, generates credentials, runs the tests and benchmarks, and retains a successful demo with eight additional synthetic records. It prints the namespace and a local file containing the write token.

For standalone kind, setup details, direct API calls and cleanup, see the [local run guide](docs/RUNBOOK.md).

In two terminals, replace `<namespace>` with the name printed by the script:

```bash
kubectl --context docker-desktop -n <namespace> port-forward svc/flask-bookstore 8081:80
kubectl --context docker-desktop -n <namespace> port-forward svc/grafana 3001:3000
```

| Interface | URL |
| --- | --- |
| Catalog | http://127.0.0.1:8081/ |
| Swagger UI | http://127.0.0.1:8081/docs |
| Grafana | http://127.0.0.1:3001/d/bookstore-ops |

The explicit `--install-metrics-server` option can install the cluster-wide Metrics Server addon if missing; it uses a local-only kubelet TLS bypass. The addon remains after namespace cleanup.

## Scope

This is a local engineering demo, not a production deployment. MongoDB is a single replica; monitoring data is ephemeral. There is no public ingress, TLS termination, distributed database, backup automation or production identity provider. The [GitHub Actions workflow](https://github.com/borhanibarbod/bookstore-kubernetes-advanced/actions/runs/52629054192) completed successfully on a fresh kind cluster.

The course project and subsequent engineering extension are preserved as separate versions.

## License

[MIT](LICENSE). Third-party dependencies are subject to their respective licenses.
