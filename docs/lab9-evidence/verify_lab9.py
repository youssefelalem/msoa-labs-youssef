"""Lab 9: checks of Q7, Q10 and Q12 on the running cluster. Run inside the lab9-client Pod.

Environment: ADMIN_EMAIL / ADMIN_PASSWORD (an ADMIN account), CLIENT_SECRET (stock-partner).
"""
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

import jwt

GATEWAY, AUTH = "http://api-gateway:8080", "https://auth:8443"
failures = 0


def call(method, url, token=None, body=None, form=None, context=None):
    headers, data = {}, None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    request = urllib.request.Request(url, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10, context=context) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, " ".join(text.split())[:90]
    except (urllib.error.URLError, ssl.SSLError, ConnectionError) as e:
        return "TLS", str(getattr(e, "reason", e))[:110]


def check(label, expected, result):
    global failures
    status, body = result
    ok = status == expected
    failures += not ok
    if isinstance(body, dict):
        body = body.get("message") or {k: v for k, v in body.items() if k not in ("access_token", "token", "user")}
    if isinstance(body, list):
        body = f"{len(body)} accounts"
    print(f"{'OK  ' if ok else 'FAIL'} {status!s:<4} {label:<52} {body}")


def login(email, password):
    return call("POST", f"{GATEWAY}/api/auth/login", body={"email": email, "password": password})[1]["token"]


def tls(name=None):
    context = ssl.create_default_context(cafile="/certs/ca.crt")
    if name:
        context.load_cert_chain(f"/certs/{name}.crt", f"/certs/{name}.key")
    return context


print("== Q7: JWT, through the Gateway")
customer = login("demo@msoa.shop", "demo123")
admin = login(os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"])
print("     claims:", json.dumps(jwt.decode(admin, options={"verify_signature": False})))
now = int(time.time())
expired = jwt.encode({"iss": "auth-service", "aud": "msoa-api", "sub": "user-1", "role": "ADMIN",
                      "iat": now - 7200, "exp": now - 3600}, open("/etc/jwt/private.pem").read(), "RS256")
head, payload, signature = customer.split(".")
forged = ".".join([head, admin.split(".")[1], signature])
users, me = f"{GATEWAY}/api/auth/users", f"{GATEWAY}/api/auth/me"
check("a. no JWT                    GET /users", 401, call("GET", users))
check("a. no JWT                    GET /me", 401, call("GET", me))
check("b. role changed to ADMIN     GET /users", 401, call("GET", users, forged))
check("b. expired                   GET /users", 401, call("GET", users, expired))
check("c. CUSTOMER                  GET /users", 403, call("GET", users, customer))
check("d. ADMIN                     GET /users", 200, call("GET", users, admin))
check("d. CUSTOMER                  GET /me", 200, call("GET", me, customer))
check("   Gateway bypassed, no JWT  GET /users", 401, call("GET", f"{AUTH}/api/auth/users", context=tls("api-gateway")))

print("\n== Q10: mTLS, straight to Auth")
check("a. valid certificate of api-gateway", 200, call("GET", f"{AUTH}/", context=tls("api-gateway")))
check("b. no certificate", 400, call("GET", f"{AUTH}/", context=tls()))
check("c. right name, unknown CA", 400, call("GET", f"{AUTH}/", context=tls("rogue")))
check("+  shipping: trusted CA, wrong service", 403, call("GET", f"{AUTH}/", context=tls("shipping")))
check("+  client that does not trust our CA", "TLS", call("GET", f"{AUTH}/", context=ssl.create_default_context()))
check("+  old plain HTTP port 8081", "TLS", call("GET", "http://auth:8081/"))

print("\n== Q12: OAuth 2.0 client credentials (stock-partner)")


def ask(scope, secret=os.environ["CLIENT_SECRET"]):
    return call("POST", f"{GATEWAY}/api/auth/oauth/token", form={
        "grant_type": "client_credentials", "client_id": "stock-partner", "client_secret": secret, "scope": scope})


stock, release = f"{GATEWAY}/api/inventory/1", f"{GATEWAY}/api/inventory/release"
one = {"items": [{"productId": 1, "quantity": 1}]}
both = ask("inventory:read inventory:update")
check("token for inventory:read inventory:update", 200, both)
check("wrong secret", 401, ask("inventory:read", "wrong"))
check("scope payments:read, never granted", 400, ask("payments:read"))
full, read_only = both[1]["access_token"], ask("inventory:read")[1]["access_token"]
check("read stock      token read+update", 200, call("GET", stock, full))
check("add 1 to stock  token read+update", 200, call("POST", release, full, one))
check("read stock      token read only", 200, call("GET", stock, read_only))
check("add 1 to stock  token read only", 403, call("POST", release, read_only, one))
check("read stock      no token", 401, call("GET", stock))
check("list accounts   token read+update", 403, call("GET", users, full))

print(f"\n{failures} unexpected result(s)")
raise SystemExit(bool(failures))
