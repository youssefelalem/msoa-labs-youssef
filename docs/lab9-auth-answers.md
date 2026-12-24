# Lab 9 — Résilience et sécurité : service Auth (Youssef)

**Tests :** 24/12/2026, sur un cluster Kubernetes local d'un seul nœud (k3s 1.33 dans Docker)
**Code :** [`services/auth/`](../services/auth/), [`k8s/lab9/`](../services/auth/k8s/lab9/) · **Preuves :** [`lab9-evidence/`](lab9-evidence/)

## Problem 1 — S'adapter à la charge

### Q1

**a. Choix : HPA.**
- La charge change vite et revient tous les jours. Le HPA ajoute des Pods sans arrêter ceux qui tournent, alors que le VPA peut devoir recréer un Pod pour changer ses ressources.
- Auth peut avoir plusieurs réplicas : ses comptes et ses sessions sont dans PostgreSQL (Lab 8), pas dans le Pod.
- Plusieurs Pods améliorent aussi la disponibilité.
- **Pourquoi pas les deux ?** Ici, ils utiliseraient la même métrique, le CPU. Si le VPA change la *request*, le pourcentage calculé par le HPA change aussi, et leurs décisions se gênent.

**b. Utilisation moyenne** = usage / request

| Période | Calcul | Utilisation |
|---|---|---|
| Heures normales | 40m / 200m | **20 %** |
| Vente flash | 180m / 200m | **90 %** |

**c. Réplicas voulus** = ⌈réplicas actuels × utilisation / cible⌉

| Période | Calcul | Résultat |
|---|---|---|
| Heures normales | ⌈3 × 20 / 70⌉ = ⌈0,86⌉ | **1** |
| Vente flash | ⌈3 × 90 / 70⌉ = ⌈3,86⌉ | **4** |

Les deux résultats sont entre le minimum (1) et le maximum (6).

### Q2 — Mise en œuvre et simulation

- [`auth.yaml`](../services/auth/k8s/lab9/auth.yaml) : 3 réplicas au départ, `requests.cpu: 200m`.
- [`hpa.yaml`](../services/auth/k8s/lab9/hpa.yaml) : 1 à 6 réplicas, cible 70 %. La métrique `ContainerResource` mesure seulement le conteneur `auth`, pas le sidecar NGINX de la question 9.
- J'ai réduit l'attente avant une baisse de 300 s à 60 s, pour observer le scénario plus vite.

**Simulation :** [`load.py`](lab9-evidence/load.py) envoie des `login` à un rythme constant. Un `login` a coûté environ 620 ms de CPU, à cause de bcrypt. J'en déduis le rythme de chaque scénario :

| Scénario | CPU total visé | Rythme |
|---|---|---|
| Heures normales | 3 × 40m = 120m | 0,18 login/s |
| Vente flash | 3 × 180m = 540m | 0,85 login/s |

### Q3 — Observation et comparaison

Commandes utilisées : `kubectl top pod --containers`, `kubectl get hpa`, `kubectl get deploy` et `kubectl describe hpa` ([sortie complète](lab9-evidence/q3-autoscaling.txt)).

| | Heures normales | Vente flash |
|---|---|---|
| CPU par Pod avec 3 réplicas (visé) | 40m (20 %) | 180m (90 %) |
| CPU par Pod avec 3 réplicas (`kubectl top`) | 21m à 42m, moyenne 31m | 135m à 199m, moyenne 159m |
| Utilisation vue par le HPA avec 3 réplicas | 14 à 31 % | 70 à 107 % |
| Réplicas théoriques | 1 | 4 |
| **Réplicas à la fin** | **1** | **4** |
| Requêtes échouées | 0 sur 41 | 0 sur 195 |

**Comparaison :** à la fin, les nombres de réplicas sont ceux de la question 1, avec deux différences pendant le test :

- **Passage par 5 réplicas :** pendant la vente flash, une mesure est montée à 107 %. Le HPA a calculé ⌈3 × 107 / 70⌉ = 5. Ensuite, l'utilisation est descendue entre 45 et 61 %, et le HPA est revenu à 4. La théorie utilise une moyenne fixe, alors que le HPA réagit à des mesures qui varient.
- **Délai :** aux heures normales, la baisse de 3 à 1 a attendu la fenêtre de 60 s. Le HPA évite ainsi de retirer un Pod trop vite.

Avec 1 seul Pod aux heures normales, le CPU monte à 117m (58 %). C'est normal : ce Pod reçoit toute la charge, et il reste sous la cible. En contrepartie, une panne de ce Pod arrête Auth pendant son redémarrage. En production, je choisirais un minimum de 2.

## Problem 2 — Sécuriser les requêtes avec JWT

### Q4

**a. Endpoints d'Auth**

