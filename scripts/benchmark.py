"""Measure actual HTTP GET traffic with bounded worker threads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from time import perf_counter, sleep
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def measure(url, duration, workers, max_rps=None):
    if max_rps is not None and (not math.isfinite(max_rps) or max_rps <= 0):
        raise ValueError("max_rps must be positive and finite")
    started = perf_counter()
    deadline = started + duration

    def worker(index):
        latencies = []
        errors = 0
        codes = {}
        transport_errors = {}
        interval = workers / max_rps if max_rps is not None else 0
        next_request = started + index / max_rps if max_rps is not None else started
        while perf_counter() < deadline:
            if interval:
                if next_request >= deadline:
                    break
                delay = next_request - perf_counter()
                if delay > 0:
                    sleep(delay)
                if perf_counter() >= deadline:
                    break
            begin = perf_counter()
            # Do not issue catch-up bursts if a worker falls behind.
            next_request = begin + interval
            try:
                with urlopen(Request(url, headers={"Connection": "close"}), timeout=5) as response:
                    status = str(response.status)
                    response.read()
            except HTTPError as e:
                status = str(e.code)
                e.close()
            except (OSError, TimeoutError) as exc:
                status = "transport_error"
                reason = exc.reason if isinstance(exc, URLError) else exc
                error_type = type(reason).__name__
                errno = getattr(reason, "errno", None)
                if errno is not None:
                    error_type += f":{errno}"
                transport_errors[error_type] = transport_errors.get(error_type, 0) + 1
            if status != "200":
                errors += 1
            else:
                latencies.append((perf_counter() - begin) * 1000)
            codes[status] = codes.get(status, 0) + 1
        return latencies, errors, codes, transport_errors

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(worker, range(workers)))
    elapsed = perf_counter() - started
    latencies = sorted(value for row, _, _, _ in results for value in row)
    errors = sum(err for _, err, _, _ in results)
    codes = {}
    transport_errors = {}
    for _, _, values, failures in results:
        for code, count in values.items():
            codes[code] = codes.get(code, 0) + count
        for error_type, count in failures.items():
            transport_errors[error_type] = transport_errors.get(error_type, 0) + count
    total = len(latencies) + errors
    def percentile(q):
        return round(latencies[math.ceil(q * len(latencies)) - 1], 2) if latencies else None
    return {"workers": workers, "elapsed_seconds": round(elapsed, 2), "requests": total,
            "successful": len(latencies), "errors": errors, "status_counts": codes,
            "max_rps": max_rps, "transport_error_types": transport_errors,
            "successful_requests_per_second": round(len(latencies) / elapsed, 2),
            "error_percent": round(100 * errors / total, 3) if total else None,
            "p50_success_ms": percentile(.5), "p95_success_ms": percentile(.95)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--duration", type=int, default=15, choices=range(1, 601), metavar="1-600")
    parser.add_argument("--workers", type=int, default=12, choices=range(1, 65), metavar="1-64")
    parser.add_argument("--max-rps", type=int, help="Optional aggregate request-start rate limit across workers.")
    args = parser.parse_args()
    if args.max_rps is not None and args.max_rps <= 0:
        parser.error("--max-rps must be positive")
    print(json.dumps(measure(args.url, args.duration, args.workers, args.max_rps)))
