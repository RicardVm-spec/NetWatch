import sqlite3, threading, time, os, sys

def _default_path():
    if getattr(sys, "frozen", False):  # corriendo como .exe
        base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NetWatch")
        os.makedirs(base, exist_ok=True)
        return os.path.join(base, "netwatch.db")
    return "netwatch.db"

DB_PATH = os.environ.get("NETWATCH_DB") or _default_path()
_lock = threading.Lock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, name TEXT, host TEXT NOT NULL, port INTEGER DEFAULT 161,
  community TEXT DEFAULT 'public', interval INTEGER DEFAULT 30, enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS interfaces(
  device_id INTEGER, idx INTEGER, descr TEXT, PRIMARY KEY(device_id, idx));
CREATE TABLE IF NOT EXISTS ip_addresses(
  device_id INTEGER, idx INTEGER, ip TEXT, prefix INTEGER, PRIMARY KEY(device_id, ip));
CREATE TABLE IF NOT EXISTS neighbors(
  device_id INTEGER, local_idx INTEGER, remote_name TEXT, remote_port TEXT,
  remote_ip TEXT, platform TEXT, PRIMARY KEY(device_id, local_idx, remote_name, remote_port));
CREATE TABLE IF NOT EXISTS if_seen(device_id INTEGER, idx INTEGER, last_up INTEGER, PRIMARY KEY(device_id, idx));
CREATE TABLE IF NOT EXISTS ssh_hostkeys(device_id INTEGER PRIMARY KEY, fingerprint TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS audit(ts INTEGER, event TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS metrics(ts INTEGER, device_id INTEGER, key TEXT, value REAL);
CREATE INDEX IF NOT EXISTS ix_metrics ON metrics(device_id, key, ts);
CREATE TABLE IF NOT EXISTS triggers(
  id INTEGER PRIMARY KEY, name TEXT, key_pattern TEXT, op TEXT, threshold REAL,
  duration INTEGER DEFAULT 0, severity TEXT DEFAULT 'warning', enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS problems(
  id INTEGER PRIMARY KEY, trigger_id INTEGER, device_id INTEGER, key TEXT,
  started INTEGER, resolved INTEGER, value REAL, dismissed INTEGER DEFAULT 0);
"""

def init():
    with _lock:
        _conn.executescript(SCHEMA)
        cols = [r["name"] for r in _conn.execute("PRAGMA table_info(problems)")]
        if "dismissed" not in cols:  # base creada con una versión anterior
            _conn.execute("ALTER TABLE problems ADD COLUMN dismissed INTEGER DEFAULT 0")
        if _conn.execute("SELECT COUNT(*) FROM triggers").fetchone()[0] == 0:
            _conn.executemany(
                "INSERT INTO triggers(name,key_pattern,op,threshold,duration,severity) VALUES(?,?,?,?,?,?)",
                [("Dispositivo inalcanzable", "reachable", "<", 1, 0, "critical"),
                 ("Interfaz caída", "if.fault[*]", ">", 0, 0, "warning"),
                 ("Tráfico de entrada alto (>80 Mbps por 5 min)", "if.in_bps[*]", ">", 80e6, 300, "warning")])
        # bases creadas con versiones anteriores: la regla de interfaz caída ahora usa if.fault
        _conn.execute("UPDATE triggers SET key_pattern='if.fault[*]', op='>', threshold=0 WHERE key_pattern='if.status[*]'")
        _conn.commit()

def audit(event, detail=""):
    run("INSERT INTO audit VALUES(?,?,?)", (int(time.time()), event, detail))

def q(sql, args=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]

def run(sql, args=()):
    with _lock:
        cur = _conn.execute(sql, args)
        _conn.commit()
        return cur.lastrowid

def many(sql, rows):
    with _lock:
        _conn.executemany(sql, rows)
        _conn.commit()

def save_metrics(device_id, items, ts=None):
    ts = ts or int(time.time())
    many("INSERT INTO metrics VALUES(?,?,?,?)", [(ts, device_id, k, v) for k, v in items])
