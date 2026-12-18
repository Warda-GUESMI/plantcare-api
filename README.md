# 🌱 Plant Care API

API REST (FastAPI) pour enregistrer ses plantes, savoir quand les arroser, et suivre
en direct combien meurent de soif (métrique Prometheus `plants_died_total`).

Une plante est `ok`, puis `thirsty` quand l'arrosage est dû, puis `dead` si elle n'est pas
arrosée sous 2x son intervalle.

## Prérequis
Python 3.12, Docker + Docker Compose, kind (ou minikube) et kubectl.

## Lancement local
```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
pytest -v
```
Documentation interactive : http://localhost:8000/docs

## Docker
```bash
docker build -t plantcare-api .
docker run -p 8000:8000 plantcare-api
```
Image publiée : `docker.io/<DOCKERHUB_USER>/plantcare-api`

## Stack complète (API + Prometheus + Grafana)
```bash
docker compose up --build
```
API : :8000, Prometheus : :9090, Grafana : :3000 (admin / admin, dashboard "Plant Care").

## Kubernetes (kind)
```bash
kind create cluster
docker build -t plantcare-api:local .
kind load docker-image plantcare-api:local
sed 's|DOCKERHUB_USER/plantcare-api:latest|plantcare-api:local|' k8s/deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/service.yaml
kubectl get pods,svc
kubectl port-forward svc/plantcare-api 8000:8000
```

## Exemples d'API
```bash
# Créer une plante (à arroser toutes les 20 s pour la démo)
curl -X POST localhost:8000/plants -H 'Content-Type: application/json' \
  -d '{"name":"Cactus","species":"Opuntia","water_every_seconds":20}'
curl localhost:8000/plants
curl -X POST localhost:8000/plants/<id>/water
curl -X DELETE localhost:8000/plants/<id>
curl localhost:8000/metrics
```

## Observabilité
- **Métriques** : `/metrics` (requêtes, latence, `plants_alive`, `plants_thirsty`, `plants_died_total`)
- **Logs** : JSON sur stdout (méthode, chemin, statut, durée, `trace_id`)
- **Tracing** : OpenTelemetry, spans affichés sur la console

## Sécurité
- **SAST** : Bandit (job `sast`, rapport en artefact)
- **DAST** : OWASP ZAP baseline (job `dast`, rapport en artefact)

## CI/CD
GitHub Actions : test → SAST → build & push Docker Hub → DAST → deploy sur kind.
Secrets requis : `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`.
