@echo off
chcp 65001 >nul
title Habilitar Puerto TCP 7002 en Firewall de Windows (ServiceDesk Express)
echo ============================================================================
echo   Abriendo puerto TCP 7002 en el Firewall de Windows para conexiones LAN
echo   (Permite que Laptops por Wi-Fi se conecten al PC Host por cable)
echo ============================================================================
netsh advfirewall firewall delete rule name="ServiceDesk Express TCP 7002" >nul 2>&1
netsh advfirewall firewall add rule name="ServiceDesk Express TCP 7002" dir=in action=allow protocol=TCP localport=7002
if errorlevel 1 (
    echo.
    echo [!] Por favor haz clic derecho sobre este archivo y selecciona
    echo     "Ejecutar como administrador" para crear la regla del Firewall.
) else (
    echo.
    echo [OK] Regla creada exitosamente. Ya puedes conectarte desde otros PCs o Laptops al puerto 7002.
)
pause
