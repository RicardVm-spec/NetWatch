"""Estado de salud de dispositivos, topología y resumen general (lo usan la API y el reporte)."""
import time
from . import db

HEALTH = {"up": "green", "down": "red", "never": "gray", "unknown": "gray"}

def device_list():
    out = db.q("SELECT id,name,host,port,interval,enabled FROM devices ORDER BY name, host")  # sin comunidad SNMP
    for d in out:
        last = db.q("SELECT value,ts FROM metrics WHERE device_id=? AND key='reachable' ORDER BY ts DESC LIMIT 1", (d["id"],))
        up = db.q("SELECT value FROM metrics WHERE device_id=? AND key='uptime' ORDER BY ts DESC LIMIT 1", (d["id"],))
        ever = bool(db.q("SELECT 1 FROM metrics WHERE device_id=? AND key='reachable' AND value=1 LIMIT 1", (d["id"],)))
        d["status"] = "unknown" if not last else ("up" if last[0]["value"] == 1 else ("down" if ever else "never"))
        d["last_seen"] = last[0]["ts"] if last else None
        d["uptime"] = up[0]["value"] if up else None
        d["problems"] = db.q("SELECT COUNT(*) c FROM problems WHERE device_id=? AND resolved IS NULL AND dismissed=0", (d["id"],))[0]["c"]
        # verde: conectado · amarillo: conectado con problemas sin descartar · rojo: tenía conexión y la perdió · gris: sin datos
        d["health"] = "yellow" if d["status"] == "up" and d["problems"] else HEALTH[d["status"]]
    return out

_ABBR = [("tengigabitethernet", "te"), ("gigabitethernet", "gi"), ("fastethernet", "fa"), ("port-channel", "po"), ("ethernet", "eth")]
def _norm_port(p):
    p = (p or "").lower().replace(" ", "")
    for long, short in _ABBR:
        if p.startswith(long):
            return short + p[len(long):]
    return p

def topology():
    devs = device_list()
    nodes = {f"d{d['id']}": {"id": f"d{d['id']}", "label": d["name"] or d["host"], "ip": d["host"], "status": d["status"],
                             "health": d["health"], "device_id": d["id"], "monitored": True} for d in devs}
    by_name = {}
    for d in devs:
        for n in {(d["name"] or "").lower(), (d["name"] or "").lower().split(".")[0]}:
            if n: by_name[n] = f"d{d['id']}"
    by_ip = {d["host"]: f"d{d['id']}" for d in devs}
    for r in db.q("SELECT device_id, ip FROM ip_addresses"):
        by_ip.setdefault(r["ip"], f"d{r['device_id']}")
    ifname = {(r["device_id"], r["idx"]): r["descr"] for r in db.q("SELECT * FROM interfaces")}
    links = {}
    for nb in db.q("SELECT * FROM neighbors"):
        a = f"d{nb['device_id']}"
        a_port = ifname.get((nb["device_id"], nb["local_idx"]), f"if{nb['local_idx']}")
        rn = (nb["remote_name"] or "").lower()
        b = by_name.get(rn) or by_name.get(rn.split(".")[0]) or by_ip.get(nb["remote_ip"])
        if not b:
            b = "x:" + rn
            nodes.setdefault(b, {"id": b, "label": nb["remote_name"], "ip": nb["remote_ip"], "platform": nb["platform"],
                                 "status": "unknown", "health": "gray", "monitored": False})
        if a == b:
            continue
        key = tuple(sorted([(a, _norm_port(a_port)), (b, _norm_port(nb["remote_port"]))]))
        links.setdefault(key, {"a": a, "a_port": a_port, "b": b, "b_port": nb["remote_port"]})
    return {"nodes": list(nodes.values()), "links": list(links.values())}

def summary():
    devs = device_list()
    tot = dict(devices=len(devs), connected=0, with_problems=0, lost=0, never=0, interfaces=0,
               up_up=0, up_down=0, admin_down=0, no_data=0)
    rows = []
    for d in devs:
        idxs = [r["idx"] for r in db.q("SELECT idx FROM interfaces WHERE device_id=?", (d["id"],))]
        c = dict(total=len(idxs), up_up=0, up_down=0, admin_down=0, no_data=0)
        if d["status"] == "up":
            ts = db.q("SELECT MAX(ts) m FROM metrics WHERE device_id=? AND key='reachable'", (d["id"],))[0]["m"]
            vals = {r["key"]: r["value"] for r in db.q("SELECT key,value FROM metrics WHERE device_id=? AND ts=?", (d["id"], ts))}
            for i in idxs:
                oper, adm = vals.get(f"if.status[{i}]"), vals.get(f"if.admin[{i}]")
                if oper is None:
                    c["no_data"] += 1
                elif adm is not None and adm == 0:
                    c["admin_down"] += 1
                elif oper == 1:
                    c["up_up"] += 1
                else:
                    c["up_down"] += 1
        else:
            c["no_data"] = len(idxs)
        d.update(c); rows.append(d)
        tot["interfaces"] += c["total"]
        for k in ("up_up", "up_down", "admin_down", "no_data"):
            tot[k] += c[k]
        if d["status"] == "up":
            tot["connected"] += 1
            tot["with_problems"] += 1 if d["problems"] else 0
        elif d["status"] == "down":
            tot["lost"] += 1
        else:
            tot["never"] += 1
    tot["percent"] = round(100 * tot["up_up"] / tot["interfaces"], 1) if tot["interfaces"] else None
    tot["active_problems"] = db.q("SELECT COUNT(*) c FROM problems WHERE resolved IS NULL AND dismissed=0")[0]["c"]
    for r in rows:
        r["percent"] = round(100 * r["up_up"] / r["total"], 1) if r["total"] else None
    return {"totals": tot, "devices": rows, "generated": int(time.time())}
