#!/usr/bin/env bash
# Lab 9: put the files made by make_secrets.sh into Kubernetes. Uses the current kubectl context.
set -euo pipefail
cd "$(dirname "$0")/../.."
KUBECTL=${KUBECTL:-kubectl}
apply() { $KUBECTL create "$@" --dry-run=client -o yaml | $KUBECTL apply -f -; }

# The password is chosen once: PostgreSQL keeps the first one in its volume.
if ! $KUBECTL get secret auth-db >/dev/null 2>&1; then
  password=$(openssl rand -hex 24)
  $KUBECTL create secret generic auth-db --from-literal=password="$password" \
    --from-literal=url="postgresql://auth:$password@auth-db:5432/auth"
fi
apply secret generic auth-jwt --from-file=secrets/jwt/private.pem --from-file=secrets/jwt/public.pem
apply secret generic auth-tls --from-file=tls.crt=secrets/tls/auth.crt --from-file=tls.key=secrets/tls/auth.key --from-file=ca.crt=secrets/tls/ca.crt
apply secret generic gateway-tls --from-file=tls.crt=secrets/tls/api-gateway.crt --from-file=tls.key=secrets/tls/api-gateway.key --from-file=ca.crt=secrets/tls/ca.crt
apply configmap jwt-public-key --from-file=secrets/jwt/public.pem
apply configmap auth-mtls-conf --from-file=nginx.conf=k8s/lab9/nginx-mtls.conf
