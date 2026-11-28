"""
LANZADOR EXCLUSIVO DEL COMPUTADOR 2 (Portal del Usuario Solicitante / Empleado - Flet)
Se conecta mediante `socket.socket()` al puerto 7002 del Computador 1 (`ThreadingTCPServer`).
Restringe el acceso únicamente a empleados con rol 'Usuario solicitante' para:
- Registrar nuevos tickets de soporte (CU-04) con cálculo automático de SLA (CU-07).
- Consultar el estado en vivo, el SLA y las notas técnicas de solución de sus tickets (CU-08).
- Usar el AI Agent estilizado y el Chat en Vivo por ticket activo sincronizado con Firebase.
"""

import socket
import sys
from presentacion_flet.app_empleado_flet import ejecutar_app_empleado_flet


def _servidor_local_activo(host: str = "127.0.0.1", puerto: int = 7002) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.6)
            s.connect((host, puerto))
            return True
    except Exception:
        return False


def main() -> None:
    host_destino = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    puerto_destino = 7002

    # Si se prueba en el mismo PC y aún no se ha abierto el Computador 1,
    # levanta automáticamente el servidor TCP en segundo plano para que funcione de inmediato.
    srv_respaldo = None
    coord_respaldo = None
    if host_destino in ("127.0.0.1", "localhost") and not _servidor_local_activo(host_destino, puerto_destino):
        from main import construir_sistema
        componentes = construir_sistema()
        coord_respaldo = componentes[7]
        srv_respaldo = componentes[8]

    try:
        ejecutar_app_empleado_flet(
            host_servidor=host_destino,
            puerto_servidor=puerto_destino,
        )
    finally:
        if coord_respaldo:
            coord_respaldo.detener_hilos()
        if srv_respaldo:
            srv_respaldo.detener()


if __name__ == "__main__":
    main()
