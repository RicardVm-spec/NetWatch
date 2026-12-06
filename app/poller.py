import asyncio, time, logging
from pysnmp.hlapi.v3arch.asyncio import (
    SnmpEngine, CommunityData, UdpTransportTarget, ContextData,
    ObjectType, ObjectIdentity, get_cmd, walk_cmd)
from . import db, alerts

log = logging.getLogger("poller")
OID_UPTIME, OID_NAME = "1.3.6.1.2.1.1.3.0", "1.3.6.1.2.1.1.5.0"
OID_DESCR, OID_STATUS = "1.3.6.1.2.1.2.2.1.2", "1.3.6.1.2.1.2.2.1.8"
OID_ADMIN = "1.3.6.1.2.1.2.2.1.7"
OID_IP_IF, OID_IP_MASK = "1.3.6.1.2.1.4.20.1.2", "1.3.6.1.2.1.4.20.1.3"
OID_CDP = "1.3.6.1.4.1.9.9.23.1.2.1.1"  # CISCO-CDP-MIB::cdpCacheEntry
OID_HC_IN, OID_HC_OUT = "1.3.6.1.2.1.31.1.1.1.6", "1.3.6.1.2.1.31.1.1.1.10"
WRAP = 2 ** 64
_prev = {}  # (device_id, key) -> (ts, counter)

async def snmp_get(engine, auth, target, *oids):
    err, status, _, binds = await get_cmd(engine, auth, target, ContextData(),
                                          *[ObjectType(ObjectIdentity(o)) for o in oids])
    if err or status:
        raise RuntimeError(str(err or status.prettyPrint()))
    return [(str(n), v) for n, v in binds]

async def snmp_walk(engine, auth, target, oid):
    out = {}
    async for err, status, _, binds in walk_cmd(engine, auth, target, ContextData(),
                                                ObjectType(ObjectIdentity(oid)),
                                                lexicographicMode=False):
        if err or status:
            raise RuntimeError(str(err or status.prettyPrint()))
        for n, v in binds:
            out[int(str(n).rsplit(".", 1)[1])] = v
    return out

async def snmp_walk_ip(engine, auth, target, oid):
    """Como snmp_walk, pero la clave es la dirección IP (los 4 últimos números del OID)."""
    out = {}
    async for err, status, _, binds in walk_cmd(engine, auth, target, ContextData(),
                                                ObjectType(ObjectIdentity(oid)),
                                                lexicographicMode=False):
        if err or status:
            raise RuntimeError(str(err or status.prettyPrint()))
        for n, v in binds:
            out[".".join(str(n).split(".")[-4:])] = v
    return out

async def snmp_walk_suffix(engine, auth, target, oid):
    """Devuelve {sufijo_del_OID: valor}. En cdpCacheTable el sufijo es ifIndex.númeroDeVecino."""
    out = {}
    async for err, status, _, binds in walk_cmd(engine, auth, target, ContextData(),
                                                ObjectType(ObjectIdentity(oid)),
                                                lexicographicMode=False):
        if err or status:
            raise RuntimeError(str(err or status.prettyPrint()))
        for n, v in binds:
            name = str(n).lstrip(".")
            if name.startswith(oid + "."):
                out[name[len(oid) + 1:]] = v
    return out

def _txt(v):
    try:
        return v.asOctets().decode("utf-8", "replace").strip("\x00 ").strip()
    except Exception:
        return str(v.prettyPrint() if hasattr(v, "prettyPrint") else v).strip()

def _ipv4(v):
    try:
        raw = v.asOctets()
        return ".".join(str(b) for b in raw) if len(raw) == 4 else ""
    except Exception:
        return ""

async def poll_cdp(engine, auth, target, device_id):
    ids = await snmp_walk_suffix(engine, auth, target, OID_CDP + ".6")   # Device ID
    ports = await snmp_walk_suffix(engine, auth, target, OID_CDP + ".7")  # puerto remoto
    plats = await snmp_walk_suffix(engine, auth, target, OID_CDP + ".8")  # plataforma
    addrs = await snmp_walk_suffix(engine, auth, target, OID_CDP + ".4")  # IP del vecino
    rows = []
    for suf, name in ids.items():
        try:
            idx = int(suf.split(".")[0])
        except ValueError:
            continue
        rows.append((device_id, idx, _txt(name), _txt(ports[suf]) if suf in ports else "",
                     _ipv4(addrs[suf]) if suf in addrs else "", _txt(plats[suf]) if suf in plats else ""))
    db.run("DELETE FROM neighbors WHERE device_id=?", (device_id,))
    db.many("INSERT OR REPLACE INTO neighbors VALUES(?,?,?,?,?,?)", rows)

