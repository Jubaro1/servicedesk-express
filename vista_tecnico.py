"""
LANZADOR DE LA VISTA INDEPENDIENTE DE TÉCNICO DE SOPORTE (Flet)
Abre directamente el Panel del Técnico de Soporte para resolver los tickets asignados.
"""

from main import construir_sistema
from presentacion_flet.app_tecnico_flet import ejecutar_app_tecnico_flet


def main() -> None:
    componentes = construir_sistema()
    ejecutar_app_tecnico_flet(
        componentes,
        auto_login_tecnico=True,
        abrir_empleado_al_iniciar=False,
    )


if __name__ == "__main__":
    main()
