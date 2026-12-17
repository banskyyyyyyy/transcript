@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade flask faster-whisper imageio-ffmpeg numpy python-docx sherpa-onnx
python app.py
pause
