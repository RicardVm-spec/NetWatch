# NetWatch

🇪🇸 [Leer en español](README.es.md)

**Monitor and manage Cisco network devices from your browser.**
A lightweight tool in the spirit of Zabbix or DNA Center that runs on a single PC and can be packaged as a standalone `.exe` with nothing else to install.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)
![Status](https://img.shields.io/badge/status-MVP-orange)
![License](https://img.shields.io/badge/license-MIT-green)

**⬇️ Download:** get the Windows executable from the [Releases page](https://github.com/RicardVm-spec/NetWatch/releases). No Python needed.

NetWatch polls routers and switches over SNMP, shows their status on a live dashboard, draws the network topology automatically from CDP neighbors, lets you open each device's command line over SSH without leaving the page, and generates PDF reports. It was built as a learning project and tested against real Cisco IOS equipment, including a Cisco 2811 router running IOS 12.4.

![NetWatch dashboard]<img width="1917" height="972" alt="Captura de pantalla 2026-12-05 061934" src="https://github.com/user-attachments/assets/47b3b622-2cd5-4dd6-8171-33396dd3894f" />

**Download:** get the latest Windows build from the [Releases page](https://github.com/RicardVm-spec/NetWatch/releases).

## Features

- **SNMP monitoring (v2c):** interface status, inbound/outbound traffic with charts, uptime, and the IP address of each port.
- **Per-device health indicator:**
  - 🟢 connected, no alerts
  - 🟡 connected, with undismissed alerts
  - 🔴 was connected and lost the connection
  - ⚪ has never responded
- **Smart alerts:** rules with a threshold and duration. They open and close on their own, and can be dismissed. "Interface down" only fires for enabled ports that were active at some point, not for ports that never had a cable.
- **Automatic topology:** interactive map discovered via CDP, with the ports on each link. Neighbors you are not monitoring yet are shown separately.
- **In-browser CLI:** a real SSH terminal (xterm.js) next to the map. It asks for a username and password every session and **never stores them**.
- **PDF reports:** device list, percentage of interfaces in up/up state, and a topology diagram as of the moment it is generated.
- **English and Spanish UI**, light and dark themes, and a button to shut the tool down.

## Technical highlights

- **Legacy device support:** older IOS releases only offer CBC ciphers and SHA-1 MACs, which modern SSH libraries reject by default. NetWatch offers them as a last resort so it can still reach those devices.
- **Trust on first use for SSH:** each device's host key fingerprint is pinned on first connection, and a change blocks the session *before* the password is sent.
- **Meaningful alerting:** alerts are based on state history instead of raw interface status, which removes the noise from unused ports.
- **Topology deduplication:** a link seen from both ends is merged into one, and port names such as `Gi0/1` and `GigabitEthernet0/1` are normalized.
- **Hardened local web app:** host and origin checks, a content security policy, and no secrets in API responses.
- **Single-file distribution:** packaged with PyInstaller into one executable that runs without Python.

## Requirements

- Python 3.10 or later (only to run from source or to build the executable).
- Cisco devices with SNMP v2c enabled. CDP for the map, and SSH for the CLI.

## Installation and running

### Windows

```powershell
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Your browser opens at `http://127.0.0.1:8000`.

### Linux

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

On a headless server:

```bash
NETWATCH_DB=$HOME/netwatch.db python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>Run it as a systemd service</summary>

```ini
[Unit]
Description=NetWatch
After=network-online.target

[Service]
User=YOUR_USER
WorkingDirectory=/home/YOUR_USER/netwatch
Environment=NETWATCH_DB=/home/YOUR_USER/netwatch/netwatch.db
ExecStart=/home/YOUR_USER/netwatch/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now netwatch
```

</details>

## Building the executable (Windows)

```powershell
venv\Scripts\activate
.\build.bat
```

The result is `dist\NetWatch.exe`, which can be shared with people who do not have Python installed. To use your own icon, replace `icono.ico` before building.

- The executable is built without a console window. Stop it from **Options → Shut down**.
- Errors are written to `%APPDATA%\NetWatch\netwatch.log`. If it fails to start, remove `--noconsole` from `build.bat` to see the messages.
- Windows SmartScreen or your antivirus may warn about an "unknown publisher". That is normal for executables without a digital signature.

## Preparing the Cisco devices

```
! Read-only SNMP (restrict it with an ACL to your PC's IP)
snmp-server community YOUR_COMMUNITY RO

! CDP (needed for the topology map; usually enabled by default)
cdp run

! SSH (needed for the in-browser CLI)
ip domain-name example.local
crypto key generate rsa modulus 2048
ip ssh version 2
username admin privilege 15 secret YOUR_PASSWORD
line vty 0 4
 login local
 transport input ssh
```

## Usage

1. **Dashboard → Add device:** IP address, SNMP community, and polling interval.
2. Interfaces appear after the first poll, and traffic after the second.
3. **Topology:** the map is built from CDP neighbors. Drag devices to arrange them, and click a monitored one to open its CLI.
4. **Report → Generate PDF** downloads the report.
5. **Options:** language, theme, and shutdown.

Data is stored in `%APPDATA%\NetWatch\netwatch.db` (Windows executable) or in `netwatch.db` next to the program. Change the location with the `NETWATCH_DB` environment variable.

## Architecture

Everything runs in a single process:

```
Cisco devices ──SNMP/CDP──►  poller (asyncio) ──► SQLite ◄── REST API (FastAPI)
      ▲                          │                                 ▲
      └──────SSH◄── WebSocket bridge (asyncssh)                    │
                                 alerts                      Browser (HTML + JS)
```

```
app/
  main.py      REST API, security and startup
  poller.py    SNMP polling and CDP discovery
  alerts.py    rules engine and automatic alert closing
  status.py    device health, topology and summary
  report.py    PDF generation
  cli.py       WebSocket ⇄ SSH bridge for the terminal
  db.py        SQLite schema and audit log
static/        web UI (index.html, Chart.js, xterm.js)
run.py         launcher (local server + browser)
build.bat      .exe build with PyInstaller
```

**Tech stack:** Python · FastAPI · uvicorn · pysnmp · asyncssh · websockets · SQLite · reportlab · Chart.js · xterm.js · PyInstaller

## API

| Method | Path | Description |
|---|---|---|
| `GET` / `POST` | `/api/devices` | List or add devices |
| `DELETE` | `/api/devices/{id}` | Delete a device and its history |
| `GET` | `/api/devices/{id}/interfaces` | Interfaces with status, IP and traffic |
| `GET` | `/api/devices/{id}/metrics?key=&minutes=` | A metric's time series |
| `GET` | `/api/topology` | Discovered nodes and links |
| `GET` | `/api/problems` | Active alerts |
| `POST` | `/api/problems/{id}/dismiss` | Dismiss an alert |
| `GET` / `POST` | `/api/triggers` | Alert rules |
| `GET` | `/api/report/summary` | Health summary |
| `POST` | `/api/report` | Generate the PDF |
| `WS` | `/ws/cli/{id}` | SSH terminal session |

## Security

NetWatch is designed for **personal use on a single PC**:

- It only listens on `127.0.0.1` and rejects requests with a host or origin other than its own (protection against CSRF and DNS rebinding).
- SNMP is read-only: it never changes the devices. Only the CLI can, using your own credentials.
- SSH credentials are requested every session, used once, and **never stored or logged**.
- Each device's SSH fingerprint is pinned on first connection. If it changes, the connection is blocked **before** the password is sent.
- The API never returns SNMP communities, and security headers (CSP, `X-Frame-Options`, etc.) are sent.
- An audit log is kept (device additions and removals, CLI sessions, reports, shutdown), without passwords.

**Do not expose NetWatch to the network yet:** it has no user authentication and no HTTPS. To reach it from another machine, use an SSH tunnel:

```bash
ssh -L 8000:127.0.0.1:8000 user@SERVER-IP
```

## Known limitations

- SNMP v2c only; the community string travels unencrypted over the network and is stored unencrypted in the local database.
- The topology relies on CDP, so it only covers Cisco (or compatible) devices.
- No login or user roles.
- Metrics are not purged automatically, so the database grows over time.
- The executable is not digitally signed.

## Roadmap

- [ ] SNMP v3
- [ ] LLDP support for other vendors
- [ ] Automatic retention of old metrics
- [ ] Notifications (Telegram, email, webhook)
- [ ] Configuration backups with version diffs
- [ ] Graphical device configuration (VLANs, interfaces)
- [ ] User roles, HTTPS and remote access
- [ ] Executable code signing

## AI assistance

This project was built with the help of [Claude](https://www.anthropic.com/claude), an AI assistant made by Anthropic. Claude helped design the architecture and wrote much of the code and documentation through an iterative conversation. My part was setting the goals and requirements, testing every feature on real Cisco equipment, reporting the problems I found, and deciding what to build next.

The software is provided as is. Review it before using it on a production network.

## License

Released under the [MIT License](LICENSE).

## Author

[RicardVm-spec](https://github.com/RicardVm-spec)
