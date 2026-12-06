@echo off
REM Doble clic para abrir CFO Swiss Tool en el navegador.
REM Deja esta ventana abierta mientras usas la app; cerrarla apaga la app.
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto run
echo Primera vez: creando entorno e instalando dependencias...
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist "%PY%" (
  echo ERROR: no se encontro Python. Instala Python 3.10+ desde python.org marcando "Add python.exe to PATH".
  pause
  exit /b 1
)
"%PY%" -m pip install -r requirements.txt
:run
REM Instala dependencias nuevas si las hay (no hace nada si ya estan)
"%PY%" -m pip install -q -r requirements.txt >nul 2>nul
echo.
echo Abriendo CFO Swiss Tool en http://localhost:8501 ...
echo (No cierres esta ventana mientras uses la app)
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 5; Start-Process 'http://localhost:8501'"
"%PY%" -m streamlit run app.py --server.headless true --server.port 8501 --browser.gatherUsageStats false
echo.
echo La app se detuvo. Si hubo un error, aparece arriba.
pause
