# Lab 5 — API Gateway : mes réponses (Youssef)

Extrait de `docs/lab5-answers.md` du dépôt d'équipe : uniquement mes sections du Problem 1.

## Part I — Analyse

#### Q1. Communication directe vs intermédiaire commun (Youssef)

| Critère | Frontend → chaque microservice (direct) | Frontend → intermédiaire commun → microservices |
|---|---|---|
| **Couplage** | Fort. Le frontend connaît 6 adresses (`backend.js` : ports 8081 à 8086) et sait quel service porte chaque opération. Si un service est déplacé, scindé ou fusionné, il faut modifier et redéployer le client. | Faible. Le client ne connaît qu'**une** adresse (8080). La répartition en services, leurs ports et leur nombre deviennent un détail interne, que l'on peut faire évoluer sans toucher au client. |
| **Sécurité** | Six services exposés, donc six surfaces d'attaque. Chacun doit gérer lui-même CORS, TLS, limitation de débit, authentification et journalisation. Une configuration oubliée sur un seul service suffit à ouvrir une faille. | Un seul point exposé. Les services peuvent rester sur le réseau interne. Les règles transverses (CORS, TLS, contrôle du jeton, limitation de débit, journal des accès) sont appliquées au même endroit. |
| **Maintenabilité** | Une règle transverse doit être réécrite dans chaque service, et souvent dans des langages différents. Changer une adresse oblige à modifier le client. | Les règles transverses sont centralisées, et les tables de routage se changent sans toucher au client ni aux services. |
| **Limites** | Pas de composant en plus. Un appel réseau en moins, donc une latence légèrement plus faible. | Un composant de plus à déployer et à surveiller. Un saut réseau supplémentaire (quelques ms). La gateway devient un **point unique de défaillance** et un goulot potentiel : il faut pouvoir la répliquer, et elle doit rester légère. |

En résumé, la communication directe est plus simple au départ, mais elle expose l'architecture interne au client. L'intermédiaire ajoute un composant, en échange d'un client découplé et d'une sécurité centralisée.

#### Q2. L'intermédiaire doit-il porter la logique métier ? (Youssef)