| Endpoint | Accès |
|---|---|
| `POST /register`, `POST /login` | Public : l'utilisateur n'a pas encore de jeton |
| `GET /me` | Protégé : l'utilisateur connecté, pour son propre compte |
| `POST /logout` | Ferme seulement la session du jeton envoyé. Sans jeton, il ne fait rien. |
| `GET /users` (nouveau) | Protégé : `ADMIN` seulement |
| `POST /oauth/token` (nouveau) | Partenaires externes, avec leur `client_id` et leur secret |
| `GET /`, `GET /health` | Public : état du service, sans donnée |

**b. Contenu, durée et vérifications**

| Claim | Valeur | Utilité |
|---|---|---|
| `sub` | identifiant de l'utilisateur | Savoir à qui appartiennent les données |
| `role` | `CUSTOMER` ou `ADMIN` | Décider des permissions |
| `iss` | `auth-service` | Qui a créé le jeton |
| `aud` | `msoa-api` | Pour quelle application il est valable |
| `iat`, `exp` | dates | Durée de vie |
| `jti` | identifiant unique | Distinguer deux connexions |

- **Pas de nom ni d'e-mail :** un JWT est signé, mais pas chiffré. Tout le monde peut le lire.
- **Durée : 30 minutes.** Un jeton volé est vite inutile. En contrepartie, l'utilisateur doit se reconnecter après 30 minutes, car il n'y a pas encore de *refresh token*.
- **Vérifications :** signature, algorithme fixé à `RS256`, `iss`, `aud`, `exp`, et présence de ces claims.
- **Pourquoi RS256 ?** Auth signe avec une clé privée, et les autres services vérifient avec la clé publique. Avec HS256, tous partageraient le même secret : un seul service compromis pourrait fabriquer des jetons `ADMIN`.

**c. Où valider ?**
- **Dans chaque microservice :** c'est obligatoire. Une requête interne peut éviter le Gateway.
- **Dans le Gateway :** c'est utile pour refuser tôt un mauvais jeton, mais cela ne suffit pas.
- **L'autorisation** se décide dans le service qui possède la donnée, car lui seul connaît ses règles.

### Q5 — Auth génère un JWT signé

- [`tokens.py`](../services/auth/tokens.py) crée et signe le jeton. `POST /login` le renvoie dans le champ `token`, comme avant.
- La clé privée vient d'un Secret Kubernetes. Elle n'est ni dans git, ni dans l'image.
- Auth refuse de démarrer si les deux clés ne vont pas ensemble.
- **Déconnexion :** Auth garde la table `sessions`, donc `/me` refuse un jeton déconnecté. Les autres services l'acceptent encore jusqu'à son expiration, 30 minutes au maximum. C'est le prix d'une validation sans appel à Auth. Un changement de rôle suit la même règle.

### Q6 — Transmission et validation

| Élément | État |
|---|---|
| Frontend | Rien à changer : `apiClient.js` envoie déjà `Authorization: Bearer <token>` |
| Gateway | Rien à changer : `proxy.py` transmet déjà cet en-tête |
| Auth | Fait : `/me` et `/users` valident le JWT |
| Autres services | [`jwt_guard.py`](../services/auth/jwt_guard.py) est prêt à être copié. **Chaque responsable doit encore l'ajouter à son service.** |

Exemple pour Catalog :

```python
@app.patch("/products/{id}/price", dependencies=[Depends(require_role("ADMIN"))])
```

### Q7 — Vérification

Requêtes envoyées à `GET /api/auth/users` à travers le Gateway de l'équipe ([sortie complète](lab9-evidence/q7-q10-q12-verification.txt)) :

| Cas | Code | Explication |
|---|---|---|
| a. Sans JWT | **401** | Auth ne sait pas qui appelle |
| b. JWT expiré | **401** | La signature est bonne, mais `exp` est dépassé |
| b. Rôle changé en `ADMIN` dans le jeton | **401** | La signature ne correspond plus au contenu |
| c. JWT valide, rôle `CUSTOMER` | **403** | L'utilisateur est connu, mais il n'a pas le droit |
| d. JWT valide, rôle `ADMIN` | **200** | La liste est renvoyée, sans les mots de passe |
| Gateway évité, sans JWT | **401** | Auth vérifie lui-même |

**401** veut dire « je ne sais pas qui vous êtes », et **403** « je sais qui vous êtes, mais c'est interdit ».

Ces résultats concernent Auth. Le test de toute l'application sera possible quand les autres services utiliseront `jwt_guard.py`.

## Problem 3 — Sécuriser les communications internes

### Q8

**a. Communications d'Auth à protéger**

| Communication | Données sensibles | État |
|---|---|---|
| Gateway → Auth | Mots de passe, jetons | mTLS (Q9) |
| Auth → PostgreSQL | Hachés des mots de passe, sessions | Mot de passe, mais **pas encore chiffrée** |

**b. Certificats et confiance**

