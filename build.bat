@echo off
pip install -r requirements.txt pyinstaller
pyinstaller --onefile --noconsole --clean --name NetWatch ^
  --icon icono.ico ^
  --add-data "static;static" ^
  --collect-all pysnmp --collect-all pyasn1 ^
  --collect-submodules uvicorn ^
  --collect-submodules asyncssh --collect-submodules websockets ^
  --collect-submodules reportlab ^
  run.py
echo.
echo Listo: dist\NetWatch.exe
pause
