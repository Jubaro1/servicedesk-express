"""
Parte Servidor - Programación en Red y Multihilo (Puerto 7002)
Ejecutado en el COMPUTADOR 1 (Estación Central Admin / Técnico de Soporte).
Basado en la arquitectura de clase con `socketserver.ThreadingTCPServer` y
`socketserver.BaseRequestHandler`.
Permite que el COMPUTADOR 2 (Portal del Usuario Solicitante) se conecte por red
(LAN o localhost) al puerto 7002 para autenticar al empleado, consultar activos,
enviar nuevos tickets de soporte y consultar el estado/SLA de sus solicitudes.
"""

import json
import socket
import socketserver
import threading
from typing import Optional, Dict, Any
from servicios.servicios_negocio import (
    TicketService,
    AuthService,
    ActivoService,
    UsuarioService,
)
from servicios.sla_service import SLAService
from red_multihilo.motor_concurrencia import CoordinadorMultihilo


def obtener_ip_lan_local() -> str:
    """Detecta la dirección IP en red local (LAN) del Computador 1 para conectarse desde el Computador 2."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


class ServidorTCPMultihiloTickets(socketserver.ThreadingTCPServer):
    """
    ThreadingTCPServer crea un hilo por cliente automáticamente en el puerto 7002.
    """
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass,
        ticket_service: TicketService,
        sla_service: SLAService,
        auth_service: Optional[AuthService] = None,
        activo_service: Optional[ActivoService] = None,
        usuario_service: Optional[UsuarioService] = None,
        coordinador: Optional[CoordinadorMultihilo] = None,
    ):
        self.ticket_service = ticket_service
        self.sla_service = sla_service
        self.auth_service = auth_service
        self.activo_service = activo_service
        self.usuario_service = usuario_service
        self.coordinador = coordinador
        super().__init__(server_address, RequestHandlerClass)


class ManejadorTickets(socketserver.BaseRequestHandler):
    """
    Manejador de peticiones TCP para cada cliente conectado al puerto 7002.
    Cumple exactamente con la firma vista en clase:
        class Manejador(socketserver.BaseRequestHandler):
            def handle(self):
                datos = self.request.recv(1024)
                print(f"  {self.client_address[1]} -> {datos.decode()}")
                self.request.sendall(b"OK: " + datos)
    Y además procesa las tramas JSON del sistema de tickets entre los 2 computadores.
    """

    def handle(self) -> None:
        fragmentos = []
        self.request.settimeout(5.0)
        try:
            while True:
                bloque = self.request.recv(16384)
                if not bloque:
                    break
                fragmentos.append(bloque)
                if len(bloque) < 16384:
                    break
        except Exception:
            pass

        datos = b"".join(fragmentos)
        if not datos:
            return

        mensaje_texto = datos.decode("utf-8", errors="replace").strip()
        puerto_cliente = self.client_address[1]
        ip_cliente = self.client_address[0]
        hilo_actual = threading.current_thread().name

        print(f"  [{hilo_actual}] {ip_cliente}:{puerto_cliente} -> {mensaje_texto[:140]}")

        srv: ServidorTCPMultihiloTickets = self.server  # type: ignore

        # 1. Soporte directo al ejemplo literal del profesor ("hola socketserver")
        if not mensaje_texto.startswith("{"):
            if srv.coordinador:
                srv.coordinador.registrar_peticion_tcp(
                    f"{ip_cliente}:{puerto_cliente}", f"TEXTO_PLANO: {mensaje_texto}"
                )
            self.request.sendall(b"OK: " + datos)
            return

        # 2. Soporte a comandos JSON entre los N Ordenadores Clientes y el Host Central
        try:
            peticion: Dict[str, Any] = json.loads(mensaje_texto)
            accion = peticion.get("accion", "PING")
            payload = peticion.get("datos", {})
            nodo_id = peticion.get("nodo_id", f"Nodo-{ip_cliente}")
            usuario_cli = peticion.get("usuario_cliente", "Remoto")

            if srv.coordinador:
                srv.coordinador.registrar_peticion_tcp(
                    f"{ip_cliente}:{puerto_cliente}",
                    accion,
                    nodo_id=nodo_id,
                    usuario_cliente=usuario_cli,
                )

            respuesta = self._procesar_comando_ticket(
                srv, accion, payload, hilo_actual, ip_cliente, puerto_cliente, nodo_id
            )
        except Exception as exc:
            respuesta = {
                "ok": False,
                "mensaje": f"Error en servidor TCP ({hilo_actual}): {exc}",
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        bytes_respuesta = json.dumps(respuesta, ensure_ascii=False).encode("utf-8")
        self.request.sendall(bytes_respuesta)

    def _procesar_comando_ticket(
        self,
        srv: ServidorTCPMultihiloTickets,
        accion: str,
        payload: Dict[str, Any],
        hilo_actual: str,
        ip_cliente: str,
        puerto_cliente: int,
        nodo_id: str = "",
    ) -> Dict[str, Any]:
        if accion == "PING":
            return {
                "ok": True,
                "mensaje": f"OK: Servidor Central activo en puerto 7002 (atendido por {hilo_actual})",
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "LOGIN_REMOTO" and srv.auth_service:
            ok, msg, usuario = srv.auth_service.autenticar(
                username=payload.get("username", ""),
                password=payload.get("password", ""),
            )
            return {
                "ok": ok,
                "mensaje": msg,
                "usuario": usuario.to_dict() if usuario else None,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "LISTAR_ACTIVOS" and srv.activo_service:
            activos = srv.activo_service.listar_activos(solo_activos=True)
            categorias = srv.ticket_service.listar_nombres_categorias_activas()
            return {
                "ok": True,
                "mensaje": f"OK: {len(activos)} activos activos enviados a {ip_cliente}:{puerto_cliente}",
                "activos": [a.to_dict() for a in activos],
                "categorias": categorias,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "PREVISUALIZAR_SLA":
            prioridad = srv.sla_service.calcular_prioridad_inicial(
                impacto=payload.get("impacto", "Medio"),
                urgencia=payload.get("urgencia", "Media"),
                criticidad_activo=payload.get("criticidad_activo", "Media"),
            )
            regla = srv.sla_service.sla_repo.obtener_regla(prioridad)
            horas = regla.horas_limite if regla else 8.0
            color = regla.color_hex if regla else "#3b82f6"
            return {
                "ok": True,
                "prioridad": prioridad,
                "horas_limite": horas,
                "color_hex": color,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "CREAR_TICKET":
            exito, msg, ticket = srv.ticket_service.registrar_ticket(
                titulo=payload.get("titulo", ""),
                descripcion=payload.get("descripcion", ""),
                categoria=payload.get("categoria", "Software"),
                activo_id=str(payload.get("activo_id", "1")),
                solicitante_id=str(payload.get("solicitante_id", "4")),
                solicitante_nombre=payload.get("solicitante_nombre", "Usuario Solicitante"),
                impacto=payload.get("impacto", "Medio"),
                urgencia=payload.get("urgencia", "Media"),
            )
            if exito and ticket:
                bot_session_id = payload.get("bot_session_id")
                if bot_session_id:
                    srv.ticket_service.vincular_sesion_bot_a_ticket(str(bot_session_id), ticket.id)
                if srv.coordinador:
                    srv.coordinador.publicar_evento_gui(
                        "NUEVO_TICKET_RED",
                        {
                            "codigo": ticket.codigo,
                            "titulo": ticket.titulo,
                            "solicitante": ticket.solicitante_nombre,
                            "prioridad": ticket.prioridad,
                            "cliente": f"{ip_cliente}:{puerto_cliente}",
                            "hilo": hilo_actual,
                        },
                    )
            return {
                "ok": exito,
                "mensaje": msg,
                "ticket": ticket.to_dict() if ticket else None,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "ASIGNAR_TICKET":
            exito, msg, ticket = srv.ticket_service.asignar_tecnico(
                ticket_id=str(payload.get("ticket_id", "")),
                tecnico_id=str(payload.get("tecnico_id", "")),
                usuario_responsable=payload.get("usuario_responsable", "Administrador"),
            )
            return {
                "ok": exito,
                "mensaje": msg,
                "ticket": ticket.to_dict() if ticket else None,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "ACTUALIZAR_ESTADO":
            exito, msg, ticket = srv.ticket_service.actualizar_estado_ticket(
                ticket_id=str(payload.get("ticket_id", "")),
                nuevo_estado=payload.get("nuevo_estado", "En Proceso"),
                notas_solucion=payload.get("notas_solucion", ""),
                usuario_responsable=payload.get("usuario_responsable", "Técnico de soporte"),
            )
            if exito and srv.coordinador and ticket:
                srv.coordinador.publicar_evento_gui(
                    "TICKET_ACTUALIZADO",
                    {
                        "codigo": ticket.codigo,
                        "estado": ticket.estado,
                        "ticket_id": ticket.id,
                        "notas": ticket.notas_solucion,
                    },
                )
            return {
                "ok": exito,
                "mensaje": msg,
                "ticket": ticket.to_dict() if ticket else None,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "LISTAR_TICKETS":
            if payload.get("forzar_sync"):
                srv.ticket_service.ticket_repo.db.sincronizar_desde_nube(
                    colecciones=["tickets", "activos", "usuarios", "sla_matriz", "contadores"],
                    notificar=False,
                )
            tickets = srv.ticket_service.consultar_tickets(
                texto_busqueda=payload.get("texto_busqueda", ""),
                estado=payload.get("estado", "Todos"),
                prioridad=payload.get("prioridad", "Todas"),
                categoria=payload.get("categoria", "Todas"),
                estado_sla=payload.get("estado_sla", "Todos"),
                solicitante_id=payload.get("solicitante_id"),
                tecnico_id=payload.get("tecnico_id"),
            )
            return {
                "ok": True,
                "mensaje": f"OK: {len(tickets)} tickets recuperados por {hilo_actual}",
                "tickets": [t.to_dict() for t in tickets],
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "HISTORIAL_TICKET":
            hist = srv.ticket_service.obtener_historial_ticket(str(payload.get("ticket_id", "")))
            return {
                "ok": True,
                "historial": [h.to_dict() for h in hist],
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "ENVIAR_MENSAJE_CHAT":
            exito, msg, nuevo_msg = srv.ticket_service.enviar_mensaje_chat(
                ticket_id=str(payload.get("ticket_id", "")),
                autor_nombre=payload.get("autor_nombre", "Usuario"),
                autor_rol=payload.get("autor_rol", "Usuario solicitante"),
                mensaje=payload.get("mensaje", ""),
            )
            if exito and srv.coordinador and nuevo_msg:
                srv.coordinador.publicar_evento_gui(
                    "NUEVO_MENSAJE_CHAT",
                    nuevo_msg.to_dict(),
                )
            return {
                "ok": exito,
                "mensaje": msg,
                "chat_msg": nuevo_msg.to_dict() if nuevo_msg else None,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "LISTAR_MENSAJES_CHAT":
            mensajes = srv.ticket_service.listar_mensajes_chat(str(payload.get("ticket_id", "")))
            return {
                "ok": True,
                "mensajes": [m.to_dict() for m in mensajes],
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "LIMPIAR_SESION_BOT":
            eliminados = srv.ticket_service.limpiar_sesion_bot(str(payload.get("bot_session_id", "")))
            return {
                "ok": True,
                "eliminados": eliminados,
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        if accion == "RECALCULAR_SLA":
            srv.ticket_service.ticket_repo.db.sincronizar_desde_nube(
                colecciones=["tickets", "activos", "usuarios", "sla_matriz", "contadores"],
                notificar=False,
            )
            tickets = srv.sla_service.recalcular_todos_los_tickets(persistir=True)
            return {
                "ok": True,
                "mensaje": f"OK: SLA recalculado para {len(tickets)} tickets en {hilo_actual}",
                "tickets": [t.to_dict() for t in tickets],
                "hilo_servidor": hilo_actual,
                "puerto_cliente": puerto_cliente,
            }

        return {
            "ok": False,
            "mensaje": f"Acción '{accion}' no reconocida por el servidor.",
            "hilo_servidor": hilo_actual,
            "puerto_cliente": puerto_cliente,
        }


class GestorServidorTCP:
    def __init__(
        self,
        ticket_service: TicketService,
        sla_service: SLAService,
        auth_service: Optional[AuthService] = None,
        activo_service: Optional[ActivoService] = None,
        usuario_service: Optional[UsuarioService] = None,
        coordinador: Optional[CoordinadorMultihilo] = None,
        host: str = "0.0.0.0",
        puerto: int = 7002,
    ):
        self.ticket_service = ticket_service
        self.sla_service = sla_service
        self.auth_service = auth_service
        self.activo_service = activo_service
        self.usuario_service = usuario_service
        self.coordinador = coordinador
        self.host = host
        self.puerto = puerto
        self.ip_lan = obtener_ip_lan_local()
        self.servidor: Optional[ServidorTCPMultihiloTickets] = None
        self.hilo_servidor: Optional[threading.Thread] = None
        self.activo = False
        self.modo_externo = False

    def iniciar_en_segundo_plano(self) -> tuple[bool, str]:
        if self.activo:
            return True, f"Servidor activo en {self.ip_lan}:{self.puerto}"

        try:
            self.servidor = ServidorTCPMultihiloTickets(
                (self.host, self.puerto),
                ManejadorTickets,
                ticket_service=self.ticket_service,
                sla_service=self.sla_service,
                auth_service=self.auth_service,
                activo_service=self.activo_service,
                usuario_service=self.usuario_service,
                coordinador=self.coordinador,
            )
            self.hilo_servidor = threading.Thread(
                target=self.servidor.serve_forever,
                name=f"ThreadingTCPServer-{self.puerto}",
                daemon=True,
            )
            self.hilo_servidor.start()
            self.activo = True
            self.modo_externo = False
            msg = f"ThreadingTCPServer en {self.ip_lan}:{self.puerto} (0.0.0.0:{self.puerto})"
            print(msg)
            if self.coordinador:
                self.coordinador.registrar_log_concurrencia("SERVER_START", msg)
            return True, msg
        except OSError:
            self.activo = True
            self.modo_externo = True
            msg = f"Servidor TCP detectado en {self.ip_lan}:{self.puerto}"
            if self.coordinador:
                self.coordinador.registrar_log_concurrencia("SERVER_EXTERNAL", msg)
            return True, msg

    def detener(self) -> None:
        if self.servidor and not self.modo_externo:
            try:
                self.servidor.shutdown()
                self.servidor.server_close()
            except Exception:
                pass
        self.activo = False
