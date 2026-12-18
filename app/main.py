"""Plant Care API: enregistre tes plantes, arrose-les, sinon elles meurent."""
import json
import logging
import time
import uuid
from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"ts": self.formatTime(record), "level": record.levelname, "msg": record.getMessage()}
        data.update(getattr(record, "fields", {}))
        if record.exc_info:
            data["error"] = self.formatException(record.exc_info)
        return json.dumps(data)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
log = logging.getLogger("plantcare")
log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)

REQS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency", ["path"])
DEATHS = Counter("plants_died_total", "Plants dead from thirst")
WATERINGS = Counter("plants_watered_total", "Number of waterings")
ALIVE = Gauge("plants_alive", "Living plants")
THIRSTY = Gauge("plants_thirsty", "Plants needing water now")

app = FastAPI(title="Plant Care API")
FastAPIInstrumentor.instrument_app(app, excluded_urls="metrics,health")
plants = {}


class PlantIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    species: str = "unknown"
    water_every_seconds: int = Field(default=3600, ge=1)


def refresh(p):
    """Etat: ok / thirsty / dead. Une plante meurt si elle n'est pas arrosee sous 2x son intervalle."""
    if p["status"] == "dead":
        return p
    overdue = time.time() - (p["last_watered"] + p["water_every_seconds"])
    if overdue > p["water_every_seconds"]:
        p["status"] = "dead"
        DEATHS.inc()
        log.warning("plant_died", extra={"fields": {"plant_id": p["id"], "name": p["name"]}})
    else:
        p["status"] = "thirsty" if overdue > 0 else "ok"
    return p


def view(p):
    p = refresh(p)
    due = p["last_watered"] + p["water_every_seconds"] - time.time()
    return {**p, "next_watering_in": max(0, round(due))}


def sync_gauges():
    for p in plants.values():
        refresh(p)
    ALIVE.set(sum(p["status"] != "dead" for p in plants.values()))
    THIRSTY.set(sum(p["status"] == "thirsty" for p in plants.values()))


def get_plant(plant_id):
    if plant_id not in plants:
        raise HTTPException(404, "Plant not found")
    return plants[plant_id]


@app.middleware("http")
async def observe(request: Request, call_next):
    start, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    except Exception:
        log.exception("unhandled_error", extra={"fields": {"path": request.url.path}})
        raise
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        elapsed = time.perf_counter() - start
        ctx = trace.get_current_span().get_span_context()
        REQS.labels(request.method, path, status).inc()
        LATENCY.labels(path).observe(elapsed)
        log.info("request", extra={"fields": {
            "method": request.method, "path": request.url.path, "status": status,
            "duration_ms": round(elapsed * 1000, 2), "trace_id": format(ctx.trace_id, "032x")}})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/plants", status_code=201)
def create_plant(body: PlantIn):
    pid = uuid.uuid4().hex[:8]
    plants[pid] = {"id": pid, **body.model_dump(), "last_watered": time.time(), "status": "ok"}
    log.info("plant_created", extra={"fields": {"plant_id": pid, "name": body.name}})
    return view(plants[pid])


@app.get("/plants")
def list_plants():
    return [view(p) for p in plants.values()]


@app.get("/plants/{plant_id}")
def read_plant(plant_id: str):
    return view(get_plant(plant_id))


@app.post("/plants/{plant_id}/water")
def water(plant_id: str):
    p = refresh(get_plant(plant_id))
    if p["status"] == "dead":
        raise HTTPException(409, "Too late, this plant is dead")
    p["last_watered"], p["status"] = time.time(), "ok"
    WATERINGS.inc()
    return view(p)


@app.delete("/plants/{plant_id}", status_code=204)
def delete_plant(plant_id: str):
    get_plant(plant_id)
    del plants[plant_id]


@app.get("/metrics")
def metrics():
    sync_gauges()
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
