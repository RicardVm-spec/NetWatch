"""Puente WebSocket <-> SSH para la terminal CLI del navegador (xterm.js).
Las credenciales llegan solo en el primer mensaje, se usan para esa sesión y no se guardan ni se registran."""
import asyncio, json, logging, time
from urllib.parse import urlparse
import asyncssh
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from . import db

log = logging.getLogger("cli")
router = APIRouter()

def _legacy_algs():
    """Ofrece también algoritmos antiguos (al final de la lista) para que conecte con IOS viejos."""
    try:
        from asyncssh import kex, encryption, mac, public_key
        dec = lambda L: [a.decode() for a in L]
        return dict(kex_algs=[a for a in dec(kex.get_kex_algs()) if not a.startswith("gss-")],
                    encryption_algs=dec(encryption.get_encryption_algs()),
                    mac_algs=dec(mac.get_mac_algs()),
                    server_host_key_algs=dec(public_key.get_public_key_algs()))
    except Exception:
        return {}

async def _err(ws, code, detail=""):
    try:
        await ws.send_text(json.dumps({"error": code, "detail": detail}))
        await ws.close()
    except Exception:
        pass

@router.websocket("/ws/cli/{did}")
async def cli_ws(ws: WebSocket, did: int):
    # Solo la propia interfaz de NetWatch puede abrir sesiones (evita que otra página web lo use)
    origin = ws.headers.get("origin")
    h = (ws.headers.get("host") or "").lower()
    hostname = h.split("]")[0] + "]" if h.startswith("[") else h.split(":")[0]
    if hostname not in ("127.0.0.1", "localhost", "[::1]") or (origin and urlparse(origin).netloc != ws.headers.get("host")):
        await ws.close(code=1008)
        return
    await ws.accept()
    dev = db.q("SELECT host FROM devices WHERE id=?", (did,))
    if not dev:
        return await _err(ws, "conn", "dispositivo no registrado")
    try:
        init = json.loads(await asyncio.wait_for(ws.receive_text(), 30))
        port = int(init.get("port") or 22)
        cols = max(20, min(int(init.get("cols") or 80), 500))
        rows = max(5, min(int(init.get("rows") or 24), 200))
        user, password = str(init["user"]), str(init["password"])
    except Exception:
        return await _err(ws, "conn", "solicitud inválida")

    host = dev[0]["host"]
    algs = _legacy_algs()
    conn = proc = None
    try:
        # Huella del equipo: se fija la primera vez y, si cambia, se bloquea ANTES de enviar la contraseña
        # Mismas opciones (incluidos cifrados CBC y HMAC-SHA1) que la conexión real: los IOS antiguos
        # solo ofrecen esos algoritmos y sin ellos fallaría ya en este primer paso.
        key = await asyncio.wait_for(asyncssh.get_server_host_key(
            host, port=port, options=asyncssh.SSHClientConnectionOptions(**algs),
            kex_algs=algs.get("kex_algs", ()), server_host_key_algs=algs.get("server_host_key_algs", ())), 15)
        if key is None:
            return await _err(ws, "conn", "el equipo no presentó clave SSH")
        fp = key.get_fingerprint("sha256")
        saved = db.q("SELECT fingerprint FROM ssh_hostkeys WHERE device_id=?", (did,))
        if saved and saved[0]["fingerprint"] != fp:
            db.audit("cli_hostkey_changed", host)
            return await _err(ws, "hostkey", fp)
        if not saved:
            db.run("INSERT OR REPLACE INTO ssh_hostkeys VALUES(?,?,?)", (did, fp, int(time.time())))
            await ws.send_text(json.dumps({"info": "hostkey_new", "fingerprint": fp}))
        conn = await asyncio.wait_for(asyncssh.connect(
            host, port=port, username=user, password=password, known_hosts=([key], [], []),
            client_keys=None, agent_path=None, **algs), 20)
        proc = await conn.create_process(term_type="xterm-256color", term_size=(cols, rows), encoding=None)
    except asyncssh.PermissionDenied:
        db.audit("cli_auth_fail", f"{host} usuario={user}")
        return await _err(ws, "auth")
    except Exception as e:
        return await _err(ws, "conn", str(e) or e.__class__.__name__)
    db.audit("cli_open", f"{host} usuario={user}")

    async def remote_to_browser():
        while True:
            data = await proc.stdout.read(4096)
            if not data:
                break
            await ws.send_bytes(data)
        await ws.send_text(json.dumps({"closed": True}))

    pump = asyncio.create_task(remote_to_browser())
    try:
        while not pump.done():
            recv = asyncio.create_task(ws.receive_text())
            done, _ = await asyncio.wait({recv, pump}, return_when=asyncio.FIRST_COMPLETED)
            if recv not in done:
                recv.cancel()
                break
            msg = json.loads(recv.result())
            if msg.get("t") == "in":
                proc.stdin.write(str(msg["d"]).encode("utf-8"))
            elif msg.get("t") == "resize":
                proc.change_terminal_size(max(20, min(int(msg["c"]), 500)), max(5, min(int(msg["r"]), 200)))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.info("sesión CLI terminada: %s", e)
    finally:
        db.audit("cli_close", host)
        pump.cancel()
        try:
            proc.close(); conn.close()
        except Exception:
            pass
        try:
            await ws.close()
        except Exception:
            pass
