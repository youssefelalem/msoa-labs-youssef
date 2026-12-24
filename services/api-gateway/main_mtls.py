"""Lab 9 - Q9: the team Gateway, with a client certificate for its calls to Auth.

The Gateway code is unchanged: create_app() already accepts a transport.
Run: uvicorn main_mtls:app   (AUTH_SERVICE_URL=https://auth:8443)
"""
import os
import ssl

import httpx

import config
from main import create_app

TLS_DIR = os.getenv("GATEWAY_TLS_DIR", "/etc/tls")

# Trusts only the internal CA, checks the name in the server certificate,
# and presents the Gateway's own certificate.
context = ssl.create_default_context(cafile=f"{TLS_DIR}/ca.crt")
context.load_cert_chain(f"{TLS_DIR}/tls.crt", f"{TLS_DIR}/tls.key")

app = create_app(services=config.static_services(), transport=httpx.AsyncHTTPTransport(verify=context))