def _prefix(mask):
    try:
        return sum(bin(int(x)).count("1") for x in str(mask).split("."))
    except Exception:
        return None

def _mask_text(v):
    # pysnmp puede devolver la máscara como texto "255.255.255.0" o como bytes
    try:
        raw = v.asOctets()
        return ".".join(str(b) for b in raw) if len(raw) == 4 else str(v.prettyPrint())
    except Exception:
        return str(v.prettyPrint()) if hasattr(v, "prettyPrint") else str(v)

def _rate(dev_id, key, now, counter):
    old = _prev.get((dev_id, key))
    _prev[(dev_id, key)] = (now, counter)
    if not old or now <= old[0]:
        return None
    delta = (counter - old[1]) % WRAP
    return delta * 8 / (now - old[0])

async def poll_device(engine, d):
    now = int(time.time())
    items = []
    try:
        auth = CommunityData(d["community"], mpModel=1)
        target = await UdpTransportTarget.create((d["host"], d["port"]), timeout=3, retries=1)
        sysvals = await snmp_get(engine, auth, target, OID_UPTIME, OID_NAME)
        uptime = int(sysvals[0][1]) / 100
        if not d["name"]:
            db.run("UPDATE devices SET name=? WHERE id=?", (str(sysvals[1][1]), d["id"]))
        descr = await snmp_walk(engine, auth, target, OID_DESCR)
        status = await snmp_walk(engine, auth, target, OID_STATUS)
        admin = await snmp_walk(engine, auth, target, OID_ADMIN)
        hc_in = await snmp_walk(engine, auth, target, OID_HC_IN)
        hc_out = await snmp_walk(engine, auth, target, OID_HC_OUT)
        db.many("INSERT OR REPLACE INTO interfaces VALUES(?,?,?)",
                [(d["id"], i, str(n)) for i, n in descr.items()])
        try:  # direcciones IP por interfaz; si falla, no marca el equipo como caído
            ip_if = await snmp_walk_ip(engine, auth, target, OID_IP_IF)
            ip_mask = await snmp_walk_ip(engine, auth, target, OID_IP_MASK)
            rows = [(d["id"], int(i), ip, _prefix(_mask_text(ip_mask[ip])) if ip in ip_mask else None)
                    for ip, i in ip_if.items()]
            db.run("DELETE FROM ip_addresses WHERE device_id=?", (d["id"],))
            db.many("INSERT OR REPLACE INTO ip_addresses VALUES(?,?,?,?)", rows)
        except Exception as e:
            log.info("%s: sin tabla de IP (%s)", d["host"], e)
        try:  # vecinos CDP (solo equipos Cisco); un fallo aquí no marca el equipo como caído
            await poll_cdp(engine, auth, target, d["id"])
        except Exception as e:
            log.info("%s: sin datos CDP (%s)", d["host"], e)
        items += [("reachable", 1), ("uptime", uptime)]
        # 'fault' = interfaz habilitada que estuvo activa alguna vez y ahora está caída
        seen = {r["idx"] for r in db.q("SELECT idx FROM if_seen WHERE device_id=?", (d["id"],))}
        newly_up = []
        for i, st in status.items():
            oper_up = int(st) == 1
            admin_up = int(admin[i]) == 1 if i in admin else True
            items.append((f"if.status[{i}]", 1 if oper_up else 0))
            items.append((f"if.admin[{i}]", 1 if admin_up else 0))
            items.append((f"if.fault[{i}]", 1 if (admin_up and not oper_up and i in seen) else 0))
            if oper_up:
                newly_up.append((d["id"], i, now))
        if newly_up:
            db.many("INSERT OR REPLACE INTO if_seen VALUES(?,?,?)", newly_up)
        for i, c in hc_in.items():
            r = _rate(d["id"], f"in{i}", now, int(c))
            if r is not None: items.append((f"if.in_bps[{i}]", r))
        for i, c in hc_out.items():
            r = _rate(d["id"], f"out{i}", now, int(c))
            if r is not None: items.append((f"if.out_bps[{i}]", r))
    except Exception as e:
        log.warning("poll %s falló: %s", d["host"], e)
        items = [("reachable", 0)]
    db.save_metrics(d["id"], items, now)
    alerts.evaluate(d["id"], now)

async def run_forever():
    engine = SnmpEngine()
    next_run = {}
    while True:
        now = time.time()
        due = [d for d in db.q("SELECT * FROM devices WHERE enabled=1")
               if next_run.get(d["id"], 0) <= now]
        for d in due:
            next_run[d["id"]] = now + d["interval"]
        if due:
            await asyncio.gather(*[poll_device(engine, d) for d in due])
        await asyncio.sleep(1)
