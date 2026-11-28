@echo off
chcp 65001 >nul
title ServiceDesk Express v1.0 - Lanzador
echo ==============================================================================
echo   SERVICEDESK EXPRESS v1.0 - SISTEMA DE 2 VISTAS (MODO CLARO MINIMALISTA)
echo ==============================================================================
echo.
echo   [1] Abrir Flujo Completo: Panel del Tecnico + Portal del Empleado (Por defecto)
echo   [2] Abrir solo PANEL DEL TECNICO DE SOPORTE (vista_tecnico.py)
echo   [3] Abrir solo PORTAL DEL EMPLEADO / SOLICITANTE (vista_empleado.py)
echo.
set /p opcion="Seleccione una opcion (Enter = 1): "

if "%opcion%"=="2" (
    py vista_tecnico.py
    goto fin
)
if "%opcion%"=="3" (
    py vista_empleado.py
    goto fin
)

py main.py --dual

:fin
if errorlevel 1 (
    echo.
    echo Ocurrio un error al ejecutar la aplicacion.
    pause
)
