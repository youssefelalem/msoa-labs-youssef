"""Lab 9 - Q2: constant login rate on Auth, whatever its number of replicas.

    python load.py <logins per second> <seconds>
Each login opens a new mTLS connection, so the Service spreads them over all the Pods.
"""
import json
import ssl
import sys
import threading
import time
import urllib.request

rate, seconds = float(sys.argv[1]), float(sys.argv[2])
context = ssl.create_default_context(cafile="/certs/ca.crt")
context.load_cert_chain("/certs/api-gateway.crt", "/certs/api-gateway.key")
body = json.dumps({"email": "demo@msoa.shop", "password": "demo123"}).encode()
results = []


def login():
    request = urllib.request.Request("https://auth:8443/api/auth/login", body, {"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=20, context=context) as r:
            r.read()
            results.append((True, time.perf_counter() - start))
    except OSError:
        results.append((False, 0))


threads, begin = [], time.perf_counter()
for i in range(int(rate * seconds)):
    time.sleep(max(0, begin + i / rate - time.perf_counter()))
    threads.append(threading.Thread(target=login))
    threads[-1].start()
for thread in threads:
    thread.join()
times = sorted(t for ok, t in results if ok)
print(f"{rate}/s for {seconds:.0f}s: {len(times)} ok, {len(results) - len(times)} failed, "
      f"median {times[len(times) // 2] * 1000:.0f} ms, p95 {times[int(len(times) * .95)] * 1000:.0f} ms")
