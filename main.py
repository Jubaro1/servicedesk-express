"""
Punto de Entrada Principal - ServiceDesk Express v1.0
Sistema de 2 Vistas Independientes con Diseño Web Minimalista en Modo Claro:
  1. Vista Empleado (`vista_empleado.py`) -> Genera el ticket y consulta el estado en vivo.
  2. Vista Técnico (`vista_tecnico.py`)   -> Recibe automáticamente el ticket y resuelve el problema.
"""

import sys
from repositorios.conexion_firestore import GestorFirestore
from repositorios.repositorios import (
    UsuarioRepository,
    ActivoRepository,
    TicketRepository,
    HistorialRepository,
    SLARepository,
    BitacoraRepository,
    ReporteTextoRepository,
)
from servicios.sla_service import SLAService
from servicios.servicios_negocio import (
    AuthService,
    UsuarioService,
    ActivoService,
    TicketService,
)
from servicios.informe_service import InformeService
from red_multihilo.motor_concurrencia import CoordinadorMultihilo
from red_multihilo.servidor_tcp import GestorServidorTCP
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion_flet.app_tecnico_flet import ejecutar_app_tecnico_flet


def construir_sistema():
    gestor_db = GestorFirestore()
    usuario_repo = UsuarioRepository(gestor_db)
    activo_repo = ActivoRepository(gestor_db)
    ticket_repo = TicketRepository(gestor_db)
    historial_repo = HistorialRepository(gestor_db)
    sla_repo = SLARepository(gestor_db)
    bitacora_repo = BitacoraRepository(gestor_db)
    reporte_repo = ReporteTextoRepository(gestor_db)

    sla_service = SLAService(sla_repo=sla_repo, ticket_repo=ticket_repo)
    ticket_service = TicketService(
        ticket_repo=ticket_repo,
        activo_repo=activo_repo,
        usuario_repo=usuario_repo,
        historial_repo=historial_repo,
        bitacora_repo=bitacora_repo,
        sla_service=sla_service,
    )

    coordinador = CoordinadorMultihilo(
        sla_service=sla_service,
        ticket_service=ticket_service,
        activo_repo=activo_repo,
        usuario_repo=usuario_repo,
        bitacora_repo=bitacora_repo,
    )

    ticket_service.encolar_auditoria = coordinador.producir_evento_bitacora
    ticket_service.notificar_ticket_critico = coordinador.notificar_nuevo_ticket_critico
    gestor_db.on_cambio_nube = lambda resumen: coordinador.publicar_evento_gui(
        "FIREBASE_SINCRONIZADO", resumen
    )

    auth_service = AuthService(
        usuario_repo=usuario_repo,
        bitacora_repo=bitacora_repo,
        encolar_auditoria=coordinador.producir_evento_bitacora,
    )
    usuario_service = UsuarioService(
        usuario_repo=usuario_repo,
        bitacora_repo=bitacora_repo,
        encolar_auditoria=coordinador.producir_evento_bitacora,
    )
    activo_service = ActivoService(
        activo_repo=activo_repo,
        bitacora_repo=bitacora_repo,
        encolar_auditoria=coordinador.producir_evento_bitacora,
    )
    informe_service = InformeService(
        ticket_service=ticket_service,
        sla_service=sla_service,
        reporte_repo=reporte_repo,
        bitacora_repo=bitacora_repo,
        encolar_auditoria=coordinador.producir_evento_bitacora,
    )

    coordinador.iniciar_hilos_daemon()
    gestor_servidor_tcp = GestorServidorTCP(
        ticket_service=ticket_service,
        sla_service=sla_service,
        auth_service=auth_service,
        activo_service=activo_service,
        usuario_service=usuario_service,
        coordinador=coordinador,
        host="0.0.0.0",
        puerto=7002,
    )
    gestor_servidor_tcp.iniciar_en_segundo_plano()

    cliente_tcp = ClienteTCPTickets(host="127.0.0.1", puerto=7002, coordinador=coordinador)

    return (
        gestor_db,
        auth_service,
        usuario_service,
        activo_service,
        ticket_service,
        sla_service,
        informe_service,
        coordinador,
        gestor_servidor_tcp,
        cliente_tcp,
    )


def main() -> None:
    componentes = construir_sistema()
    ejecutar_app_tecnico_flet(
        componentes,
        auto_login_tecnico=False,
        abrir_empleado_al_iniciar=("--dual" in sys.argv),
    )


if __name__ == "__main__":
    main()
