# MSOA — Travail individuel de Youssef EL ALEM

Module *Microservice-oriented Architectures* (Prof. Zouheir BANOU), Master Big Data & Data Science.

Ce dépôt regroupe **ma partie** de chaque lab. Elle est extraite du dépôt d'équipe
[DOUAEM449/MSOA-E-com-Microservices](https://github.com/DOUAEM449/MSOA-E-com-Microservices),
avec l'historique des commits. Mon microservice est **Auth** (port 8081).

## Mon travail par lab

| Lab | Ce que j'ai fait | Où |
|---|---|---|
| **Lab 2** — Microservices | Service Auth : FastAPI, SQLite, mots de passe hachés avec bcrypt | [`services/auth/`](services/auth/) |
| **Lab 3** — Contrats d'API | Contrat des 4 endpoints, format d'erreur commun, OpenAPI, collection Postman | [`API_CONTRACT.md`](services/auth/API_CONTRACT.md), [`postman/`](services/auth/postman/) |
| **Lab 4** — Communication | gRPC entre Orders et Inventory (scénario 1, en binôme avec Taha) | [`proto/`](proto/), [rapport](docs/rapport/lab4-grpc-server-youssef.md) |
| **Lab 5** — API Gateway | Analyse Q1–Q3, transparence HTTP (5c), 502/504, `X-Forwarded-*`, vérification (5e) | [`proxy.py`](services/api-gateway/proxy.py), [réponses](docs/lab5-answers-youssef.md) |
| **Lab 6** — Docker | Image Auth publiée : [`youssefelalem/auth-service:1.0`](https://hub.docker.com/r/youssefelalem/auth-service) | [`Dockerfile`](services/auth/Dockerfile), [réponses](docs/lab6-auth-answers.md) |
| **Lab 7** — Kubernetes | 3 réplicas, Service, NGINX pondéré, tolérance aux pannes | [`k8s/`](services/auth/k8s/), [réponses](docs/lab7-auth-answers.md) |
| **Lab 8** — Gestion des données | PostgreSQL avec volume, migration depuis SQLite, sessions partagées entre réplicas | [`docker-compose.yml`](services/auth/docker-compose.yml), [réponses](docs/lab8-auth-answers.md) |
| **Lab 9** — Résilience et sécurité | HPA, JWT signé (RS256), mTLS entre le Gateway et Auth, OAuth 2.0 *Client Credentials* | [`k8s/lab9/`](services/auth/k8s/lab9/), [réponses](docs/lab9-auth-answers.md) |

## Lancer et tester Auth

```bash
cd services/auth
docker compose up -d --wait auth-db        # PostgreSQL
pip install -r requirements.txt pytest httpx
python -m pytest -q tests
bash make_secrets.sh                       # clés JWT, une seule fois
export JWT_PRIVATE_KEY_FILE=secrets/jwt/private.pem JWT_PUBLIC_KEY_FILE=secrets/jwt/public.pem
python -m uvicorn main:app --port 8081     # Swagger : http://localhost:8081/docs
```

## À savoir

- **Auth** fonctionne seul depuis ce dépôt, avec Docker pour sa base PostgreSQL.
- Le code **gRPC** (Lab 4) et **`proxy.py`** (Lab 5) s'intègrent dans des services de l'équipe
  (Inventory, Orders, API Gateway). Pour les exécuter avec leurs tests, il faut le dépôt d'équipe.
- Quelques commits de coéquipiers apparaissent dans l'historique, car ils ont touché ces mêmes
  fichiers (squelette initial, `proxy.py` de départ, Dockerfile). Leur auteur est conservé.
