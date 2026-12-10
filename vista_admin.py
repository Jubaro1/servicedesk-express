"""
LANZADOR DE LA VISTA DE SUPER ADMINISTRADOR (Flet)
Abre directamente el Panel de Administrador con gestión de usuarios/claves,
todos los tickets, resumen SLA y exportación de reportes PDF.
"""

from main import construir_sistema
from presentacion_flet.app_tecnico_flet import ejecutar_app_tecnico_flet


def main() -> None:
    componentes = construir_sistema()
    ejecutar_app_tecnico_flet(
        componentes,
        auto_login_tecnico=False,
        abrir_empleado_al_iniciar=False,
        auto_login_admin=True,
    )


if __name__ == "__main__":
    main()