| Certificat | Usage |
|---|---|
| CA interne | Signe les autres. Sa clé privée ne va jamais dans le cluster. |
| `auth` (serveur) | Prouve au Gateway qu'il parle à Auth |
| `api-gateway` (client) | Prouve à Auth que l'appel vient du Gateway |

Chaque service fait confiance à la CA interne, et garde sa clé privée pour lui. Les certificats durent 90 jours. En production, un outil comme cert-manager les renouvellerait.

**La CA ne suffit pas.** Dans l'énoncé, Shipping est compromis, mais il possède un vrai certificat signé par la même CA. Il faut donc aussi vérifier **le nom** du service.

### Q9 — mTLS entre le Gateway et Auth

```
Gateway ──── mTLS :8443 ────> [ Pod Auth : NGINX ── 127.0.0.1:8081 ──> Auth ]
```

- **Côté Auth :** un sidecar NGINX vérifie le certificat, puis accepte seulement `CN=api-gateway` ([`nginx-mtls.conf`](../services/auth/k8s/lab9/nginx-mtls.conf)). Auth écoute sur `127.0.0.1`, donc on ne peut pas contourner NGINX.
- **Côté Gateway :** [`main_mtls.py`](../services/api-gateway/main_mtls.py) ajoute le certificat client. Le code du Gateway de l'équipe n'est pas modifié.

### Q10 — Vérification

| Client | Résultat | Explication |
|---|---|---|
| a. Certificat valide `api-gateway` | **200** | CA connue et nom autorisé |
| b. Sans certificat | **400** | NGINX : `No required SSL certificate was sent` |
| c. Bon nom, mais CA inconnue | **400** | NGINX : `The SSL certificate error` |
| Certificat valide `shipping` | **403** | CA connue, mais ce service n'a pas le droit d'appeler Auth |
| Client qui ne connaît pas notre CA | échec TLS | Le client refuse le serveur : la vérification est bien **mutuelle** |

Pour b et c, NGINX termine la connexion TLS, puis répond 400. La requête n'arrive jamais à Auth.

## Problem 4 — Partenaires externes (OAuth 2.0)

### Q11

| | Comptabilité | Gestion du stock | Fournisseurs |
|---|---|---|---|
| **Client** | Logiciel du comptable | Système de stock externe | Système du fournisseur |
| **Propriétaire des ressources** | L'entreprise | L'entreprise | Le fournisseur, pour ses propres produits |
| **Ressources protégées** | Paiements et transactions | Quantités en stock | Produits du Catalog |
| **Scopes** | `payments:read` | `inventory:read`, `inventory:update` | `catalog:create`, `catalog:update` |
| **Restrictions** | Lecture seule, aucun remboursement | Ni prix, ni commandes, ni paiements | Seulement ses produits : Catalog compare le fournisseur du produit avec `sub` |

Les trois clients sont des systèmes qui agissent sans utilisateur connecté. J'utilise donc le flux **Client Credentials**.

### Q12 — Mise en œuvre

Auth ne correspond à aucun des trois scénarios : c'est le **serveur d'autorisation** des trois. J'ai réalisé cette partie dans [`oauth.py`](../services/auth/oauth.py), et je l'ai testée avec le scénario du stock :

1. Le partenaire envoie `client_id`, son secret et les scopes à `POST /api/auth/oauth/token`.
2. Auth vérifie le secret et les scopes accordés, puis renvoie un JWT valable 15 minutes.
3. Le partenaire appelle Inventory avec ce JWT. Inventory vérifie la signature et le scope.

Pour ce test, j'ai lancé le service Inventory de l'équipe **sans modifier son code**, avec une vérification placée devant ([`inventory_guarded.py`](lab9-evidence/inventory_guarded.py)). L'intégration définitive revient à la responsable d'Inventory.

| Opération | Jeton | Résultat |
|---|---|---|
| Lire le stock | `inventory:read inventory:update` | **200** |
| Ajouter 1 au stock | `inventory:read inventory:update` | **200** (12 → 13) |
| Lire le stock | `inventory:read` | **200** |
| Ajouter 1 au stock | `inventory:read` | **403** |
| Lire le stock | aucun | **401** |
| Lister les comptes d'Auth | jeton du partenaire | **403** |
| Demander `payments:read` | — | **400** `invalid_scope` |
| Mauvais secret | — | **401** `invalid_client` |

Le secret du partenaire est affiché une seule fois. La base garde seulement son haché.

## Limites

- Les autres microservices ne valident pas encore les JWT (Q6).
- La connexion entre Auth et PostgreSQL n'est pas chiffrée.
- Il n'y a pas de *refresh token*, ni de rotation automatique des clés.

## Refaire les tests

Les manifests et les commandes sont dans [`k8s/lab9/README.md`](../services/auth/k8s/lab9/README.md). Les tests utilisent en plus [`demo.yaml`](lab9-evidence/demo.yaml), [`verify_lab9.py`](lab9-evidence/verify_lab9.py) et [`autoscaling.sh`](lab9-evidence/autoscaling.sh).
