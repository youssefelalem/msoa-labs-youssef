# Lab 9 — Auth dans Kubernetes : HPA, JWT et mTLS

| Fichier | Rôle |
|---|---|
| `auth-db.yaml` | PostgreSQL d'Auth, avec son volume |
| `auth.yaml` | Auth 3.0 et son sidecar NGINX (mTLS), et le Service sur le port 8443 |
| `nginx-mtls.conf` | Vérifie le certificat du client, puis son nom |
| `hpa.yaml` | 1 à 6 réplicas, cible 70 % du CPU |
| `create-secrets.sh` | Crée les Secrets et les ConfigMaps |

Ces fichiers remplacent le Deployment et le Service du Lab 7 (mêmes noms, port différent). Ne pas appliquer les deux.

```bash
cd services/auth
bash make_secrets.sh
docker build -t youssefelalem/auth-service:3.0 .
bash k8s/lab9/create-secrets.sh
kubectl apply -f k8s/lab9/auth-db.yaml -f k8s/lab9/auth.yaml -f k8s/lab9/hpa.yaml
```

- Le HPA a besoin de **Metrics Server** : `kubectl top pods` doit répondre. Docker Desktop ne l'installe pas par défaut.
- Le Gateway doit utiliser [`main_mtls.py`](../../../api-gateway/main_mtls.py), `AUTH_SERVICE_URL=https://auth:8443` et le Secret `gateway-tls` monté dans `/etc/tls`.
