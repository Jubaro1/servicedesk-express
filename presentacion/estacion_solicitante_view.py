"""
Portal del Trabajador / Solicitante — Estilo Web Dashboard Minimalista (Modo Claro)
Inspirado en Rideway v1.0:
- Barra lateral blanca con cabecera azul (#0062FF), avatar circular con iniciales y navegación limpia.
- Barra superior blanca con estado de conexión en tiempo real.
- 4 tarjetas KPI blancas minimalistas con números centrados.
- Dos tarjetas principales blancas: izquierda para crear solicitud y derecha para ver el estado y respuesta técnica.
- Cero emojis y amplio espacio en blanco.
"""

import socket
from tkinter import ttk
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from modelos.entidades import Usuario, Ticket, ActivoTecnologico
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion.chatbot_claro_popup import VentanaChatbotClaroPopup
from presentacion.tema import (
    PALETA,
    AvatarMinimalistaCanvas,
    EncabezadoSeccionMinimalista,
    TarjetaKPIMinimalista,
    aplicar_estilo_treeview,
)


class VentanaComputador2Solicitante:
    def __init__(
        self,
        root_window,
        host_servidor: str = "127.0.0.1",
        puerto_servidor: int = 7002,
        numero_terminal: int = 1,
    ):
        self.win = root_window
        ctk.set_appearance_mode("Light")
        self.numero_terminal = numero_terminal
        hostname_pc = socket.gethostname()
        self.nodo_id = f"Cliente-{numero_terminal:02d} ({hostname_pc})"
        self.win.title("ServiceDesk v1.0 — Portal de Solicitudes (Trabajador)")
        self.win.geometry("1260x780")
        self.win.minsize(1060, 660)
        self.win.configure(fg_color=PALETA["bg_app"])

        aplicar_estilo_treeview()

        self.cliente_tcp = ClienteTCPTickets(
            host=host_servidor,
            puerto=puerto_servidor,
            nodo_id=self.nodo_id,
        )
        self.usuario_actual: Optional[Usuario] = None
        self.activos_disponibles: List[ActivoTecnologico] = []
        self.mapa_activos: Dict[str, ActivoTecnologico] = {}
        self.mis_tickets_cache: Dict[str, Ticket] = {}
        self._poll_job_id: Optional[str] = None
        self._popup_chatbot: Optional[VentanaChatbotClaroPopup] = None

        self.win.grid_rowconfigure(0, weight=1)
        self.win.grid_columnconfigure(0, weight=1)

        self.mostrar_login_solicitante()

    # =========================================================================
    # LOGIN MINIMALISTA DEL TRABAJADOR / SOLICITANTE
    # =========================================================================

    def _detener_sondeo_periodico(self) -> None:
        if self._poll_job_id is not None:
            try:
                self.win.after_cancel(self._poll_job_id)
            except Exception:
                pass
            self._poll_job_id = None

    def mostrar_login_solicitante(self) -> None:
        self._detener_sondeo_periodico()
        self.usuario_actual = None
        self._popup_chatbot = None
        for w in self.win.winfo_children():
            w.destroy()

        self.win.grid_rowconfigure(0, weight=0)
        self.win.grid_rowconfigure(1, weight=1)
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_columnconfigure(1, weight=0)

        topbar = ctk.CTkFrame(
            self.win,
            height=60,
            corner_radius=0,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        topbar.grid(row=0, column=0, sticky="ew")

        brand_box = ctk.CTkFrame(topbar, width=240, height=60, corner_radius=0, fg_color="#0062FF")
        brand_box.pack(side="left")
        brand_box.pack_propagate(False)

        ctk.CTkLabel(
            brand_box,
            text="ServiceDesk",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left", padx=(24, 8), pady=14)

        pill_v = ctk.CTkFrame(brand_box, corner_radius=6, fg_color="#3385FF")
        pill_v.pack(side="left", pady=18)
        ctk.CTkLabel(
            pill_v,
            text="v 1.0",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#FFFFFF",
        ).pack(padx=7, pady=1)

        ctk.CTkLabel(
            topbar,
            text=f"Conectado a servidor: {self.cliente_tcp.host}:{self.cliente_tcp.puerto}",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#64748B",
        ).pack(side="right", padx=28)

        card = ctk.CTkFrame(
            self.win,
            width=430,
            corner_radius=12,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        card.grid(row=1, column=0, padx=24, pady=24)

        ctk.CTkLabel(
            card,
            text="Portal de Solicitudes TI",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color="#1E293B",
        ).pack(padx=36, pady=(30, 4))

        ctk.CTkLabel(
            card,
            text="Acceso para trabajadores y solicitantes de soporte",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#64748B",
        ).pack(padx=36, pady=(0, 20))

        ctk.CTkLabel(
            card,
            text="USUARIO",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
            anchor="w",
        ).pack(fill="x", padx=36, pady=(2, 4))
        self.entry_user = ctk.CTkEntry(
            card,
            height=40,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_user.pack(fill="x", padx=36, pady=(0, 12))
        self.entry_user.insert(0, "empleado1")

        ctk.CTkLabel(
            card,
            text="CONTRASEÑA",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
            anchor="w",
        ).pack(fill="x", padx=36, pady=(0, 4))
        self.entry_pass = ctk.CTkEntry(
            card,
            height=40,
            show="•",
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_pass.pack(fill="x", padx=36, pady=(0, 12))
        self.entry_pass.insert(0, "user123")
        self.entry_pass.bind("<Return>", lambda _e: self._iniciar_sesion_remota())

        # Selector discreto de IP del servidor
        red_box = ctk.CTkFrame(card, corner_radius=8, fg_color="#F8FAFC")
        red_box.pack(fill="x", padx=36, pady=(0, 12))

        fila_ip = ctk.CTkFrame(red_box, fg_color="transparent")
        fila_ip.pack(fill="x", padx=12, pady=8)

        ctk.CTkLabel(fila_ip, text="IP Servidor:", font=ctk.CTkFont(size=11), text_color="#64748B").pack(
            side="left", padx=(0, 6)
        )
        self.entry_ip_srv = ctk.CTkEntry(
            fila_ip,
            width=135,
            height=28,
            fg_color="#FFFFFF",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_ip_srv.pack(side="left", padx=(0, 8))
        self.entry_ip_srv.insert(0, self.cliente_tcp.host)

        ctk.CTkButton(
            fila_ip,
            text="Probar Red",
            width=95,
            height=28,
            corner_radius=6,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._probar_conexion_servidor,
        ).pack(side="right")

        self.lbl_error_login = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#F43F5E",
            wraplength=350,
        )
        self.lbl_error_login.pack(padx=36, pady=(0, 6))

        self.btn_entrar = ctk.CTkButton(
            card,
            text="Ingresar al Portal",
            height=42,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._iniciar_sesion_remota,
        )
        self.btn_entrar.pack(fill="x", padx=36, pady=(2, 30))

    def _actualizar_destino_tcp(self) -> None:
        self.cliente_tcp.host = self.entry_ip_srv.get().strip() or "127.0.0.1"

    def _probar_conexion_servidor(self) -> None:
        self._actualizar_destino_tcp()
        try:
            self.cliente_tcp.enviar_texto_simple(f"hola socketserver desde {self.nodo_id}")
            self.lbl_error_login.configure(
                text=f"Conectado correctamente a {self.cliente_tcp.host}",
                text_color="#10B981",
            )
        except Exception:
            self.lbl_error_login.configure(
                text=f"Sin respuesta desde {self.cliente_tcp.host}",
                text_color="#F43F5E",
            )

    def _iniciar_sesion_remota(self) -> None:
        self._actualizar_destino_tcp()
        uname = self.entry_user.get().strip()
        pwd = self.entry_pass.get().strip()

        resp = self.cliente_tcp.enviar_comando_sincrono(
            "LOGIN_REMOTO", {"username": uname, "password": pwd}
        )
        if not resp.get("ok") or not resp.get("usuario"):
            self.lbl_error_login.configure(
                text=resp.get("mensaje", "No fue posible conectar con el servidor."),
                text_color="#F43F5E",
            )
            return

        usuario = Usuario.from_dict(resp["usuario"])
        if usuario.rol != "Usuario solicitante":
            self.lbl_error_login.configure(
                text="Este portal es para trabajadores solicitantes. Ingrese como Técnico en la consola principal.",
                text_color="#F59E0B",
            )
            return

        self.usuario_actual = usuario
        self.cliente_tcp.usuario_activo = usuario.nombre_completo
        self._construir_portal_solicitante()

    # =========================================================================
    # INTERFAZ PRINCIPAL DEL TRABAJADOR / SOLICITANTE (RIDEWAY WEB LAYOUT)
    # =========================================================================

    def _obtener_iniciales(self, nombre: str) -> str:
        partes = [p for p in nombre.split() if p and not p.startswith("(")]
        if len(partes) >= 2:
            return (partes[0][0] + partes[1][0]).upper()
        return (nombre[:2] or "US").upper()

    def _construir_portal_solicitante(self) -> None:
        assert self.usuario_actual is not None
        for w in self.win.winfo_children():
            w.destroy()

        self.win.grid_rowconfigure(0, weight=0)
        self.win.grid_rowconfigure(1, weight=1)
        self.win.grid_columnconfigure(0, weight=0)
        self.win.grid_columnconfigure(1, weight=1)

        # 1. Barra Lateral Blanca estilo Rideway v1.0
        sidebar = ctk.CTkFrame(
            self.win,
            width=230,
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
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left", padx=(20, 8), pady=14)

        pill = ctk.CTkFrame(brand_header, corner_radius=6, fg_color="#3385FF")
        pill.pack(side="left", pady=18)
        ctk.CTkLabel(
            pill,
            text="v 1.0",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#FFFFFF",
        ).pack(padx=7, pady=1)

        perfil_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        perfil_box.pack(fill="x", padx=16, pady=(22, 14))

        iniciales = self._obtener_iniciales(self.usuario_actual.nombre_completo)
        avatar = AvatarMinimalistaCanvas(perfil_box, iniciales=iniciales, diametro=72, bg_parent="#FFFFFF")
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
            wraplength=190,
        ).pack(pady=(0, 2))

        ctk.CTkLabel(
            perfil_box,
            text="Solicitante",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#0062FF",
        ).pack(pady=(0, 12))

        ctk.CTkButton(
            perfil_box,
            text="Actualizar Estado",
            height=34,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self.refrescar_mis_tickets,
        ).pack(fill="x", padx=14)

        ctk.CTkLabel(
            sidebar,
            text="Solicitudes",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#1E293B",
            anchor="w",
        ).pack(fill="x", padx=22, pady=(18, 6))

        btn_activo = ctk.CTkButton(
            sidebar,
            text="   Mis Tickets",
            anchor="w",
            height=38,
            corner_radius=0,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color="#EBF3FF",
            text_color="#0062FF",
            hover_color="#EBF3FF",
            command=self.refrescar_mis_tickets,
        )
        btn_activo.pack(fill="x", pady=1)

        btn_chatbot_nav = ctk.CTkButton(
            sidebar,
            text="   Asistente Virtual TI",
            anchor="w",
            height=38,
            corner_radius=0,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color="transparent",
            text_color="#64748B",
            hover_color="#F1F5F9",
            command=lambda: self.abrir_popup_chatbot(None),
        )
        btn_chatbot_nav.pack(fill="x", pady=1)

        ctk.CTkButton(
            sidebar,
            text="Cerrar Sesión",
            height=34,
            corner_radius=8,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#475569",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self.mostrar_login_solicitante,
        ).pack(side="bottom", fill="x", padx=18, pady=18)

        # 2. Barra Superior Blanca
        topbar = ctk.CTkFrame(
            self.win,
            height=60,
            corner_radius=0,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        topbar.grid(row=0, column=1, sticky="ew")
        topbar.grid_propagate(False)

        ctk.CTkLabel(
            topbar,
            text="Portal de Solicitudes de Soporte TI",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left", padx=24)

        ctk.CTkLabel(
            topbar,
            text=f"Servidor: {self.cliente_tcp.host}:{self.cliente_tcp.puerto}",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#64748B",
        ).pack(side="right", padx=24)

        # 3. Área Principal Gris Claro (#F5F7FB)
        area = ctk.CTkFrame(self.win, fg_color=PALETA["bg_app"], corner_radius=0)
        area.grid(row=1, column=1, sticky="nsew", padx=22, pady=18)
        area.grid_rowconfigure(2, weight=1)
        area.grid_columnconfigure(0, weight=2)
        area.grid_columnconfigure(1, weight=3)

        self.banner_top = EncabezadoSeccionMinimalista(
            area,
            titulo="Mis Solicitudes de Soporte",
            subtitulo="ServiceDesk  |  Asignación automática a técnico disponible",
            etiqueta_derecha="En línea",
        )
        self.banner_top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        fila_kpi = ctk.CTkFrame(area, fg_color="transparent")
        fila_kpi.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        fila_kpi.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.kpi_total = TarjetaKPIMinimalista(
            fila_kpi, "Solicitudes Enviadas", "0", "Total registradas", "#0062FF"
        )
        self.kpi_total.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.kpi_abiertos = TarjetaKPIMinimalista(
            fila_kpi, "En Atención", "0", "Asignadas a técnico", "#0062FF"
        )
        self.kpi_abiertos.grid(row=0, column=1, sticky="nsew", padx=8)

        self.kpi_resueltos = TarjetaKPIMinimalista(
            fila_kpi, "Solicitudes Resueltas", "0", "Con respuesta técnica", "#10B981"
        )
        self.kpi_resueltos.grid(row=0, column=2, sticky="nsew", padx=8)

        self.kpi_sla = TarjetaKPIMinimalista(
            fila_kpi, "Cumplimiento SLA", "100%", "Atención a tiempo", "#0062FF"
        )
        self.kpi_sla.grid(row=0, column=3, sticky="nsew", padx=(8, 0))

        self._construir_formulario_solicitud(area)
        self._construir_panel_mis_tickets(area)

        # Burbuja flotante estilo AI Agent en la esquina inferior derecha de la Vista Empleado
        self.btn_burbuja_chatbot = ctk.CTkButton(
            self.win,
            text="✦  AI agent  |  Chat TI",
            width=190,
            height=42,
            corner_radius=21,
            fg_color="#1E6BFF",
            hover_color="#1554D1",
            border_width=2,
            border_color="#FFFFFF",
            text_color="#FFFFFF",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self.abrir_popup_chatbot(None),
        )
        self.btn_burbuja_chatbot.place(relx=1.0, rely=1.0, x=-28, y=-20, anchor="se")

        self._cargar_activos_desde_servidor()
        self.refrescar_mis_tickets()
        self._iniciar_sondeo_periodico()

    def abrir_popup_chatbot(self, ticket_directo: Optional[Ticket] = None) -> None:
        if not self.usuario_actual:
            return
        if self._popup_chatbot is not None and self._popup_chatbot.winfo_exists():
            if ticket_directo is not None:
                self._popup_chatbot.activar_modo_chat_tecnico(
                    ticket_directo,
                    conservar_burbujas_actuales=False,
                )
                self._popup_chatbot.mostrar_popup()
                return
            if self._popup_chatbot.visible:
                self._popup_chatbot.ocultar_popup()
            else:
                self._popup_chatbot.mostrar_popup()
            return

        self._popup_chatbot = VentanaChatbotClaroPopup(
            self.win,
            usuario_actual=self.usuario_actual,
            cliente_tcp=self.cliente_tcp,
            obtener_activos=lambda: self.activos_disponibles,
            obtener_tickets_usuario=lambda: list(self.mis_tickets_cache.values()),
            on_ticket_creado_o_actualizado=self.refrescar_mis_tickets,
            ticket_inicial_chat=ticket_directo,
        )
        self._popup_chatbot.mostrar_popup()

    def abrir_chat_ticket_seleccionado(self) -> None:
        sel = self.tabla_mis_tickets.selection() if hasattr(self, "tabla_mis_tickets") else ()
        if sel:
            t = self.mis_tickets_cache.get(sel[0])
            if t:
                self.abrir_popup_chatbot(ticket_directo=t)
                return
        self.abrir_popup_chatbot(ticket_directo=None)

    def _construir_formulario_solicitud(self, parent) -> None:
        panel = ctk.CTkScrollableFrame(
            parent,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        panel.grid(row=2, column=0, sticky="nsew", padx=(0, 10))

        ctk.CTkLabel(
            panel,
            text="Nueva Solicitud",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#1E293B",
        ).pack(anchor="w", padx=20, pady=(16, 10))

        ctk.CTkLabel(
            panel,
            text="ASUNTO",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
        ).pack(anchor="w", padx=20, pady=(2, 4))

        self.entry_titulo = ctk.CTkEntry(
            panel,
            height=36,
            placeholder_text="Describa brevemente el requerimiento",
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_titulo.pack(fill="x", padx=20, pady=(0, 10))

        fila_combos = ctk.CTkFrame(panel, fg_color="transparent")
        fila_combos.pack(fill="x", padx=20, pady=(0, 10))
        fila_combos.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            fila_combos, text="TIPO DE TICKET", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).grid(row=0, column=0, sticky="w", padx=(0, 6), pady=(0, 4))
        self.combo_categoria = ctk.CTkOptionMenu(
            fila_combos,
            values=["Hardware", "Software", "Redes", "Accesos y Cuentas", "Servidores"],
            height=34,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.combo_categoria.set("Software")
        self.combo_categoria.grid(row=1, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkLabel(
            fila_combos, text="URGENCIA", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).grid(row=0, column=1, sticky="w", padx=(6, 0), pady=(0, 4))
        self.seg_urgencia = ctk.CTkOptionMenu(
            fila_combos,
            values=["Baja", "Media", "Alta"],
            height=34,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            command=lambda _v: self._actualizar_previsualizacion_sla(),
        )
        self.seg_urgencia.set("Media")
        self.seg_urgencia.grid(row=1, column=1, sticky="ew", padx=(6, 0))

        ctk.CTkLabel(
            panel,
            text="EQUIPO O SERVICIO AFECTADO",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
        ).pack(anchor="w", padx=20, pady=(2, 4))

        self.combo_activo = ctk.CTkOptionMenu(
            panel,
            values=["Cargando activos..."],
            height=34,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            command=lambda _v: self._actualizar_previsualizacion_sla(),
        )
        self.combo_activo.pack(fill="x", padx=20, pady=(0, 10))

        self.lbl_preview_sla = ctk.CTkLabel(
            panel,
            text="Prioridad estimada: Media  |  Tiempo máximo SLA: 8 horas",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#0062FF",
        )
        self.lbl_preview_sla.pack(anchor="w", padx=20, pady=(0, 8))

        ctk.CTkLabel(
            panel,
            text="DESCRIPCIÓN",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
        ).pack(anchor="w", padx=20, pady=(0, 4))

        self.txt_descripcion = ctk.CTkTextbox(
            panel,
            height=95,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.txt_descripcion.pack(fill="x", padx=20, pady=(0, 8))

        self.lbl_feedback_form = ctk.CTkLabel(
            panel,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#10B981",
            wraplength=360,
        )
        self.lbl_feedback_form.pack(padx=20, pady=(0, 6))

        self.btn_enviar_ticket = ctk.CTkButton(
            panel,
            text="Enviar Solicitud",
            height=38,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._enviar_ticket_por_socket,
        )
        self.btn_enviar_ticket.pack(fill="x", padx=20, pady=(2, 16))

    def _construir_panel_mis_tickets(self, parent) -> None:
        der = ctk.CTkFrame(
            parent,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        der.grid(row=2, column=1, sticky="nsew", padx=(10, 0))
        der.grid_rowconfigure(1, weight=3)
        der.grid_rowconfigure(2, weight=2)
        der.grid_columnconfigure(0, weight=1)

        barra_top = ctk.CTkFrame(der, fg_color="transparent")
        barra_top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(14, 8))

        ctk.CTkLabel(
            barra_top,
            text="Historial y Estado de Mis Solicitudes",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left")

        ctk.CTkButton(
            barra_top,
            text="Chat con Técnico",
            width=135,
            height=30,
            corner_radius=6,
            fg_color="#EBF3FF",
            hover_color="#DBEAFE",
            border_width=1,
            border_color="#BFDBFE",
            text_color="#0062FF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.abrir_chat_ticket_seleccionado,
        ).pack(side="right")

        cols = ("codigo", "titulo", "prioridad", "estado", "sla", "tecnico")
        self.tabla_mis_tickets = ttk.Treeview(
            der,
            columns=cols,
            show="headings",
            style="ServiceDesk.Treeview",
        )
        for cid, txt, w, al in [
            ("codigo", "CÓDIGO", 80, "center"),
            ("titulo", "ASUNTO", 210, "w"),
            ("prioridad", "PRIORIDAD", 80, "center"),
            ("estado", "ESTADO", 90, "center"),
            ("sla", "SLA", 85, "center"),
            ("tecnico", "TÉCNICO ASIGNADO", 150, "w"),
        ]:
            self.tabla_mis_tickets.heading(cid, text=txt)
            self.tabla_mis_tickets.column(cid, width=w, anchor=al)

        self.tabla_mis_tickets.tag_configure("sla_a_tiempo", foreground="#1E293B")
        self.tabla_mis_tickets.tag_configure("sla_por_vencer", foreground="#D97706")
        self.tabla_mis_tickets.tag_configure("sla_vencido", foreground="#E11D48")

        scroll = ttk.Scrollbar(der, orient="vertical", command=self.tabla_mis_tickets.yview)
        self.tabla_mis_tickets.configure(yscrollcommand=scroll.set)

        self.tabla_mis_tickets.grid(row=1, column=0, sticky="nsew", padx=(16, 0), pady=(0, 8))
        scroll.grid(row=1, column=1, sticky="ns", padx=(0, 14), pady=(0, 8))
        self.tabla_mis_tickets.bind("<<TreeviewSelect>>", self._al_seleccionar_mi_ticket)

        panel_solucion = ctk.CTkFrame(der, corner_radius=8, fg_color="#F8FAFC")
        panel_solucion.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=16, pady=(0, 14))

        self.lbl_detalle_sel = ctk.CTkLabel(
            panel_solucion,
            text="Seleccione una solicitud para consultar la respuesta técnica",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#0062FF",
        )
        self.lbl_detalle_sel.pack(anchor="w", padx=14, pady=(10, 4))

        self.txt_respuesta_tecnica = ctk.CTkTextbox(
            panel_solucion,
            height=90,
            corner_radius=6,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.txt_respuesta_tecnica.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.txt_respuesta_tecnica.configure(state="disabled")

    def _cargar_activos_desde_servidor(self) -> None:
        def _al_recibir(resp: Dict[str, Any]):
            def _gui():
                if not self.usuario_actual or not self.win.winfo_exists():
                    return
                if not resp.get("ok"):
                    self.combo_activo.configure(values=["Reintentando conexión..."])
                    self.combo_activo.set("Reintentando conexión...")
                    self.lbl_feedback_form.configure(
                        text=resp.get("mensaje", "No se pudieron cargar los activos. Reintentando..."),
                        text_color="#F59E0B",
                    )
                    self.win.after(2500, self._cargar_activos_desde_servidor)
                    return

                self.lbl_feedback_form.configure(text="")
                categorias = resp.get("categorias", [])
                if categorias:
                    self.combo_categoria.configure(values=categorias)
                    self.combo_categoria.set(categorias[0])

                lista = [ActivoTecnologico.from_dict(d) for d in resp.get("activos", [])]
                self.activos_disponibles = lista
                self.mapa_activos = {
                    f"{a.codigo_inventario} · {a.nombre}": a for a in lista
                }
                opciones = list(self.mapa_activos.keys()) or ["Sin activos disponibles"]
                self.combo_activo.configure(values=opciones)
                self.combo_activo.set(opciones[0])
                self._actualizar_previsualizacion_sla()

            try:
                if self.win.winfo_exists():
                    self.win.after(0, _gui)
            except Exception:
                pass

        self.cliente_tcp.enviar_comando_asincrono("LISTAR_ACTIVOS", {}, _al_recibir)

    def _actualizar_previsualizacion_sla(self) -> None:
        llave = self.combo_activo.get()
        activo = self.mapa_activos.get(llave)
        crit = activo.criticidad if activo else "Media"
        urg = self.seg_urgencia.get()
        imp = "Alto" if urg == "Alta" else ("Medio" if urg == "Media" else "Bajo")

        def _al_recibir(resp: Dict[str, Any]):
            def _gui():
                if not resp.get("ok"):
                    return
                prio = resp.get("prioridad", "Media")
                horas = resp.get("horas_limite", 8.0)
                self.lbl_preview_sla.configure(
                    text=f"Prioridad asignada: {prio}  |  Tiempo máximo SLA: {horas:.0f} horas"
                )

            self.win.after(0, _gui)

        self.cliente_tcp.enviar_comando_asincrono(
            "PREVISUALIZAR_SLA",
            {"impacto": imp, "urgencia": urg, "criticidad_activo": crit},
            _al_recibir,
        )

    def _limpiar_formulario(self) -> None:
        self.entry_titulo.delete(0, "end")
        self.txt_descripcion.delete("1.0", "end")
        self.seg_urgencia.set("Media")
        self._actualizar_previsualizacion_sla()

    def _enviar_ticket_por_socket(self) -> None:
        assert self.usuario_actual is not None
        titulo = self.entry_titulo.get().strip()
        descripcion = self.txt_descripcion.get("1.0", "end").strip()
        categoria = self.combo_categoria.get()
        activo = self.mapa_activos.get(self.combo_activo.get())
        urg = self.seg_urgencia.get()
        imp = "Alto" if urg == "Alta" else ("Medio" if urg == "Media" else "Bajo")

        if not titulo or not descripcion:
            self.lbl_feedback_form.configure(
                text="Complete el asunto y la descripción de la solicitud.",
                text_color="#F43F5E",
            )
            return

        if len(titulo) > 150:
            self.lbl_feedback_form.configure(
                text="El asunto no debe superar los 150 caracteres.",
                text_color="#F43F5E",
            )
            return

        if not activo:
            self.lbl_feedback_form.configure(
                text="Seleccione un equipo o servicio válido.",
                text_color="#F43F5E",
            )
            return

        self.btn_enviar_ticket.configure(state="disabled", text="Enviando...")
        datos = {
            "titulo": titulo,
            "descripcion": descripcion,
            "categoria": categoria,
            "activo_id": activo.id,
            "solicitante_id": self.usuario_actual.id,
            "solicitante_nombre": self.usuario_actual.nombre_completo,
            "impacto": imp,
            "urgencia": urg,
        }

        def _al_terminar(resp: Dict[str, Any]):
            def _gui():
                self.btn_enviar_ticket.configure(state="normal", text="Enviar Solicitud")
                if not resp.get("ok"):
                    self.lbl_feedback_form.configure(
                        text=resp.get("mensaje", "No fue posible registrar la solicitud."),
                        text_color="#F43F5E",
                    )
                    return

                t_creado = resp.get("ticket", {})
                cod = t_creado.get("codigo", "TCK")
                tec = (t_creado.get("tecnico_nombre", "Soporte") or "Soporte").split("(")[0].strip()
                self._limpiar_formulario()
                self.lbl_feedback_form.configure(
                    text=f"Solicitud {cod} asignada automáticamente a {tec}.",
                    text_color="#10B981",
                )
                self.refrescar_mis_tickets()

            self.win.after(0, _gui)

        self.cliente_tcp.enviar_comando_asincrono("CREAR_TICKET", datos, _al_terminar)

    def _iniciar_sondeo_periodico(self) -> None:
        self._detener_sondeo_periodico()
        self._poll_job_id = self.win.after(2500, self._ejecutar_sondeo)

    def _ejecutar_sondeo(self) -> None:
        if not self.usuario_actual:
            return
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return
        self.refrescar_mis_tickets()
        self._poll_job_id = self.win.after(2500, self._ejecutar_sondeo)

    def refrescar_mis_tickets(self) -> None:
        if not self.usuario_actual:
            return

        def _al_recibir(resp: Dict[str, Any]):
            try:
                if self.win.winfo_exists():
                    self.win.after(0, lambda: self._pintar_mis_tickets(resp))
            except Exception:
                pass

        self.cliente_tcp.enviar_comando_asincrono(
            "LISTAR_TICKETS",
            {"solicitante_id": self.usuario_actual.id},
            _al_recibir,
        )

    def _pintar_mis_tickets(self, resp: Dict[str, Any]) -> None:
        if not hasattr(self, "tabla_mis_tickets") or not self.tabla_mis_tickets.winfo_exists():
            return

        if not resp.get("ok"):
            self.banner_top.actualizar_textos(etiqueta_derecha="Sin conexión")
            return

        self.banner_top.actualizar_textos(etiqueta_derecha="Sincronizado")

        sel_anterior = self.tabla_mis_tickets.selection()
        id_seleccionado = sel_anterior[0] if sel_anterior else None

        for item in self.tabla_mis_tickets.get_children():
            self.tabla_mis_tickets.delete(item)
        self.mis_tickets_cache.clear()

        lista = [Ticket.from_dict(d) for d in resp.get("tickets", [])]
        abiertos = sum(1 for t in lista if t.estado in ("Abierto", "Asignado", "En Proceso"))
        resueltos = sum(1 for t in lista if t.estado in ("Resuelto", "Cerrado"))
        vencidos = sum(1 for t in lista if t.estado_sla == "Vencido")
        total = len(lista)
        cumpl = round(((total - vencidos) / total) * 100.0, 1) if total > 0 else 100.0

        self.kpi_total.actualizar(str(total), "Total registradas")
        self.kpi_abiertos.actualizar(str(abiertos), "En atención por técnico")
        self.kpi_resueltos.actualizar(str(resueltos), "Casos finalizados")
        self.kpi_sla.actualizar(f"{cumpl}%", "Atención a tiempo")

        for t in lista:
            self.mis_tickets_cache[t.id] = t
            tag = (
                "sla_vencido"
                if t.estado_sla == "Vencido"
                else ("sla_por_vencer" if t.estado_sla == "Por vencer" else "sla_a_tiempo")
            )
            self.tabla_mis_tickets.insert(
                "",
                "end",
                iid=t.id,
                values=(
                    t.codigo,
                    t.titulo,
                    t.prioridad,
                    t.estado,
                    t.estado_sla,
                    (t.tecnico_nombre or "Asignado").split("(")[0].strip(),
                ),
                tags=(tag,),
            )

        if id_seleccionado and id_seleccionado in self.mis_tickets_cache:
            self.tabla_mis_tickets.selection_set(id_seleccionado)
            self._mostrar_detalle_mi_ticket(self.mis_tickets_cache[id_seleccionado])
        elif lista:
            primero = lista[0]
            self.tabla_mis_tickets.selection_set(primero.id)
            self._mostrar_detalle_mi_ticket(primero)
        else:
            self.lbl_detalle_sel.configure(
                text="Seleccione una solicitud para consultar la respuesta técnica",
            )
            self.txt_respuesta_tecnica.configure(state="normal")
            self.txt_respuesta_tecnica.delete("1.0", "end")
            self.txt_respuesta_tecnica.configure(state="disabled")

        if (
            self._popup_chatbot is not None
            and self._popup_chatbot.winfo_exists()
            and self._popup_chatbot.ticket_chat_activo is not None
        ):
            tid_act = str(self._popup_chatbot.ticket_chat_activo.id)
            if tid_act in self.mis_tickets_cache:
                self._popup_chatbot.actualizar_estado_ticket_en_vivo(self.mis_tickets_cache[tid_act])

    def _al_seleccionar_mi_ticket(self, _event=None) -> None:
        sel = self.tabla_mis_tickets.selection()
        if not sel:
            return
        t = self.mis_tickets_cache.get(sel[0])
        if t:
            self._mostrar_detalle_mi_ticket(t)

    def _mostrar_detalle_mi_ticket(self, t: Ticket) -> None:
        self.lbl_detalle_sel.configure(
            text=f"{t.codigo}  —  Estado: {t.estado}  |  SLA: {t.estado_sla} ({t.horas_transcurridas:.1f}h de {t.horas_limite_sla:.0f}h)",
        )

        nota = t.notas_solucion or "El técnico asignado está revisando su solicitud."
        info = (
            f"Activo: {t.activo_nombre}\n"
            f"Técnico Asignado: {t.tecnico_nombre}\n"
            f"Fecha de Solicitud: {t.fecha_creacion}\n\n"
            f"Respuesta Técnica:\n{nota}"
        )
        self.txt_respuesta_tecnica.configure(state="normal")
        self.txt_respuesta_tecnica.delete("1.0", "end")
        self.txt_respuesta_tecnica.insert("1.0", info)
        self.txt_respuesta_tecnica.configure(state="disabled")
