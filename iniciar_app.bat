@echo off
REM Doble clic para abrir CFO Swiss Tool en el navegador.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Primera vez: instalando dependencias...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
".venv\Scripts\python.exe" -m streamlit run app.py
pause
