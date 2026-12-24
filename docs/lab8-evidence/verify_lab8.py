"""Lab 8 live check: 3 Auth replicas on one PostgreSQL, persistence, database failure.

Run from anywhere, Docker running:  python docs/lab8-evidence/verify_lab8.py
It uses the compose project of services/auth. The volume is never deleted.
"""
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

AUTH = Path(__file__).resolve().parents[2] / "services" / "auth"
OLD_IMAGE = "youssefelalem/auth-service:1.0"
DEMO = {"email": "demo@msoa.shop", "password": "demo123"}
failures = 0


def run(*args):
    done = subprocess.run(args, cwd=AUTH, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        sys.exit(f"{' '.join(args)}\n{done.stderr}")
    return done.stdout.strip()


def check(label, ok, detail=""):
    global failures
    failures += not ok
    print(f"[{'OK' if ok else 'ECHEC'}] {label}{'  ' + detail if detail else ''}")


def wait_for(url, status=200, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if httpx.get(url, timeout=8).status_code == status:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    return False


def replicas():
    ids = run("docker", "compose", "ps", "-q", "auth").split()
    urls = ["http://127.0.0.1:" + run("docker", "port", i, "8081/tcp").splitlines()[0].rsplit(":", 1)[1] for i in ids]
    for url in urls:
        if not wait_for(url + "/health"):
            sys.exit(f"{url} is not ready")
    return urls


def contract(url):
    """Status code and JSON keys of every case of the Lab 3 contract."""
    email = f"{uuid.uuid4().hex[:8]}@test.local"
    new = {"name": "Test", "email": email, "password": "Secret123"}
    with httpx.Client(base_url=url + "/api/auth", timeout=15) as c:
        calls = [("register", c.post("/register", json=new)), ("register, doublon", c.post("/register", json=new)),
                 ("register, champ manquant", c.post("/register", json={"email": email})),
                 ("login", c.post("/login", json=DEMO)),
                 ("login, mauvais mot de passe", c.post("/login", json={**DEMO, "password": "x"}))]
        auth = {"Authorization": "Bearer " + calls[3][1].json()["token"]}
        calls += [("me", c.get("/me", headers=auth)), ("logout", c.post("/logout", headers=auth)),
                  ("me après logout", c.get("/me", headers=auth))]
    return {name: (r.status_code, sorted(r.json()), r.json().get("message")) for name, r in calls}


print("== Q8 : mêmes endpoints qu'avec SQLite")
run("docker", "compose", "up", "-d", "--no-build", "--scale", "auth=3")
old = run("docker", "run", "-d", "--rm", "-p", "127.0.0.1::8081", OLD_IMAGE)
try:
    old_url = "http://127.0.0.1:" + run("docker", "port", old, "8081/tcp").splitlines()[0].rsplit(":", 1)[1]
    wait_for(old_url + "/")
    urls = replicas()
    before, after = contract(old_url), contract(urls[0])
finally:
    run("docker", "stop", "-t", "1", old)
for name in before:
    check(f"{name:<28} SQLite {before[name][0]} | PostgreSQL {after[name][0]}", before[name] == after[name])

print("== 3 réplicas, une seule base")
email = f"{uuid.uuid4().hex[:8]}@test.local"
account = {"email": email, "password": "Secret123"}
httpx.post(urls[0] + "/api/auth/register", json={"name": "Lab 8", **account}, timeout=15)
login = httpx.post(urls[1] + "/api/auth/login", json=account, timeout=15)
check("compte créé sur la réplique 1, login sur la réplique 2", login.status_code == 200, str(login.status_code))
auth = {"Authorization": "Bearer " + login.json().get("token", "")}
codes = [httpx.get(urls[i % 3] + "/api/auth/me", headers=auth, timeout=15).status_code for i in range(13)]
check("13 appels /me répartis sur les 3 réplicas", codes == [200] * 13, f"200 x{codes.count(200)}, 401 x{codes.count(401)}")

print("== Q6 : le volume survit à la suppression des conteneurs")
run("docker", "compose", "down")
check("conteneurs supprimés", run("docker", "compose", "ps", "-aq") == "")
run("docker", "compose", "up", "-d", "--no-build", "--scale", "auth=3")
urls = replicas()
check("login du même compte", httpx.post(urls[2] + "/api/auth/login", json=account, timeout=15).status_code == 200)
check("session d'avant la suppression", httpx.get(urls[0] + "/api/auth/me", headers=auth, timeout=15).status_code == 200)

print("== Base arrêtée")
run("docker", "compose", "stop", "-t", "5", "auth-db")
r = httpx.post(urls[0] + "/api/auth/login", json=DEMO, timeout=20)
check("login -> 503", r.status_code == 503, r.text)
check("Auth reste en vie (GET /)", httpx.get(urls[0] + "/", timeout=5).status_code == 200)
run("docker", "compose", "start", "auth-db")
check("reprise sans redémarrer Auth", wait_for(urls[0] + "/health"))
check("la session est toujours valable", httpx.get(urls[0] + "/api/auth/me", headers=auth, timeout=15).status_code == 200)

print("RÉSULTAT :", "tout est OK" if not failures else f"{failures} échec(s)")
sys.exit(bool(failures))
