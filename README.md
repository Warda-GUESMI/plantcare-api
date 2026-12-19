# 🌱 Plant Care API

[![CI/CD](https://github.com/Warda-GUESMI/plantcare-api/actions/workflows/ci.yml/badge.svg)](https://github.com/Warda-GUESMI/plantcare-api/actions/workflows/ci.yml)
[![Docker Hub](https://img.shields.io/docker/pulls/wardaguesmi/plantcare-api?logo=docker&label=Docker%20Hub)](https://hub.docker.com/r/wardaguesmi/plantcare-api)
![Python](https://img.shields.io/badge/python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Kubernetes](https://img.shields.io/badge/kubernetes-kind-326CE5?logo=kubernetes&logoColor=white)

A small REST API to register your plants and know when to water them. If you forget, they die, and you can watch it happen live on a Grafana dashboard.

The service itself is deliberately tiny (under 150 lines). The point of the project is the **DevOps chain around it**: CI/CD, containers, Kubernetes, observability and security scanning.

## Table of contents

- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [API reference](#api-reference)
- [Observability](#observability)
- [Security](#security)
- [CI/CD pipeline](#cicd-pipeline)
- [Kubernetes deployment](#kubernetes-deployment)
- [Project structure](#project-structure)
- [Roadmap](#roadmap)

## How it works

Each plant has a watering interval (`water_every_seconds`). Its status is computed on every read:

| Status | Meaning |
|---|---|
| `ok` | Watered recently, nothing to do |
| `thirsty` | Watering is due |
| `dead` | Not watered within **twice** its interval, and it cannot be revived |

Data is stored in memory, so it is lost on restart. This keeps the service stateless and simple to scale in Kubernetes.

## Architecture

```mermaid
flowchart LR
    subgraph Delivery
        GH[GitHub] --> CI[GitHub Actions] --> DH[Docker Hub] --> K8S[kind cluster]
    end
    subgraph Runtime
        C[Client] --> API[Plant Care API]
        PR[Prometheus] -- scrapes /metrics --> API
        GR[Grafana] --> PR
    end
```

| Area | Tools |
|---|---|
| Backend | FastAPI, pytest |
| CI/CD | GitHub Actions |
| Containers | Docker (multi-stage, non-root), Docker Compose, Docker Hub |
| Orchestration | Kubernetes (kind), kubectl |
| Observability | prometheus-client, Prometheus, Grafana, JSON logs, OpenTelemetry |
| Security | Bandit (SAST), OWASP ZAP (DAST) |

## Quick start

**Prerequisites:** Python 3.12, Docker with Compose, and for Kubernetes: kind and kubectl.

### Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open the interactive docs at <http://localhost:8000/docs>.

### Run the tests

```bash
pytest -v
```

### Run with Docker

```bash
docker run -p 8000:8000 wardaguesmi/plantcare-api:latest
```

Or build the image yourself:

```bash
docker build -t plantcare-api .
docker run -p 8000:8000 plantcare-api
```

### Run the full stack (API + Prometheus + Grafana)

```bash
docker compose up --build
```

| Service | URL | Notes |
|---|---|---|
| API | <http://localhost:8000> | Swagger UI on `/docs` |
| Prometheus | <http://localhost:9090> | Scrapes the API every 5 s |
| Grafana | <http://localhost:3000> | Login `admin` / `admin`, dashboard **Plant Care** |

## API reference

| Method | Endpoint | Description | Success |
|---|---|---|---|
| `GET` | `/health` | Health check (used by Kubernetes probes) | `200` |
| `POST` | `/plants` | Register a plant | `201` |
| `GET` | `/plants` | List all plants | `200` |
| `GET` | `/plants/{id}` | Get one plant | `200` |
| `POST` | `/plants/{id}/water` | Water a plant | `200` |
| `DELETE` | `/plants/{id}` | Remove a plant | `204` |
| `GET` | `/metrics` | Prometheus metrics | `200` |

Errors: `404` if the plant does not exist, `409` when watering a dead plant, `422` for invalid input.

### Examples

Create a plant that must be watered every 20 seconds (handy for a demo):

```bash
curl -X POST http://localhost:8000/plants \
  -H "Content-Type: application/json" \
  -d '{"name": "Cactus", "species": "Opuntia", "water_every_seconds": 20}'
```

```json
{
  "id": "a1b2c3d4",
  "name": "Cactus",
  "species": "Opuntia",
  "water_every_seconds": 20,
  "last_watered": 1797700000.0,
  "status": "ok",
  "next_watering_in": 20
}
```

```bash
curl http://localhost:8000/plants                          # list
curl -X POST http://localhost:8000/plants/a1b2c3d4/water   # water
curl -X DELETE http://localhost:8000/plants/a1b2c3d4       # delete
curl http://localhost:8000/metrics                         # metrics
```

On Windows PowerShell, use `Invoke-RestMethod` instead of `curl`:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/plants `
  -ContentType "application/json" `
  -Body '{"name":"Cactus","species":"Opuntia","water_every_seconds":20}'
```

### Demo scenario

1. Start the stack with `docker compose up --build` and open the Grafana dashboard.
2. Create a plant with `water_every_seconds: 20`.
3. Do not water it. After 20 s it becomes `thirsty`, after 40 s it is `dead`, and the **Plants dead** panel goes to 1.

## Observability

**Metrics** (`/metrics`, Prometheus format)

| Metric | Type | Description |
|---|---|---|
| `http_requests_total` | Counter | Requests by method, path and status |
| `http_request_duration_seconds` | Histogram | Request latency by path |
| `plants_alive` | Gauge | Plants not dead |
| `plants_thirsty` | Gauge | Plants that need water now |
| `plants_died_total` | Counter | Plants dead from thirst |
| `plants_watered_total` | Counter | Number of waterings |

The Grafana dashboard has six panels: requests per second, p95 latency, plants alive, plants thirsty, plants dead and waterings per minute. It is provisioned from files, so no manual setup is needed.

**Logs.** One structured JSON line per request on stdout, with timestamp, level, method, path, status, duration and `trace_id`. Errors and plant deaths are logged too.

```json
{"ts": "2026-12-19 17:20:01,123", "level": "INFO", "msg": "request", "method": "POST", "path": "/plants", "status": 201, "duration_ms": 1.8, "trace_id": "5b8efff798038103d269b633813fc60c"}
```

**Tracing.** OpenTelemetry instruments FastAPI and prints spans to the console. The `trace_id` in the logs matches the spans, so a log line can be linked to its trace.

## Security

| Check | Tool | Where | Result |
|---|---|---|---|
| SAST | [Bandit](https://bandit.readthedocs.io) | `sast` job | No issues identified |
| DAST | [OWASP ZAP](https://www.zaproxy.org) baseline | `dast` job | 0 high, 0 medium alerts |

Both reports are uploaded as workflow artifacts. The Docker image runs as a **non-root user** and uses a multi-stage build to keep the runtime image minimal.

## CI/CD pipeline

Defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml). It runs on every pull request and every push to `main`.

```
test ──┐
       ├──> build-push ──> dast ──> deploy
sast ──┘
```

| Job | What it does |
|---|---|
| `test` | Installs dependencies and runs `pytest` |
| `sast` | Runs Bandit and uploads the report |
| `build-push` | Builds the image and pushes it to Docker Hub (`main` only) |
| `dast` | Starts the published image and scans it with ZAP |
| `deploy` | Creates a kind cluster, applies `k8s/` and runs a smoke test on `/health` |

**Required repository secrets:** `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`.

## Kubernetes deployment

The manifests in [`k8s/`](k8s/) define a Deployment (2 replicas, readiness and liveness probes on `/health`, CPU and memory requests and limits) and a NodePort Service (`8000:30080`).

```bash
kind create cluster
docker build -t plantcare-api:local .
kind load docker-image plantcare-api:local
sed 's|image: .*plantcare-api:latest|image: plantcare-api:local|' k8s/deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/service.yaml
kubectl get pods,svc
kubectl port-forward svc/plantcare-api 8000:8000
```

On Windows PowerShell, replace the `sed` line with:

```powershell
(Get-Content k8s/deployment.yaml) -replace 'image: .*plantcare-api:latest','image: plantcare-api:local' | kubectl apply -f -
```

Clean up with `kind delete cluster`.

## Project structure

```
.
├── app/
│   └── main.py              # FastAPI app: endpoints, metrics, logs, tracing
├── tests/
│   └── test_main.py         # pytest tests
├── k8s/
│   ├── deployment.yaml
│   └── service.yaml
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/             # provisioned datasource and dashboard
├── .github/workflows/ci.yml # CI/CD pipeline
├── Dockerfile               # multi-stage, non-root
├── docker-compose.yml       # API + Prometheus + Grafana
├── requirements.txt
└── requirements-dev.txt
```

## Roadmap

- Add the `X-Content-Type-Options` and `Cross-Origin-Resource-Policy` response headers (reported by ZAP as low alerts).
- Replace in-memory storage with a database.
- Export traces to Jaeger instead of the console.
- Deploy to a cloud Kubernetes service.

## Author

Warda Guesmi, DevOps course project, December 2026.
