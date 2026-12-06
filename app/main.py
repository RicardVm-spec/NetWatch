import asyncio, time, os, sys, threading
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel
from . import db, poller, cli, status, report

@asynccontextmanager
async def lifespan(app):
    db.init()
    task = asyncio.create_task(poller.run_forever())
    yield
    task.cancel()

# Sin /docs ni /openapi.json: no hace falta exponer el esquema de la API
app = FastAPI(title="NetWatch", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(cli.router)
STATIC = os.path.join(getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(__file__), "..")), "static")

# ---------------- Seguridad (uso local en una sola PC) ----------------
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; "
       "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")

def host_only(h):
    h = (h or "").strip().lower()
    return h.split("]")[0] + "]" if h.startswith("[") else h.split(":")[0]

@app.middleware("http")
async def guard(request: Request, call_next):
    # 1) Solo se atiende con nombre de host local: bloquea DNS rebinding
    if host_only(request.headers.get("host")) not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Host no permitido"}, status_code=403)
    # 2) Las acciones que modifican algo deben venir de la propia página de NetWatch: bloquea CSRF
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-store"
    return resp

class DeviceIn(BaseModel):
    name: str = ""
    host: str
    port: int = 161
    community: str = "public"
    interval: int = 30

class TriggerIn(BaseModel):
    name: str
    key_pattern: str
    op: str
    threshold: float
    duration: int = 0
    severity: str = "warning"

class ReportIn(BaseModel):
    lang: str = "es"
    positions: dict | None = None

@app.get("/api/ping")
def ping():
    return {"app": "netwatch"}

@app.get("/api/devices")
def devices():
    return status.device_list()

@app.post("/api/devices")
def add_device(d: DeviceIn):
    did = db.run("INSERT INTO devices(name,host,port,community,interval) VALUES(?,?,?,?,?)",
                 (d.name, d.host, d.port, d.community, max(5, d.interval)))
    db.audit("device_add", d.host)
    return {"id": did}

@app.delete("/api/devices/{did}")
def del_device(did: int):
    host = db.q("SELECT host FROM devices WHERE id=?", (did,))
    for t in ("metrics", "interfaces", "problems", "ip_addresses", "neighbors", "if_seen", "ssh_hostkeys"):
        db.run(f"DELETE FROM {t} WHERE device_id=?", (did,))
    db.run("DELETE FROM devices WHERE id=?", (did,))
    db.audit("device_delete", host[0]["host"] if host else str(did))
    return {"ok": True}

@app.delete("/api/devices/{did}/hostkey")
def forget_hostkey(did: int):
    db.run("DELETE FROM ssh_hostkeys WHERE device_id=?", (did,))
    db.audit("hostkey_reset", str(did))
    return {"ok": True}

@app.get("/api/devices/{did}/interfaces")
def interfaces(did: int):
    rows = db.q("SELECT idx,descr FROM interfaces WHERE device_id=? ORDER BY idx", (did,))
    ips = db.q("SELECT idx,ip,prefix FROM ip_addresses WHERE device_id=? ORDER BY ip", (did,))
    for r in rows:
        r["ips"] = [f"{x['ip']}/{x['prefix']}" if x["prefix"] is not None else x["ip"] for x in ips if x["idx"] == r["idx"]]
        def last(key):
            x = db.q("SELECT value FROM metrics WHERE device_id=? AND key=? ORDER BY ts DESC LIMIT 1", (did, key.format(r["idx"])))
            return x[0]["value"] if x else None
        r["up"] = last("if.status[{}]")
        r["in_bps"], r["out_bps"] = last("if.in_bps[{}]"), last("if.out_bps[{}]")
    return rows

@app.get("/api/devices/{did}/metrics")
def metrics(did: int, key: str, minutes: int = 60):
    return db.q("SELECT ts,value FROM metrics WHERE device_id=? AND key=? AND ts>=? ORDER BY ts",
                (did, key, int(time.time()) - minutes * 60))

@app.get("/api/topology")
def topology():
    return status.topology()

@app.get("/api/report/summary")
def report_summary():
    return status.summary()["totals"]

@app.post("/api/report")
def make_report(r: ReportIn):
    pdf = report.build_pdf(r.lang if r.lang in ("es", "en") else "es", r.positions)
    db.audit("report", r.lang)
    name = time.strftime("NetWatch_%Y-%m-%d_%H%M.pdf")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})

@app.post("/api/shutdown")
def shutdown(request: Request):
    # El encabezado personalizado evita que otra página web apague la herramienta sin que lo pidas
    if request.headers.get("x-netwatch") != "1":
        raise HTTPException(403, "No autorizado")
    db.audit("shutdown")
    threading.Timer(0.6, lambda: os._exit(0)).start()
    return {"ok": True}

@app.get("/api/problems")
def problems(active: bool = True):
    where = "WHERE p.resolved IS NULL AND p.dismissed=0" if active else ""
    return db.q(f"""SELECT p.*, t.name trigger, t.severity, d.name device, d.host
                    FROM problems p JOIN triggers t ON t.id=p.trigger_id
                    JOIN devices d ON d.id=p.device_id {where} ORDER BY p.started DESC LIMIT 200""")

@app.post("/api/problems/{pid}/dismiss")
def dismiss_problem(pid: int):
    db.run("UPDATE problems SET dismissed=1 WHERE id=?", (pid,))
    return {"ok": True}

@app.post("/api/problems/dismiss-all")
def dismiss_all(device_id: int | None = None):
    if device_id is None:
        db.run("UPDATE problems SET dismissed=1 WHERE resolved IS NULL")
    else:
        db.run("UPDATE problems SET dismissed=1 WHERE resolved IS NULL AND device_id=?", (device_id,))
    return {"ok": True}

@app.get("/api/triggers")
def triggers():
    return db.q("SELECT * FROM triggers")

@app.post("/api/triggers")
def add_trigger(t: TriggerIn):
    if t.op not in ("<", ">", "<=", ">=", "==", "!="):
        raise HTTPException(400, "Operador inválido")
    return {"id": db.run("INSERT INTO triggers(name,key_pattern,op,threshold,duration,severity) VALUES(?,?,?,?,?,?)",
                         (t.name, t.key_pattern, t.op, t.threshold, t.duration, t.severity))}

@app.delete("/api/triggers/{tid}")
def del_trigger(tid: int):
    db.run("DELETE FROM triggers WHERE id=?", (tid,))
    return {"ok": True}

app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))
