"""Exercise the advanced features on a disposable namespace; no synthetic results."""
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BENCH = (ROOT / "scripts/benchmark.py").read_text()
URL = "http://flask-bookstore/books?limit=25"


def ensure_metrics(kubectl, allow_install, run):
    service = "v1beta1.metrics.k8s.io"
    present = run(*kubectl, "get", "apiservice", service, "--ignore-not-found", "-o", "name", capture=True).strip()
    if not present:
        if not allow_install:
            raise RuntimeError("Metrics API unavailable. For a disposable local kind cluster, use --install-metrics-server.")
        context = kubectl[-1]
        if context != "docker-desktop" and not context.startswith("kind-"):
            raise RuntimeError("Automatic metrics-server installation is restricted to local kind contexts.")
        existing = run(*kubectl, "-n", "kube-system", "get", "deployment", "metrics-server", "--ignore-not-found", "-o", "name", capture=True).strip()
        if existing:
            raise RuntimeError("Existing metrics-server deployment detected; will not modify it.")
        run(*kubectl, "apply", "-f", "https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.2/components.yaml")
        run(*kubectl, "-n", "kube-system", "patch", "deployment", "metrics-server", "--type=json",
            "-p", '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]')
        print("Installed metrics-server for the local cluster (TLS verification bypass is local-demo only).", flush=True)
    run(*kubectl, "wait", "--for=condition=Available", "apiservice/" + service, "--timeout=240s")


def exercise(k, kubectl, ns, args, run, require, wait_for):
    for name in ("prometheus", "grafana"):
        k("rollout", "status", "deployment/" + name, "--timeout=300s")
    pod = {"apiVersion":"v1","kind":"Pod","metadata":{"name":"load-client"},
           "spec":{"restartPolicy":"Never","automountServiceAccountToken":False,
                   "securityContext":{"runAsNonRoot":True,"runAsUser":10001,"seccompProfile":{"type":"RuntimeDefault"}},
                   "containers":[{"name":"client","image":"bookstore:advanced-r2","imagePullPolicy":"Never",
                     "command":["python","-c","import time; time.sleep(1800)"],
                     "securityContext":{"allowPrivilegeEscalation":False,"capabilities":{"drop":["ALL"]}},
                     "resources":{"requests":{"cpu":"100m","memory":"64Mi"},"limits":{"cpu":"2","memory":"256Mi"}}}]}}
    k("create","-f","-",input_text=json.dumps(pod))
    k("wait","--for=condition=Ready","pod/load-client","--timeout=180s")

    def fetch(url):
        code = "import urllib.request; print(urllib.request.urlopen(" + repr(url) + ",timeout=5).read().decode())"
        return json.loads(k("exec","load-client","--","python","-c",code,capture=True))
    def query(expr):
        from urllib.parse import urlencode
        data = fetch("http://prometheus:9090/api/v1/query?" + urlencode({"query":expr}))
        return [float(row["value"][1]) for row in data["data"]["result"]]
    def rate_args():
        return ["--max-rps", str(args.max_rps)] if args.max_rps is not None else []

    def bench(duration, workers):
        raw = k("exec","-i","load-client","--","python","-","--url",URL,"--duration",str(duration),"--workers",str(workers),*rate_args(),input_text=BENCH,capture=True)
        return json.loads(raw)
    def background(duration, workers):
        return subprocess.Popen([*kubectl,"-n",ns,"exec","-i","load-client","--","python","-","--url",URL,
                                 "--duration",str(duration),"--workers",str(workers),*rate_args()],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def begin(duration, workers):
        p = background(duration, workers)
        p.stdin.write(BENCH)
        p.stdin.close()
        p.stdin = None
        return p
    def end(p):
        raw,_ = p.communicate(timeout=180)
        require(p.returncode == 0,"Load client failed")
        return json.loads(raw)
    def deployment():
        return json.loads(k("get","deployment","flask-bookstore","-o","json",capture=True))
    def ready():
        return deployment().get("status",{}).get("readyReplicas",0)
    def report(label, result):
        print(label + ": " + json.dumps(result,sort_keys=True),flush=True)

    wait_for(lambda: sum(query('up{job="bookstore"}'))>=1,120)
    require(fetch("http://grafana:3000/api/health").get("database")=="ok","Grafana database not healthy")
    require(fetch("http://grafana:3000/api/dashboards/uid/bookstore-ops")["dashboard"]["uid"]=="bookstore-ops","Dashboard missing")
    baseline = bench(15,12)
    report("BENCHMARK BASELINE",baseline)
    require(baseline["successful"]>0 and baseline["errors"]==0,"Baseline requests failed")
    wait_for(lambda: sum(query("bookstore_http_requests_total"))>0,60)
    print("PASS: Prometheus scrapes actual catalog metrics and Grafana dashboard is provisioned",flush=True)

    ensure_metrics(kubectl,args.install_metrics_server,run)
    wait_for(lambda: bool(k("top","pods","-l","app=flask-bookstore",capture=True).strip()),180)
    k("apply","-f",str(ROOT/"k8s/hpa.yaml"))
    stress = begin(110,32)
    peak_ready = 0
    peak_desired = 1
    try:
        while stress.poll() is None:
            status = deployment()
            peak_ready = max(peak_ready,status.get("status",{}).get("readyReplicas",0))
            peak_desired = max(peak_desired,status["spec"]["replicas"])
            print(f"HPA sample: desired={status['spec']['replicas']}, ready={status.get('status',{}).get('readyReplicas',0)}",flush=True)
            time.sleep(5)
        result = end(stress)
    finally:
        if stress.poll() is None:
            stress.kill()
            stress.wait()
    report("BENCHMARK STRESS",result)
    require(result["successful"]>0,"No successful stress requests")
    k("get","hpa")
    print(f"HPA observed peak desired={peak_desired}, ready={peak_ready}",flush=True)
    if peak_ready < 2:
        print("HPA scale-up not observed; inspect actual CPU and metrics", flush=True)
    comparison = bench(15,12)
    report("BENCHMARK AFTER SCALE-UP",comparison)
    require(comparison["successful"]>0 and comparison["errors"]==0,"Post-scale requests failed")
    rolling = begin(75,12)
    try:
        time.sleep(3)  # start traffic before the rollout
        k("rollout","restart","deployment/flask-bookstore")
        k("rollout","status","deployment/flask-bookstore","--timeout=120s")
        result = end(rolling)
    finally:
        if rolling.poll() is None:
            rolling.kill()
            rolling.wait()
    report("BENCHMARK DURING ROLLING RESTART",result)
    require(result["successful"]>0 and ready()>0,"Service did not recover during rollout")
    print("PASS: rolling restart recovered; measured error count reported above (not a production SLA)",flush=True)
    k("delete","pod","load-client","--wait=true","--timeout=60s")
    require(peak_ready>=2,"HPA scale-up not observed; review measured load and CPU")