**Non.** Il doit seulement **coordonner l'accès** aux microservices existants : router, transmettre la requête telle quelle, renvoyer la réponse, et appliquer des règles **transverses** qui ne dépendent d'aucun domaine (CORS, timeouts, `X-Forwarded-*`, journal des accès, et plus tard l'authentification ou la limitation de débit).

Justification :
- **Responsabilité des données.** Les règles métier (prix, stock, statut d'une commande, paiement) appartiennent au service qui possède les données correspondantes : Catalog, Inventory, Orders, Payments. Si la gateway calculait un total ou vérifiait un stock, deux composants porteraient la même règle et finiraient par diverger.
- **Autonomie des équipes.** Avec une gateway « intelligente », chaque évolution métier obligerait à modifier et redéployer la gateway, ce qui recrée un **monolithe** au centre de l'architecture et un couplage entre toutes les équipes.
- **Disponibilité et performance.** La gateway est sur le chemin de **toutes** les requêtes. Plus elle fait de travail, plus elle est lente et fragile, et une erreur métier dans la gateway bloquerait toute la plateforme.
- **Règle fondamentale du lab.** Les contrats REST existants ne changent pas : la gateway transmet `/api/orders/123` tel quel à `orders-service`, sans réécrire les chemins ni les corps.

Notre gateway suit cette règle : elle ne contient qu'une table de routage (`routes.py`), un registre d'adresses et un proxy transparent (`proxy.py`).

#### Q3. Pattern architectural retenu (Youssef)

Le pattern retenu est **API Gateway** : un **point d'entrée unique**, placé devant les microservices, qui reçoit toutes les requêtes des clients, choisit le service concerné selon des règles de routage, transmet la requête et renvoie la réponse.

Il est plus approprié que la communication directe parce qu'il répond aux trois besoins de l'énoncé :
1. **Simplifier l'intégration du client.** Le frontend n'a plus qu'une URL de base (`http://127.0.0.1:8080`) au lieu de six.
2. **Réduire la dépendance à l'architecture interne.** On peut déplacer, scinder ou répliquer un service, ou changer son port, sans modifier le client. Avec la Service Discovery du Problème 2, on n'a même plus besoin de modifier la gateway.
3. **Limiter l'exposition directe.** Seule la gateway est exposée. Les services peuvent rester sur le réseau interne, et les contrôles transverses sont faits une seule fois.

Variantes de ce pattern :
- **Backend for Frontend (BFF)** : une gateway par type de client (web, mobile). Elle n'est utile que si les clients ont des besoins différents, ce qui n'est pas le cas ici, puisque nous n'avons qu'un frontend web.
- **Agrégation** : la gateway combine plusieurs appels. Nous l'écartons, conformément à Q2, pour ne pas mettre de logique dans la gateway.

Pour limiter le risque de point unique de défaillance, la gateway reste **sans état métier**. On peut donc en lancer plusieurs instances derrière un répartiteur de charge.

## Part II — Implémentation

#### 5c. Transparence HTTP (Youssef)

La gateway agit comme un **reverse proxy transparent** ([`services/api-gateway/proxy.py`](../services/api-gateway/proxy.py)).

**Ce qui est conservé dans la requête transmise :**
- la **méthode** (GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD) ;
- le **chemin**, sans réécriture : `/api/orders/123` est transmis tel quel ;
- la **query string**, à l'identique (`?userId=u-1&x=a%20b`) ;
- le **corps**, en octets bruts, quel que soit le `Content-Type` ;
- les **en-têtes de bout en bout** : `Authorization`, `Content-Type`, `Accept`, `Accept-Language`, en-têtes personnalisés, etc.

**Ce qui est volontairement modifié :**
- Les **en-têtes hop-by-hop** (RFC 9110 §7.6.1 : `Connection`, `Keep-Alive`, `TE`, `Trailer`, `Transfer-Encoding`, `Upgrade`, `Proxy-Authorization`, `Proxy-Authenticate`, ainsi que ceux cités dans `Connection: ...`) ne sont **pas** recopiés, dans les deux sens. Ils décrivent une connexion, pas le message.
- `Host` et `Content-Length` sont recalculés pour la nouvelle requête.
- La gateway **ajoute** `X-Forwarded-For` (IP du client, ajoutée à la chaîne existante), `X-Forwarded-Proto` (`http` / `https`) et `X-Forwarded-Host` (hôte demandé par le client). Le service sait ainsi qui est le vrai client, malgré l'intermédiaire.

**Réponse renvoyée au client :**
- **même code** (200, 201, 204, 3xx, 400, 401, 404, 409, 500...) ;
- **même corps** ;
- **mêmes en-têtes** (`Location`, `Set-Cookie`, en-têtes personnalisés), sauf les hop-by-hop ;
- une redirection 3xx est **renvoyée** au client, pas suivie par la gateway.

**Quand le service ne répond pas, la gateway répond à sa place**, avec le format `{"error": ...}` qu'elle utilise déjà pour 404 et 503 :

| Situation | Code | Pourquoi |
|---|---|---|
| Connexion refusée ou erreur réseau (service arrêté) | **502 Bad Gateway** | La gateway n'a pas obtenu de réponse valide du service. |
| Aucune réponse avant le timeout (`GATEWAY_UPSTREAM_TIMEOUT`, 5 s par défaut) | **504 Gateway Timeout** | Le service est joignable mais trop lent. La gateway n'attend pas indéfiniment. |
| Aucune adresse pour le service | 503 | Déjà en place (Douae, puis registry au Problème 2). |

**Vérification :**
- Tests automatisés `tests/test_proxy.py` (20 tests). Suite complète de la gateway : **68 passed**.
- Sur les vrais services, 6 requêtes vers Auth et Catalog donnent le **même code et le même corps** en direct et via la gateway, y compris les erreurs 404, 401 et 400. Un service bloqué donne **504**, Catalog arrêté donne **502**, et la gateway reste `UP`.
- Détails : [lab5-evidence/youssef/5c-transparence.md](lab5-evidence/youssef/5c-transparence.md).

#### 5e. Vérification (ma partie)

Partie Youssef : cas que la comparaison ci-dessus ne couvre pas. Il s'agit des requêtes **avec corps
et en-têtes**, et des **pannes** du service appelé. Mesures faites sur les vrais services (Auth :8081,
Catalog :8082) avec [`lab5-evidence/youssef/verify_5c.py`](lab5-evidence/youssef/verify_5c.py).

| Requête | Direct | Via gateway | Ce que ça vérifie |
|---|---|---|---|
| `GET /products/3?lang=fr` | 200 | 200, corps identique | la query string est transmise |
| `POST /api/auth/login` (corps JSON, bon mot de passe) | 200 | 200, même `user`* | le corps JSON du POST arrive au service |
| `POST /api/auth/register` (champ manquant) | 400 | 400, corps identique | une erreur de validation revient intacte |
| `GET /api/auth/me` avec `Authorization: Bearer <token>` | — | 200, `demo@msoa.shop` | l'en-tête `Authorization` est transmis |
| Service bloqué (accepte la connexion, ne répond pas) | — | **504** `{"error": "... timed out"}` | timeout géré par la gateway |
| Catalog arrêté | — | **502** `{"error": "... is unreachable"}` | service injoignable géré par la gateway |
| `GET /health` pendant ces pannes | — | 200 `{"status": "UP"}` | la gateway reste disponible |

\* Le `token` est aléatoire à chaque connexion, donc seul `user` est comparé.

Une panne d'un service ne bloque donc ni le client ni la gateway : le client reçoit une erreur claire
(502 ou 504) au lieu d'attendre sans fin. Détails :
[lab5-evidence/youssef/5c-transparence.md](lab5-evidence/youssef/5c-transparence.md).
