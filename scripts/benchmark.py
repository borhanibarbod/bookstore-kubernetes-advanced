"""Measure actual HTTP GET traffic with bounded worker threads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from time import perf_counter
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def measure(url, duration, workers):
    started = perf_counter()
    deadline = started + duration

    def worker(_):
        latencies = []
        errors = 0
        codes = {}
        while perf_counter() < deadline:
            begin = perf_counter()
            try:
                with urlopen(Request(url, headers={"Connection": "close"}), timeout=5) as response:
                    status = str(response.status)
                    response.read()
            except HTTPError as e:
                status = str(e.code)
                e.close()
            except (OSError, TimeoutError):
                status = "transport_error"
            if status != "200":
                errors += 1
            else:
                latencies.append((perf_counter() - begin) * 1000)
            codes[status] = codes.get(status, 0) + 1
        return latencies, errors, codes

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))
    elapsed = perf_counter() - started
    latencies = sorted(value for row, _, _ in results for value in row)
    errors = sum(err for _, err, _ in results)
    codes = {}
    for _, _, values in results:
        for code, count in values.items():
            codes[code] = codes.get(code, 0) + count
    total = len(latencies) + errors
    def percentile(q):
        return round(latencies[math.ceil(q * len(latencies)) - 1], 2) if latencies else None
    return {"workers": workers, "elapsed_seconds": round(elapsed, 2), "requests": total,
            "successful": len(latencies), "errors": errors, "status_counts": codes,
            "successful_requests_per_second": round(len(latencies) / elapsed, 2),
            "error_percent": round(100 * errors / total, 3) if total else None,
            "p50_success_ms": percentile(.5), "p95_success_ms": percentile(.95)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--duration", type=int, default=15, choices=range(1, 601), metavar="1-600")
    parser.add_argument("--workers", type=int, default=12, choices=range(1, 65), metavar="1-64")
    args = parser.parse_args()
    print(json.dumps(measure(args.url, args.duration, args.workers)))
