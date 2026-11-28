"""
VISTA 2 — Panel Exclusivo del Técnico de Soporte (Modo Claro Minimalista)
El Técnico gestiona la Bandeja de Tickets, el Resumen General y la Exportación de Reportes.
La Vista de Empleado es una ventana completamente independiente.
"""

import queue
from typing import Optional, List
import customtkinter as ctk
from modelos.entidades import Usuario
from repositorios.conexion_firestore import GestorFirestore
from servicios.servicios_negocio import (
    AuthService,
    UsuarioService,
    ActivoService,
    TicketService,
)
from servicios.sla_service import SLAService
from servicios.informe_service import InformeService
from red_multihilo.motor_concurrencia import CoordinadorMultihilo
from red_multihilo.servidor_tcp import GestorServidorTCP
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion.tema import PALETA, AvatarMinimalistaCanvas, aplicar_estilo_treeview
from presentacion.login_view import LoginView
from presentacion.tickets_view import TicketsView
from presentacion.dashboard_view import DashboardView
from presentacion.informes_view import InformesView
from presentacion.estacion_solicitante_view import VentanaComputador2Solicitante


class VentanaPrincipalApp(ctk.CTk):
    def __init__(
        self,
        gestor_firestore: GestorFirestore,
        auth_service: AuthService,
        usuario_service: UsuarioService,
        activo_service: ActivoService,
        ticket_service: TicketService,
        sla_service: SLAService,
        informe_service: InformeService,
        coordinador: CoordinadorMultihilo,
        gestor_servidor_tcp: GestorServidorTCP,
        cliente_tcp: ClienteTCPTickets,
    ):
        super().__init__()
        ctk.set_appearance_mode("Light")
        self.ip_lan = gestor_servidor_tcp.ip_lan
        self.title("ServiceDesk v1.0 — Panel de Técnico de Soporte")
        self.geometry("1340x800")
        self.minsize(1100, 670)
        self.configure(fg_color=PALETA["bg_app"])

        self.gestor_firestore = gestor_firestore
        self.auth_service = auth_service
        self.usuario_service = usuario_service
        self.activo_service = activo_service
        self.ticket_service = ticket_service
        self.sla_service = sla_service
        self.informe_service = informe_service
        self.coordinador = coordinador
        self.gestor_servidor_tcp = gestor_servidor_tcp
        self.cliente_tcp = cliente_tcp

        self.usuario_actual: Optional[Usuario] = None
        self.vista_tickets: Optional[TicketsView] = None
        self.vista_dashboard: Optional[DashboardView] = None
        self.vista_informes: Optional[InformesView] = None

        self.ventanas_clientes: List[ctk.CTkToplevel] = []
        self.contador_terminales_cliente = 0

        aplicar_estilo_treeview()
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.mostrar_pantalla_login()
        self._procesar_cola_eventos_gui()
        self.protocol("WM_DELETE_WINDOW", self._al_cerrar_aplicacion)

    # =========================================================================
    # APERTURA DE LA VISTA INDEPENDIENTE DEL EMPLEADO
    # =========================================================================

    def abrir_ventana_computador_2(self) -> None:
        """Abre la Vista Independiente del Empleado / Solicitante."""
        self.contador_terminales_cliente += 1
        nueva_ventana = ctk.CTkToplevel(self)
        VentanaComputador2Solicitante(
            nueva_ventana,
            host_servidor="127.0.0.1",
            puerto_servidor=self.gestor_servidor_tcp.puerto,
            numero_terminal=self.contador_terminales_cliente,
        )
        self.ventanas_clientes.append(nueva_ventana)

    # =========================================================================
    # LOGIN Y SHELL DEL TÉCNICO DE SOPORTE
    # =========================================================================

    def mostrar_pantalla_login(self) -> None:
        self.usuario_actual = None
        self.vista_tickets = None
        self.vista_dashboard = None
        self.vista_informes = None

        for w in self.winfo_children():
            if isinstance(w, ctk.CTkToplevel):
                continue
            w.destroy()

        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)

        estado_tcp = f"Servidor activo en {self.ip_lan}:{self.gestor_servidor_tcp.puerto}"
        login = LoginView(
            self,
            auth_service=self.auth_service,
            estado_firestore=self.gestor_firestore.estado_conexion,
            estado_tcp=estado_tcp,
            ip_lan_servidor=self.ip_lan,
            on_login_success=self._al_iniciar_sesion,
            on_abrir_cliente_remoto=self.abrir_ventana_computador_2,
        )
        login.grid(row=0, column=0, sticky="nsew")

    def _al_iniciar_sesion(self, usuario: Usuario) -> None:
        self.usuario_actual = usuario
        self.cliente_tcp.usuario_activo = usuario.nombre_completo
        self.cliente_tcp.nodo_id = f"Tecnico ({usuario.username})"

        for w in self.winfo_children():
            if isinstance(w, ctk.CTkToplevel):
                continue
            w.destroy()

        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)

        self._construir_sidebar()
        self._construir_topbar()
        self._construir_area_central()
        self.seleccionar_modulo("tickets")

    def _obtener_iniciales(self, nombre: str) -> str:
        partes = [p for p in nombre.split() if p and not p.startswith("(")]
        if len(partes) >= 2:
            return (partes[0][0] + partes[1][0]).upper()
        return (nombre[:2] or "TS").upper()

    def _construir_sidebar(self) -> None:
        assert self.usuario_actual is not None

        sidebar = ctk.CTkFrame(
            self,
            width=235,
            corner_radius=0,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        sidebar.grid_propagate(False)

        brand_header = ctk.CTkFrame(sidebar, height=60, corner_radius=0, fg_color="#0062FF")
        brand_header.pack(fill="x")
        brand_header.pack_propagate(False)

        ctk.CTkLabel(
            brand_header,
            text="ServiceDesk",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left", padx=(22, 8), pady=14)

        pill = ctk.CTkFrame(brand_header, corner_radius=6, fg_color="#3385FF")
        pill.pack(side="left", pady=18)
        ctk.CTkLabel(
            pill,
            text="v 1.0",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#FFFFFF",
        ).pack(padx=7, pady=1)

        perfil_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        perfil_box.pack(fill="x", padx=18, pady=(22, 14))

        iniciales = self._obtener_iniciales(self.usuario_actual.nombre_completo)
        avatar = AvatarMinimalistaCanvas(perfil_box, iniciales=iniciales, diametro=74, bg_parent="#FFFFFF")
        avatar.pack(pady=(0, 8))

        ctk.CTkLabel(
            perfil_box,
            text="Hola,",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#94A3B8",
        ).pack()

        nombre_corto = self.usuario_actual.nombre_completo.split("(")[0].strip()
        ctk.CTkLabel(
            perfil_box,
            text=nombre_corto,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#1E293B",
            wraplength=200,
        ).pack(pady=(0, 2))

        ctk.CTkLabel(
            perfil_box,
            text="Técnico de Soporte",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#0062FF",
        ).pack(pady=(0, 12))

        ctk.CTkButton(
            perfil_box,
            text="Métricas en Vivo",
            height=34,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self.seleccionar_modulo("dashboard"),
        ).pack(fill="x", padx=16)

        # Menú exclusivo del Técnico (Sin mezclar cosas de Administrador)
        ctk.CTkLabel(
            sidebar,
            text="Operación Técnica",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#1E293B",
            anchor="w",
        ).pack(fill="x", padx=24, pady=(20, 6))

        self.botones_nav = {}
        nav_tecnico = [
            ("tickets", "Bandeja de Tickets"),
            ("chat", "Chat en Vivo"),
            ("dashboard", "Resumen General"),
            ("informes", "Exportar Reportes"),
        ]
        for clave, etiqueta in nav_tecnico:
            btn = ctk.CTkButton(
                sidebar,
                text=f"   {etiqueta}",
                anchor="w",
                height=38,
                corner_radius=0,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                fg_color="transparent",
                text_color="#64748B",
                hover_color="#F1F5F9",
                command=lambda k=clave: self.seleccionar_modulo(k),
            )
            btn.pack(fill="x", pady=1)
            self.botones_nav[clave] = btn

        ctk.CTkButton(
            sidebar,
            text="Cerrar Sesión",
            height=34,
            corner_radius=8,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#475569",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.mostrar_pantalla_login,
        ).pack(side="bottom", fill="x", padx=20, pady=(6, 18))

    def _construir_topbar(self) -> None:
        topbar = ctk.CTkFrame(
            self,
            height=60,
            corner_radius=0,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        topbar.grid(row=0, column=1, sticky="ew")
        topbar.grid_propagate(False)

        self.entry_busqueda_global = ctk.CTkEntry(
            topbar,
            width=300,
            height=34,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#E2E8F0",
            text_color="#1E293B",
            placeholder_text="Buscar tickets por código, asunto o activo...",
        )
        self.entry_busqueda_global.pack(side="left", padx=24, pady=13)
        self.entry_busqueda_global.bind("<Return>", lambda _e: self._buscar_desde_topbar())

        # Botón discreto para abrir el Portal del Empleado de forma independiente
        ctk.CTkButton(
            topbar,
            text="Vista Empleado",
            height=32,
            corner_radius=8,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#0062FF",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.abrir_ventana_computador_2,
        ).pack(side="right", padx=(6, 24), pady=14)

        self.lbl_barra_evento = ctk.CTkLabel(
            topbar,
            text=f"Servidor ({self.ip_lan}:7002)",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#64748B",
        )
        self.lbl_barra_evento.pack(side="right", padx=12)

    def _buscar_desde_topbar(self) -> None:
        q = self.entry_busqueda_global.get().strip()
        self.seleccionar_modulo("tickets")
        if self.vista_tickets:
            self.vista_tickets.aplicar_busqueda_externa(q)

    def _construir_area_central(self) -> None:
        self.contenedor_central = ctk.CTkFrame(self, fg_color=PALETA["bg_app"], corner_radius=0)
        self.contenedor_central.grid(row=1, column=1, sticky="nsew", padx=22, pady=18)
        self.contenedor_central.grid_rowconfigure(0, weight=1)
        self.contenedor_central.grid_columnconfigure(0, weight=1)

    def seleccionar_modulo(self, clave: str) -> None:
        assert self.usuario_actual is not None

        for k, btn in self.botones_nav.items():
            if k == clave:
                btn.configure(fg_color="#EBF3FF", text_color="#0062FF")
            else:
                btn.configure(fg_color="transparent", text_color="#64748B")

        for w in self.contenedor_central.winfo_children():
            w.grid_forget()

        if clave in ("tickets", "chat"):
            if not self.vista_tickets:
                self.vista_tickets = TicketsView(
                    self.contenedor_central,
                    usuario_actual=self.usuario_actual,
                    ticket_service=self.ticket_service,
                    activo_service=self.activo_service,
                    usuario_service=self.usuario_service,
                    cliente_tcp=self.cliente_tcp,
                    ip_lan_servidor=self.ip_lan,
                )
            else:
                self.vista_tickets.refrescar_por_red()
            self.vista_tickets.grid(row=0, column=0, sticky="nsew")
            if clave == "chat":
                self.vista_tickets.cambiar_pestana_panel_derecho("chat")
            else:
                self.vista_tickets.cambiar_pestana_panel_derecho("solucion")

        elif clave == "dashboard":
            if not self.vista_dashboard:
                self.vista_dashboard = DashboardView(self.contenedor_central, coordinador=self.coordinador)
            else:
                self.vista_dashboard.actualizar_dashboard_asincrono()
            self.vista_dashboard.grid(row=0, column=0, sticky="nsew")

        elif clave == "informes":
            if not self.vista_informes:
                self.vista_informes = InformesView(
                    self.contenedor_central,
                    usuario_actual=self.usuario_actual,
                    informe_service=self.informe_service,
                    usuario_service=self.usuario_service,
                )
            else:
                self.vista_informes.cargar_historial_reportes()
            self.vista_informes.grid(row=0, column=0, sticky="nsew")

    def _procesar_cola_eventos_gui(self) -> None:
        try:
            while True:
                evento = self.coordinador.cola_eventos_gui.get_nowait()
                tipo = evento.get("tipo")
                payload = evento.get("payload")

                if tipo in (
                    "NUEVO_TICKET_RED",
                    "TICKET_ACTUALIZADO",
                    "SLA_RECALCULADO",
                    "FIREBASE_SINCRONIZADO",
                    "NUEVO_MENSAJE_CHAT",
                ):
                    if tipo == "NUEVO_TICKET_RED" and isinstance(payload, dict):
                        if hasattr(self, "lbl_barra_evento"):
                            self.lbl_barra_evento.configure(
                                text=f"Nueva solicitud: {payload.get('codigo')}",
                                text_color="#0062FF",
                            )
                    elif tipo == "TICKET_ACTUALIZADO" and isinstance(payload, dict):
                        if hasattr(self, "lbl_barra_evento"):
                            self.lbl_barra_evento.configure(
                                text=f"Actualizado: {payload.get('codigo')} ({payload.get('estado')})",
                                text_color="#10B981",
                            )
                    elif tipo == "SLA_RECALCULADO" and isinstance(payload, dict):
                        if hasattr(self, "lbl_barra_evento"):
                            self.lbl_barra_evento.configure(
                                text=f"SLA al día ({payload.get('hora', '')})",
                                text_color="#64748B",
                            )
                    elif tipo == "FIREBASE_SINCRONIZADO" and isinstance(payload, dict):
                        if hasattr(self, "lbl_barra_evento"):
                            self.lbl_barra_evento.configure(
                                text=f"Firebase sincronizado ({payload.get('tickets', 0)} tickets)",
                                text_color="#0062FF",
                            )
                    elif tipo == "NUEVO_MENSAJE_CHAT" and isinstance(payload, dict):
                        if hasattr(self, "lbl_barra_evento"):
                            self.lbl_barra_evento.configure(
                                text=f"Chat {payload.get('ticket_codigo', '')}: {payload.get('autor_nombre', '')}",
                                text_color="#0062FF",
                            )

                    if self.vista_tickets:
                        self.vista_tickets.refrescar_por_red()
                        if hasattr(self.vista_tickets, "refrescar_chat_ticket_actual"):
                            self.vista_tickets.refrescar_chat_ticket_actual()
                    if self.vista_dashboard and self.vista_dashboard.winfo_ismapped():
                        self.vista_dashboard.actualizar_dashboard_asincrono()
                    if self.vista_informes:
                        self.vista_informes.cargar_historial_reportes()
        except queue.Empty:
            pass

        self.after(400, self._procesar_cola_eventos_gui)

    def _al_cerrar_aplicacion(self) -> None:
        self.coordinador.detener_hilos()
        self.gestor_servidor_tcp.detener()
        self.destroy()
