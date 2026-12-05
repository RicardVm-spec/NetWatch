import re, operator
from . import db

def match(pattern, keys):
    rx = re.compile("^" + re.escape(pattern).replace(r"\*", ".*") + "$")
    return [k for k in keys if rx.match(k)]

OPS = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge,
       "==": operator.eq, "!=": operator.ne}

def evaluate(device_id, now):
    keys = [r["key"] for r in db.q("SELECT DISTINCT key FROM metrics WHERE device_id=? AND ts>=?",
                                   (device_id, now - 86400))]
    r = db.q("SELECT value FROM metrics WHERE device_id=? AND key='reachable' ORDER BY ts DESC LIMIT 1", (device_id,))
    unreachable = bool(r) and r[0]["value"] == 0
    triggers = db.q("SELECT * FROM triggers WHERE enabled=1")
    for t in triggers:
        for key in match(t["key_pattern"], keys):
            if key != "reachable" and unreachable:
                continue  # sin datos frescos: se mantiene el estado actual
            rows = db.q("SELECT ts,value FROM metrics WHERE device_id=? AND key=? AND ts>=? ORDER BY ts",
                        (device_id, key, now - t["duration"] - 1)) if t["duration"] else \
                   db.q("SELECT ts,value FROM metrics WHERE device_id=? AND key=? ORDER BY ts DESC LIMIT 1",
                        (device_id, key))
            if not rows:
                continue
            span_ok = t["duration"] == 0 or (rows[0]["ts"] <= now - t["duration"] + 5)
            firing = span_ok and all(OPS[t["op"]](x["value"], t["threshold"]) for x in rows)
            open_p = db.q("SELECT id FROM problems WHERE trigger_id=? AND device_id=? AND key=? AND resolved IS NULL",
                          (t["id"], device_id, key))
            if firing and not open_p:
                db.run("INSERT INTO problems(trigger_id,device_id,key,started,value) VALUES(?,?,?,?,?)",
                       (t["id"], device_id, key, now, rows[-1]["value"]))
            elif not firing and open_p:
                db.run("UPDATE problems SET resolved=? WHERE id=?", (now, open_p[0]["id"]))
    # Limpieza automática: cierra problemas que ya no tienen sentido (regla eliminada o cambiada,
    # o la métrica dejó de existir, por ejemplo una interfaz que desapareció).
    by_id = {t["id"]: t for t in triggers}
    for p in db.q("SELECT id,trigger_id,key FROM problems WHERE device_id=? AND resolved IS NULL", (device_id,)):
        t = by_id.get(p["trigger_id"])
        stale = t is None or not match(t["key_pattern"], [p["key"]])
        if not stale and not unreachable and p["key"] not in keys:
            stale = True
        if stale:
            db.run("UPDATE problems SET resolved=? WHERE id=?", (now, p["id"]))
