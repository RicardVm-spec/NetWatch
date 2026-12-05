# NetWatch

Monitoreo SNMP, topología CDP, CLI por SSH y reportes PDF para equipos Cisco. Pensado para correr en una sola PC.

## Generar el .exe (Windows)
    py -m venv venv
    venv\Scripts\activate
    .\build.bat          ->  dist\NetWatch.exe

## Ejecutar desde el código
    pip install -r requirements.txt
    python run.py

Datos y registro: %APPDATA%\NetWatch  (netwatch.db, netwatch.log)
