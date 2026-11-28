"""
PARTE SERVIDOR INDEPENDIENTE (Puerto 7002) - ServiceDesk Express
Puedes ejecutar este archivo en una terminal dedicada:
    python servidor_tickets.py
Implementa exactamente la estructura vista en clase con `socketserver.ThreadingTCPServer`:
    with socketserver.ThreadingTCPServer(("0.0.0.0", 7002), ManejadorTickets) as srv:
        print("Servidor (socketserver) en 7002")
        srv.serve_forever()
Nota: Si abres directamente `python main.py`, la aplicación también levanta
automáticamente este servidor en un hilo daemon si el puerto 7002 está libre.
"""

from repositorios.conexion_firestore import GestorFirestore
from repositorios.repositorios import (
    UsuarioRepository,
    ActivoRepository,
    TicketRepository,
    HistorialRepository,
    SLARepository,
    BitacoraRepository,
)
from servicios.sla_service import SLAService
from servicios.servicios_negocio import (
    TicketService,
    AuthService,
    ActivoService,
    UsuarioService,
)
from red_multihilo.motor_concurrencia import CoordinadorMultihilo
from red_multihilo.servidor_tcp import ServidorTCPMultihiloTickets, ManejadorTickets


def ejecutar_servidor_consola() -> None:
    db = GestorFirestore()
    usuario_repo = UsuarioRepository(db)
    activo_repo = ActivoRepository(db)
    ticket_repo = TicketRepository(db)
    historial_repo = HistorialRepository(db)
    sla_repo = SLARepository(db)
    bitacora_repo = BitacoraRepository(db)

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
    db.on_cambio_nube = lambda resumen: coordinador.publicar_evento_gui(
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
    coordinador.iniciar_hilos_daemon()

    # ThreadingTCPServer crea un hilo por cliente automáticamente en el puerto 7002
    with ServidorTCPMultihiloTickets(
        ("0.0.0.0", 7002),
        ManejadorTickets,
        ticket_service=ticket_service,
        sla_service=sla_service,
        auth_service=auth_service,
        activo_service=activo_service,
        usuario_service=usuario_service,
        coordinador=coordinador,
    ) as srv:
        print("=================================================================")
        print("Servidor (socketserver.ThreadingTCPServer) escuchando en 0.0.0.0:7002")
        print(f"Base de Datos: {db.estado_conexion}")
        print("Presione Ctrl+C para detener el servidor.")
        print("=================================================================")
        srv.serve_forever()


if __name__ == "__main__":
    ejecutar_servidor_consola()
