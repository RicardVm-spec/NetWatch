# NetWatch

🇬🇧 [Read in English](README.md)

**Monitorea y administra equipos de red Cisco desde el navegador.**
Una herramienta ligera, en la línea de Zabbix o DNA Center, que corre en una sola PC y puede empaquetarse como un `.exe` sin instalar nada más.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Plataforma](https://img.shields.io/badge/plataforma-Windows%20%7C%20Linux-lightgrey)
![Estado](https://img.shields.io/badge/estado-MVP-orange)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

**⬇️ Descarga:** obtén el ejecutable para Windows en la [página de Releases](https://github.com/RicardVm-spec/NetWatch/releases). No necesitas Python.

NetWatch consulta routers y switches por SNMP, muestra su estado en un panel en vivo, dibuja la topología automáticamente con los vecinos CDP, permite abrir la línea de comandos de cada equipo por SSH sin salir de la página y genera reportes en PDF. Nació como un proyecto de aprendizaje y se probó con equipos Cisco IOS reales, incluido un router Cisco 2811 con IOS 12.4.

![NetWatch dashboard] <img width="1917" height="972" alt="Captura de pantalla 2026-12-05 061934" src="https://github.com/user-attachments/assets/5bf007ee-3651-450f-b83f-60db338e4007" />

**Descargar:** obtenga la última compilación de Windows desde [Releases page](https://github.com/RicardVm-spec/NetWatch/releases).

## Características

- **Monitoreo SNMP (v2c):** estado de interfaces, tráfico de entrada y salida con gráfico, tiempo activo y direcciones IP de cada puerto.
- **Semáforo de salud por dispositivo:**
  - 🟢 conectado y sin alertas
  - 🟡 conectado, con alertas sin descartar
  - 🔴 tenía conexión y la perdió
  - ⚪ nunca ha respondido
- **Alertas inteligentes:** reglas con umbral y duración. Se abren y se cierran solas, y se pueden descartar. "Interfaz caída" solo avisa de puertos habilitados que estuvieron activos alguna vez, no de los que nunca tuvieron cable.
- **Topología automática:** mapa interactivo descubierto con CDP, con los puertos de cada enlace. Los vecinos que aún no se monitorean aparecen aparte.
- **CLI en el navegador:** terminal SSH real (xterm.js) junto al mapa. Pide usuario y contraseña en cada sesión y **no los guarda**.
- **Reportes PDF:** lista de dispositivos, porcentaje de interfaces en up/up y diagrama de la topología al momento de generarlo.
- **Interfaz en español e inglés**, modo claro y oscuro, y botón para apagar la herramienta.

## Aspectos técnicos destacados

- **Compatibilidad con equipos antiguos:** los IOS viejos solo ofrecen cifrados CBC y HMAC-SHA1, que las librerías SSH modernas rechazan por defecto. NetWatch los ofrece como último recurso para poder conectar con esos equipos.
- **Confianza en el primer uso para SSH:** la huella de cada equipo se fija en la primera conexión, y si cambia se bloquea la sesión *antes* de enviar la contraseña.
- **Alertas con sentido:** se basan en el historial de estado y no en el estado crudo de la interfaz, lo que elimina el ruido de los puertos sin uso.
- **Topología sin duplicados:** un enlace visto desde ambos extremos se une en uno, y los nombres de puerto como `Gi0/1` y `GigabitEthernet0/1` se normalizan.
- **Aplicación web local reforzada:** verificación de host y origen, política de seguridad de contenido y sin secretos en las respuestas de la API.
- **Distribución en un solo archivo:** empaquetada con PyInstaller en un ejecutable que funciona sin Python.

## Requisitos

- Python 3.10 o superior (solo para ejecutarlo desde el código o compilarlo).
- Equipos Cisco con SNMP v2c habilitado. CDP para el mapa y SSH para la CLI.

## Instalación y ejecución

### Windows

```powershell
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Se abre el navegador en `http://127.0.0.1:8000`.

### Linux

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

En un servidor sin pantalla:

```bash
NETWATCH_DB=$HOME/netwatch.db python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>Dejarlo como servicio systemd</summary>

```ini
[Unit]
Description=NetWatch
After=network-online.target

[Service]
User=TU_USUARIO
WorkingDirectory=/home/TU_USUARIO/netwatch
Environment=NETWATCH_DB=/home/TU_USUARIO/netwatch/netwatch.db
ExecStart=/home/TU_USUARIO/netwatch/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now netwatch
```

</details>

## Generar el ejecutable (Windows)

```powershell
venv\Scripts\activate
.\build.bat
```

El resultado queda en `dist\NetWatch.exe` y se puede compartir sin que el otro usuario tenga Python instalado. Para usar tu propio ícono, reemplaza `icono.ico` antes de compilar.

- El ejecutable se compila sin consola. Se detiene desde **Opciones → Apagar herramienta**.
- Los errores quedan en `%APPDATA%\NetWatch\netwatch.log`. Si no abre, quita `--noconsole` de `build.bat` para ver los mensajes.
- Windows SmartScreen o el antivirus pueden advertir de un "editor desconocido": es normal en ejecutables sin firma digital.

## Preparar los equipos Cisco

```
! SNMP de solo lectura (limita con una ACL a la IP de tu PC)
snmp-server community TU_COMUNIDAD RO

! CDP (para el mapa de topología; suele venir activo)
cdp run

! SSH (para la CLI del navegador)
ip domain-name ejemplo.local
crypto key generate rsa modulus 2048
ip ssh version 2
username admin privilege 15 secret TU_CLAVE
line vty 0 4
 login local
 transport input ssh
```

## Uso

1. **Dashboard → Agregar dispositivo:** IP, comunidad SNMP e intervalo de consulta.
2. Tras el primer sondeo aparecen las interfaces, y desde el segundo, el tráfico.
3. **Topología:** el mapa se arma con los vecinos CDP. Arrastra los equipos para ordenarlos y haz clic en uno monitoreado para abrir su CLI.
4. **Reporte → Generar PDF** descarga el informe.
5. **Opciones:** idioma, tema y apagado.

Los datos se guardan en `%APPDATA%\NetWatch\netwatch.db` (Windows, ejecutable) o en `netwatch.db` junto al programa. Puedes cambiar la ruta con la variable de entorno `NETWATCH_DB`.

## Arquitectura

Todo corre en un solo proceso:

```
Equipos Cisco ──SNMP/CDP──►  poller (asyncio) ──► SQLite ◄── API REST (FastAPI)
      ▲                          │                                 ▲
      └──────SSH◄── puente WebSocket (asyncssh)                    │
                                 alertas                    Navegador (HTML + JS)
```

```
app/
  main.py      API REST, seguridad y arranque
  poller.py    consultas SNMP y descubrimiento CDP
  alerts.py    motor de reglas y cierre automático de alertas
  status.py    salud de dispositivos, topología y resumen
  report.py    generación del PDF
  cli.py       puente WebSocket ⇄ SSH para la terminal
  db.py        esquema SQLite y auditoría
static/        interfaz web (index.html, Chart.js, xterm.js)
run.py         lanzador (servidor local + navegador)
build.bat      compilación a .exe con PyInstaller
```

**Tecnologías:** Python · FastAPI · uvicorn · pysnmp · asyncssh · websockets · SQLite · reportlab · Chart.js · xterm.js · PyInstaller

## API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` / `POST` | `/api/devices` | Listar o agregar dispositivos |
| `DELETE` | `/api/devices/{id}` | Eliminar un dispositivo y su historial |
| `GET` | `/api/devices/{id}/interfaces` | Interfaces con estado, IP y tráfico |
| `GET` | `/api/devices/{id}/metrics?key=&minutes=` | Serie de una métrica |
| `GET` | `/api/topology` | Nodos y enlaces descubiertos |
| `GET` | `/api/problems` | Alertas activas |
| `POST` | `/api/problems/{id}/dismiss` | Descartar una alerta |
| `GET` / `POST` | `/api/triggers` | Reglas de alerta |
| `GET` | `/api/report/summary` | Resumen de salud |
| `POST` | `/api/report` | Genera el PDF |
| `WS` | `/ws/cli/{id}` | Sesión de terminal SSH |

## Seguridad

NetWatch está pensado para **uso personal en una sola PC**:

- Solo escucha en `127.0.0.1` y rechaza peticiones con un host u origen que no sea el propio (protección contra CSRF y DNS rebinding).
- SNMP es de solo lectura: nunca modifica los equipos. Solo la CLI puede hacerlo, con tus credenciales.
- Las credenciales SSH se piden en cada sesión, se usan una vez y **no se almacenan ni se registran**.
- La huella SSH de cada equipo se fija en la primera conexión; si cambia, se bloquea **antes** de enviar la contraseña.
- La API no devuelve las comunidades SNMP, y se envían cabeceras de seguridad (CSP, `X-Frame-Options`, etc.).
- Se mantiene un registro de auditoría (altas y bajas de equipos, sesiones de CLI, reportes, apagado), sin contraseñas.

**No expongas NetWatch a la red todavía:** no tiene autenticación de usuarios ni HTTPS. Para acceder desde otra máquina usa un túnel SSH:

```bash
ssh -L 8000:127.0.0.1:8000 usuario@IP-DEL-SERVIDOR
```

## Limitaciones conocidas

- Solo SNMP v2c; la comunidad viaja sin cifrar por la red y se guarda sin cifrar en la base de datos local.
- La topología usa CDP, es decir, solo equipos Cisco (o compatibles).
- No hay login ni roles de usuario.
- Las métricas no se purgan automáticamente: la base crece con el tiempo.
- El ejecutable no está firmado digitalmente.

## Hoja de ruta

- [ ] SNMP v3
- [ ] Soporte LLDP para equipos de otras marcas
- [ ] Retención automática de métricas antiguas
- [ ] Notificaciones (Telegram, correo, webhook)
- [ ] Respaldo de configuraciones con comparación de versiones
- [ ] Configuración gráfica de equipos (VLAN, interfaces)
- [ ] Usuarios con roles, HTTPS y acceso remoto
- [ ] Firma del ejecutable

## Uso de IA

Este proyecto se construyó con la ayuda de [Claude](https://www.anthropic.com/claude), un asistente de IA creado por Anthropic. Claude ayudó a diseñar la arquitectura y escribió gran parte del código y de la documentación a través de una conversación iterativa. Mi parte fue definir los objetivos y requisitos, probar cada función en equipos Cisco reales, reportar los problemas que encontré y decidir qué construir después.

El software se entrega tal cual. Revísalo antes de usarlo en una red de producción.

## Licencia

Publicado bajo la [Licencia MIT](LICENSE).

## Autor

[RicardVm-spec](https://github.com/RicardVm-spec)
