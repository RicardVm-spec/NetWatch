"""Lanzador de NetWatch: arranca el servidor local y abre el navegador."""
import os, sys, socket, threading, time, webbrowser, logging, urllib.request

HOST = "127.0.0.1"

def _setup_output():
    # Compilado sin consola: no hay stdout/stderr; se escribe un registro en %APPDATA%\NetWatch\netwatch.log
    if getattr(sys, "frozen", False):
        base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NetWatch")
        os.makedirs(base, exist_ok=True)
        logging.basicConfig(filename=os.path.join(base, "netwatch.log"), level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        if sys.stdout is None: sys.stdout = open(os.devnull, "w")
        if sys.stderr is None: sys.stderr = open(os.devnull, "w")

def running_instance(start=8000):
    """Si ya hay un NetWatch corriendo, devuelve su puerto para no abrir otro."""
    for p in range(start, start + 20):
        try:
            with urllib.request.urlopen(f"http://{HOST}:{p}/api/ping", timeout=0.6) as r:
                if b'"netwatch"' in r.read():
                    return p
        except Exception:
            pass
    return None

def free_port(start=8000):
    for p in range(start, start + 20):
        with socket.socket() as s:
            if s.connect_ex((HOST, p)) != 0:
                return p
    return start

if __name__ == "__main__":
    _setup_output()
    found = running_instance()
    if found:  # ya estaba abierto: solo abre el navegador
        webbrowser.open(f"http://{HOST}:{found}")
        sys.exit(0)
    import uvicorn
    from app.main import app
    port = free_port()
    url = f"http://{HOST}:{port}"
    threading.Thread(target=lambda: (time.sleep(2), webbrowser.open(url)), daemon=True).start()
    print(f"NetWatch corriendo en {url}\nPara detenerlo usa Opciones > Apagar herramienta, o cierra esta ventana.")
    uvicorn.run(app, host=HOST, port=port, log_config=None)
