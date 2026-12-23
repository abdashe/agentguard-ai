@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title AgentGuard AI - Ollama local
if not exist ".venv\Scripts\python.exe" (
    echo Environnement Python du projet introuvable.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m tools.ollama_local
if errorlevel 1 (
    echo.
    echo Le diagnostic figure ci-dessus. Vous pouvez copier le message d'erreur.
    pause
    exit /b 1
)
timeout /t 6 /nobreak >nul
