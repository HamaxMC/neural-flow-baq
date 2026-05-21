@echo off
title Neural Flow Baq
chcp 65001 >nul

echo.
echo   ╔══════════════════════════════════════════╗
echo   ║       Neural Flow Baq — Arrancando       ║
echo   ║   Control Adaptativo de Semaforos PPO    ║
echo   ╚══════════════════════════════════════════╝
echo.

SET SCRIPT_DIR=%~dp0
SET BACKEND=%SCRIPT_DIR%backend
SET FRONTEND=%SCRIPT_DIR%frontend

:: Verificar SUMO
where sumo >nul 2>&1
IF %ERRORLEVEL% NEQ 0 (
    echo [ERROR] 'sumo' no encontrado en PATH.
    echo Instala SUMO desde: https://sumo.dlr.de
    pause
    exit /b 1
)
echo [OK] SUMO encontrado

:: Crear venv si no existe
IF NOT EXIST "%BACKEND%\venv" (
    echo [INFO] Creando entorno virtual Python...
    cd "%BACKEND%"
    python -m venv venv
    call venv\Scripts\activate.bat
    echo [INFO] Instalando dependencias Python...
    pip install -r requirements.txt
    cd "%SCRIPT_DIR%"
)

:: Instalar npm si necesario
IF NOT EXIST "%FRONTEND%\node_modules" (
    echo [INFO] Instalando dependencias npm...
    cd "%FRONTEND%"
    npm install
    cd "%SCRIPT_DIR%"
)

:: Iniciar backend
echo [INFO] Iniciando backend Flask en puerto 5000...
cd "%BACKEND%"
start "Neural Flow Baq - Backend" cmd /k "call venv\Scripts\activate.bat && python api.py"
cd "%SCRIPT_DIR%"

timeout /t 3 /nobreak >nul

:: Iniciar frontend
echo [INFO] Iniciando frontend Vite en puerto 3000...
cd "%FRONTEND%"
start "Neural Flow Baq - Frontend" cmd /k "npm run dev"
cd "%SCRIPT_DIR%"

timeout /t 3 /nobreak >nul

echo.
echo   ╔══════════════════════════════════════════╗
echo   ║     Neural Flow Baq esta corriendo!      ║
echo   ║   Abre: http://localhost:3000            ║
echo   ╚══════════════════════════════════════════╝
echo.

start http://localhost:3000
pause
