# Local validation and benchmark

## Environment

The advanced version was tested on 30 December 2026, on a Windows 11 laptop with an AMD Ryzen 9 6900HX and approximately 15.3 GiB usable RAM. Docker Desktop 4.103.0, Docker Engine 29.10.2 and Kubernetes v1.36.1 were used in a single-node kind cluster.

## Integration tests

- Docker multi-stage build, dependency resolution and non-root API runtime (UID 10001).
- 20 API unit tests, run inside the built container.
- Real MongoDB create, read, update, delete, authorization and validation, duplicate ISBN and pagination.
- MongoDB Pod replacement: original PVC identity and a previously updated record retained.
- Prometheus query and provisioned Grafana dashboard availability.
- HPA scale-up from one to three ready API replicas under load.
- Rolling restart under live traffic and service recovery.
- Eight synthetic demo records inserted **after** measurements.

## Method

The Python load client runs in a dedicated Pod and sends HTTP GET requests to the catalog ClusterIP Service (`/books?limit=25`) with bounded worker threads and a five-second request timeout. The measured catalog contained one synthetic example record. Each attempt opens a connection and reads the response body. HTTP 200 counts as success; other status codes and transport failures count as errors. The latency percentiles use only successful responses, measured from the requesting client. The Prometheus histogram instead measures application-side duration.

The baseline and post-scale stages use 12 workers for approximately 15 seconds each. Sustained load uses 32 workers for about 110 seconds. Rolling restart uses 12 workers for about 75 seconds, with traffic starting before the restart. The HPA targets 50% average CPU utilization relative to the API container's CPU request, with one to three replicas.

| Stage | Duration (s) | HTTP 200 | Errors | P50 (ms) | P95 (ms) | Successful req/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 15.01 | 8,268 | 0 | 8.64 | 73.32 | 550.71 |
| Sustained load | 110.04 | 62,994 | 0 | 33.29 | 118.74 | 572.47 |
| Post-scale | 15.01 | 16,275 | 0 | 6.05 | 46.31 | 1,084.45 |
| Rolling restart | 75.05 | 51,900 | 0 | 7.47 | 83.07 | 691.55 |

Total: 139,437 attempts, all HTTP 200. Source: recorded output from the real local validation run, transcribed into [benchmark.json](benchmark.json) without personal paths or credentials.

The rolling update strategy uses zero maximum unavailable Pods, one surge Pod, a preStop delay and a Gunicorn graceful shutdown timeout. No interrupted requests were observed **in this run**. Results vary with CPU allocation, network, cluster load, dataset size and request mix. This was a short, read-only workload with a small dataset; it is not evidence of production capacity, guaranteed availability or a causal autoscaling comparison. A single-node cluster cannot demonstrate node failure tolerance.

## CI workload

The local benchmark results above use the original unpaced workload. CI uses a bounded aggregate request rate of 300 requests per second to reduce connection churn on shared runners; CI measurements are not directly comparable with the local benchmark. An earlier unpaced CI run observed transport errors during stress and post-scale traffic despite all three API replicas being ready. Transport error types are now recorded separately, and the post-scale zero-error assertion remains enabled.

## Other verification

The UI was exercised in Chromium with a local in-memory test double for CRUD, validation feedback, filtering, theme persistence, delete confirmation, reduced motion and the mobile layout. The repository screenshots are from the real cluster deployment, not that test double. Kubernetes resource schemas were checked against v1.36. The [GitHub-hosted CI workflow](https://github.com/borhanibarbod/bookstore-kubernetes-advanced/actions/runs/52629054192) completed successfully, including the API unit tests and Kubernetes integration and persistence tests.
