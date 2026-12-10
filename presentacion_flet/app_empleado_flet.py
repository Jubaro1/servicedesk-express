"""
Portal del Empleado / Usuario Solicitante — Estilo Minimalista Shopify / Tipi Inbox (Flet)
- Login limpio centrado de 1 columna (inspirado en la imagen de referencia) con campo IP y 'Probar Red'.
- Estructura tipo Shopify Admin + Tipi Shared Inbox:
  * Barra superior oscura compacta con buscador central y botón de Modo Claro/Oscuro.
  * Menú lateral izquierdo minimalista con etiquetas claras.
  * Tarjeta izquierda limpia para 'Nueva Solicitud' (con selector de Equipo/Activo y SLA en vivo).
  * Tabla derecha estilo Tipi Inbox para 'Mis Solicitudes' con pestañas ('Todas', 'Activas', 'Resueltas')
    y acceso directo al chat por ticket.
  * Botón flotante 'AI agent | Chat TI' en la esquina inferior derecha con historial en Firebase.
"""

import asyncio
from typing import List, Optional, Dict
import flet as ft

from modelos.entidades import Usuario, ActivoTecnologico, Ticket
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion_flet.tema_flet import (
    PALETA_FLET,
    sombra_suave,
    obtener_tema_usuario,
    guardar_tema_usuario,
    aplicar_tema_paleta,
    es_modo_oscuro,
    crear_boton_pildora,
    crear_boton_neutro,
    crear_badge_estado,
    obtener_iniciales,
)
from presentacion_flet.chatbot_flet import ChatbotFlotanteFlet


class AppEmpleadoFlet:
    def __init__(
        self,
        page: ft.Page,
        host_servidor: str = "127.0.0.1",
        puerto_servidor: int = 7002,
        numero_terminal: int = 2,
    ):
        self.page = page
        self.host_servidor = host_servidor
        self.puerto_servidor = puerto_servidor
        self.numero_terminal = numero_terminal
        self.cliente_tcp = ClienteTCPTickets(host=self.host_servidor, puerto=self.puerto_servidor)

        self.usuario_actual: Optional[Usuario] = None
        self.activos_remotos: List[ActivoTecnologico] = []
        self.tickets_remotos: List[Ticket] = []
        self._ultima_firma_tickets: Optional[tuple] = None
        self.tab_filtro: str = "Todas"  # "Todas", "Activas", "Resueltas"
        self.filtro_texto: str = ""
        self._sondeo_activo: bool = False
        self._chatbot: Optional[ChatbotFlotanteFlet] = None

        self._configurar_pagina()
        self._mostrar_login()

    def _configurar_pagina(self) -> None:
        self.page.title = "ServiceDesk Express · Portal del Empleado"
        aplicar_tema_paleta(obtener_tema_usuario("empleado1"), self.page)
        self.page.padding = 0
        self.page.theme = ft.Theme(
            color_scheme_seed=PALETA_FLET["ocean"],
            font_family="Segoe UI",
        )
        self.page.window.width = 1320
        self.page.window.height = 820
        self.page.window.min_width = 1040
        self.page.window.min_height = 660

        def _al_cerrar(_e):
            self._sondeo_activo = False
            if self._chatbot:
                self._chatbot._sondeo_activo = False

        self.page.on_close = _al_cerrar

    def _snack(self, mensaje: str, error: bool = False) -> None:
        sb = ft.SnackBar(
            content=ft.Text(mensaje, color="#FFFFFF", size=13, weight=ft.FontWeight.W_500),
            bgcolor=PALETA_FLET["danger"] if error else PALETA_FLET["ocean"],
            duration=2800,
        )
        self.page.show_dialog(sb)

    # =========================================================================
    # LOGIN MINIMALISTA CENTRADO (ESTILO IMAGEN 5 - SIN ACCESOS DIRECTOS)
    # =========================================================================
    def _mostrar_login(self) -> None:
        self._sondeo_activo = False
        self._ultima_firma_tickets = None
        if self._chatbot:
            self._chatbot._sondeo_activo = False
            self._chatbot = None

        self.page.controls.clear()

        txt_user = ft.TextField(
            hint_text="Username",
            border=ft.InputBorder.NONE,
            color="#1F2937",
            hint_style=ft.TextStyle(color="#6B7280", size=13),
            text_size=13,
            expand=True,
            autofocus=True,
        )
        txt_pass = ft.TextField(
            hint_text="Password",
            password=True,
            can_reveal_password=True,
            border=ft.InputBorder.NONE,
            color="#1F2937",
            hint_style=ft.TextStyle(color="#6B7280", size=13),
            text_size=13,
            expand=True,
        )
        txt_ip = ft.TextField(
            hint_text="IP Servidor",
            value=self.host_servidor,
            border=ft.InputBorder.NONE,
            color="#1F2937",
            hint_style=ft.TextStyle(color="#6B7280", size=12),
            text_size=12,
            expand=True,
        )
        lbl_estado_red = ft.Text(
            f"Servidor TCP {self.host_servidor}:{self.puerto_servidor}",
            size=11,
            color="#BFDBFE",
        )
        lbl_error = ft.Text("", size=12, color="#FCA5A5", weight=ft.FontWeight.W_600)

        def _campo_icono(icono: ft.IconData, field: ft.TextField, alto: int = 44) -> ft.Container:
            return ft.Container(
                height=alto,
                bgcolor="#E5E7EB",
                border_radius=ft.BorderRadius.all(6),
                padding=ft.Padding.symmetric(horizontal=12),
                content=ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(icono, size=18, color="#374151"),
                        ft.Container(width=1, height=18, bgcolor="#9CA3AF"),
                        field,
                    ],
                ),
            )

        async def _probar_red_async() -> None:
            ip = (txt_ip.value or "127.0.0.1").strip() or "127.0.0.1"
            self.host_servidor = ip
            self.cliente_tcp = ClienteTCPTickets(host=ip, puerto=self.puerto_servidor)
            lbl_estado_red.value = f"Probando conexión con {ip}:{self.puerto_servidor}..."
            lbl_estado_red.color = "#E0F2FE"
            self.page.update()

            try:
                resp_txt = await asyncio.to_thread(
                    self.cliente_tcp.enviar_texto_simple,
                    "hola socketserver",
                )
                ok = isinstance(resp_txt, str) and resp_txt.strip().startswith("OK:")
                if ok:
                    lbl_estado_red.value = f"En línea ({ip}:{self.puerto_servidor}) -> {resp_txt.strip()}"
                    lbl_estado_red.color = "#6EE7B7"
                    self._snack(f"Servidor TI en línea ({ip}:{self.puerto_servidor})")
                else:
                    lbl_estado_red.value = f"Respuesta inesperada: {resp_txt}"
                    lbl_estado_red.color = "#FCA5A5"
                    self._snack("Respuesta inesperada del servidor.", error=True)
            except Exception as exc:
                lbl_estado_red.value = f"Sin respuesta en {ip}:{self.puerto_servidor}"
                lbl_estado_red.color = "#FCA5A5"
                self._snack(f"No se pudo conectar a {ip}:{self.puerto_servidor} ({exc})", error=True)
            self.page.update()

        async def _iniciar_sesion_async() -> None:
            ip = (txt_ip.value or "127.0.0.1").strip() or "127.0.0.1"
            self.host_servidor = ip
            self.cliente_tcp = ClienteTCPTickets(host=ip, puerto=self.puerto_servidor)

            user = (txt_user.value or "").strip()
            pwd = (txt_pass.value or "").strip()
            if not user or not pwd:
                lbl_error.value = "Ingresa tu usuario y contraseña."
                self.page.update()
                return

            lbl_error.value = "Autenticando..."
            lbl_error.color = "#E0F2FE"
            self.page.update()

            resp = await asyncio.to_thread(
                self.cliente_tcp.enviar_comando_sincrono,
                "LOGIN_REMOTO",
                {"username": user, "password": pwd},
            )
            if not resp.get("ok"):
                lbl_error.value = resp.get("mensaje", "Credenciales inválidas o servidor desconectado.")
                lbl_error.color = "#FCA5A5"
                self.page.update()
                return

            u_dict = resp.get("usuario") or {}
            usuario = Usuario.from_dict(u_dict)
            if usuario.rol != "Usuario solicitante":
                lbl_error.value = "Acceso exclusivo para empleados solicitantes."
                lbl_error.color = "#FCA5A5"
                self.page.update()
                return

            self.usuario_actual = usuario
            aplicar_tema_paleta(obtener_tema_usuario(usuario.username), self.page)
            self._construir_shell_portal()
            await self._refrescar_datos_async(silencioso=True)
            self._sondeo_activo = True
            self.page.run_task(self._bucle_sondeo_async)

        txt_user.on_submit = lambda _e: self.page.run_task(_iniciar_sesion_async)
        txt_pass.on_submit = lambda _e: self.page.run_task(_iniciar_sesion_async)

        tarjeta_login = ft.Container(
            width=410,
            bgcolor=PALETA_FLET["login_card"],
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.symmetric(horizontal=36, vertical=32),
            shadow=sombra_suave(20, 6, 0.18),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                tight=True,
                spacing=13,
                controls=[
                    ft.Icon(ft.Icons.GROUPS_OUTLINED, size=68, color="#FFFFFF"),
                    ft.Text(
                        "ServiceDesk · Portal Empleado",
                        size=15,
                        weight=ft.FontWeight.W_600,
                        color="#E0F2FE",
                    ),
                    _campo_icono(ft.Icons.PERSON_OUTLINE_ROUNDED, txt_user),
                    _campo_icono(ft.Icons.LOCK_OUTLINE_ROUNDED, txt_pass),
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                expand=True,
                                content=_campo_icono(ft.Icons.LAN_OUTLINED, txt_ip, alto=38),
                            ),
                            ft.Container(
                                height=38,
                                bgcolor=PALETA_FLET["mint"],
                                border_radius=ft.BorderRadius.all(6),
                                padding=ft.Padding.symmetric(horizontal=12),
                                alignment=ft.Alignment.CENTER,
                                ink=True,
                                on_click=lambda _e: self.page.run_task(_probar_red_async),
                                content=ft.Text("Probar Red", size=12, weight=ft.FontWeight.W_600, color="#FFFFFF"),
                            ),
                        ],
                    ),
                    lbl_estado_red,
                    lbl_error,
                    ft.Container(
                        width=338,
                        height=42,
                        bgcolor=PALETA_FLET["login_btn"],
                        border_radius=ft.BorderRadius.all(6),
                        alignment=ft.Alignment.CENTER,
                        ink=True,
                        on_click=lambda _e: self.page.run_task(_iniciar_sesion_async),
                        content=ft.Text("LOGIN", size=14, weight=ft.FontWeight.W_600, color="#FFFFFF"),
                    ),
                ],
            ),
        )

        self.page.add(
            ft.Container(
                expand=True,
                bgcolor=PALETA_FLET["login_bg"],
                alignment=ft.Alignment.CENTER,
                content=tarjeta_login,
            )
        )
        self.page.update()

    def _alternar_tema_usuario(self, _e=None) -> None:
        nuevo_modo = "claro" if es_modo_oscuro() else "oscuro"
        clave_u = self.usuario_actual.username if self.usuario_actual else "empleado1"
        guardar_tema_usuario(clave_u, nuevo_modo)
        aplicar_tema_paleta(nuevo_modo, self.page)
        if self.usuario_actual:
            self._construir_shell_portal(reutilizar_chatbot=True)
            self._actualizar_kpis()
            self._renderizar_lista_tickets(actualizar=False)
            self.page.update()
        else:
            self._mostrar_login()

    # =========================================================================
    # SHELL PRINCIPAL ESTILO SHOPIFY / TIPI (TOPBAR OSCURA + SIDEBAR + TABLA)
    # =========================================================================
    def _construir_shell_portal(self, reutilizar_chatbot: bool = False) -> None:
        self.page.controls.clear()

        if not reutilizar_chatbot or self._chatbot is None:
            self._chatbot = ChatbotFlotanteFlet(
                page=self.page,
                usuario_actual=self.usuario_actual,
                cliente_tcp=self.cliente_tcp,
                obtener_activos=lambda: list(self.activos_remotos),
                obtener_tickets_usuario=lambda: list(self.tickets_remotos),
                on_ticket_creado=lambda: self.page.run_task(self._refrescar_datos_async, True),
            )
        else:
            self._chatbot.aplicar_tema_en_vivo()

        self.txt_buscar_top = ft.TextField(
            hint_text="Buscar mis solicitudes por código, asunto o estado...",
            value=self.filtro_texto,
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            border=ft.InputBorder.NONE,
            color=PALETA_FLET["topbar_text"],
            hint_style=ft.TextStyle(color="#9CA3AF", size=12),
            text_size=12,
            height=34,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=0),
            on_change=self._al_buscar_topbar,
        )

        topbar = ft.Container(
            height=48,
            bgcolor=PALETA_FLET["topbar_bg"],
            padding=ft.Padding.symmetric(horizontal=16),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=26,
                                height=26,
                                border_radius=ft.BorderRadius.all(6),
                                bgcolor=PALETA_FLET["ocean"],
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.SUPPORT_AGENT_ROUNDED, size=16, color="#FFFFFF"),
                            ),
                            ft.Text(
                                "ServiceDesk",
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=PALETA_FLET["topbar_text"],
                            ),
                        ],
                    ),
                    ft.Container(
                        width=420,
                        height=32,
                        bgcolor=PALETA_FLET["topbar_input"],
                        border_radius=ft.BorderRadius.all(8),
                        alignment=ft.Alignment.CENTER_LEFT,
                        content=self.txt_buscar_top,
                    ),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.LIGHT_MODE_ROUNDED if es_modo_oscuro() else ft.Icons.DARK_MODE_ROUNDED,
                                icon_color=PALETA_FLET["topbar_text"],
                                icon_size=18,
                                tooltip="Cambiar a Modo Claro" if es_modo_oscuro() else "Cambiar a Modo Oscuro",
                                on_click=self._alternar_tema_usuario,
                            ),
                            ft.Container(
                                bgcolor=PALETA_FLET["topbar_input"],
                                border_radius=ft.BorderRadius.all(14),
                                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Container(
                                            width=20,
                                            height=20,
                                            border_radius=ft.BorderRadius.all(10),
                                            bgcolor=PALETA_FLET["ocean"],
                                            alignment=ft.Alignment.CENTER,
                                            content=ft.Text(
                                                obtener_iniciales(self.usuario_actual.nombre_completo),
                                                size=9,
                                                weight=ft.FontWeight.BOLD,
                                                color="#FFFFFF",
                                            ),
                                        ),
                                        ft.Text(
                                            self.usuario_actual.nombre_completo.split()[0],
                                            size=12,
                                            color=PALETA_FLET["topbar_text"],
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    ),
                ],
            ),
        )

        sidebar = ft.Container(
            width=195,
            bgcolor=PALETA_FLET["sidebar_bg"],
            border=ft.Border.only(right=ft.BorderSide(1, PALETA_FLET["border"])),
            padding=ft.Padding.symmetric(horizontal=10, vertical=14),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Container(
                                height=36,
                                bgcolor=PALETA_FLET["sidebar_active_bg"],
                                border_radius=ft.BorderRadius.all(8),
                                padding=ft.Padding.symmetric(horizontal=10),
                                content=ft.Row(
                                    spacing=10,
                                    controls=[
                                        ft.Icon(ft.Icons.INBOX_ROUNDED, size=18, color=PALETA_FLET["sidebar_text"]),
                                        ft.Text(
                                            "Mis Solicitudes",
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            color=PALETA_FLET["sidebar_text"],
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Container(
                                height=34,
                                border_radius=ft.BorderRadius.all(8),
                                padding=ft.Padding.symmetric(horizontal=10),
                                ink=True,
                                on_click=self._alternar_tema_usuario,
                                content=ft.Row(
                                    spacing=10,
                                    controls=[
                                        ft.Icon(
                                            ft.Icons.LIGHT_MODE_OUTLINED if es_modo_oscuro() else ft.Icons.DARK_MODE_OUTLINED,
                                            size=17,
                                            color=PALETA_FLET["sidebar_muted"],
                                        ),
                                        ft.Text(
                                            "Modo Claro" if es_modo_oscuro() else "Modo Oscuro",
                                            size=12,
                                            color=PALETA_FLET["sidebar_text"],
                                        ),
                                    ],
                                ),
                            ),
                            ft.Container(
                                height=34,
                                border_radius=ft.BorderRadius.all(8),
                                padding=ft.Padding.symmetric(horizontal=10),
                                ink=True,
                                on_click=lambda _e: self._mostrar_login(),
                                content=ft.Row(
                                    spacing=10,
                                    controls=[
                                        ft.Icon(ft.Icons.LOGOUT_ROUNDED, size=17, color=PALETA_FLET["sidebar_muted"]),
                                        ft.Text("Cerrar sesión", size=12, color=PALETA_FLET["sidebar_text"]),
                                    ],
                                ),
                            ),
                        ],
                    ),
                ],
            ),
        )

        self._inicializar_controles_portal()

        self.contenido_principal = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["canvas"],
            padding=ft.Padding.symmetric(horizontal=24, vertical=18),
            content=self._vista_portal_ctrl,
        )

        # Botón flotante "✦ AI agent | Chat TI" en esquina inferior derecha
        btn_fab_chat = ft.Container(
            bgcolor=PALETA_FLET["ai_blue"],
            border_radius=ft.BorderRadius.all(22),
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            shadow=sombra_suave(14, 4, 0.18),
            ink=True,
            on_click=lambda _e: self._chatbot.alternar() if self._chatbot else None,
            content=ft.Row(
                spacing=8,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.AUTO_AWESOME_ROUNDED, size=16, color="#FFFFFF"),
                    ft.Text("AI agent  |  Chat TI", size=12, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                ],
            ),
        )

        stack_raiz = ft.Stack(
            expand=True,
            controls=[
                ft.Column(
                    spacing=0,
                    expand=True,
                    controls=[
                        topbar,
                        ft.Row(
                            spacing=0,
                            expand=True,
                            controls=[sidebar, self.contenido_principal],
                        ),
                    ],
                ),
                ft.Container(
                    right=24,
                    bottom=68,
                    content=self._chatbot.tarjeta,
                ),
                ft.Container(
                    right=24,
                    bottom=18,
                    content=btn_fab_chat,
                ),
            ],
        )

        self.page.add(stack_raiz)
        self.page.update()

    def _al_buscar_topbar(self, e) -> None:
        self.filtro_texto = (e.control.value or "").strip()
        self._renderizar_lista_tickets(actualizar=True)

    # =========================================================================
    # CONTROLES DEL PORTAL (FORMULARIO COMPACTO + TABLA INBOX)
    # =========================================================================
    def _inicializar_controles_portal(self) -> None:
        self.lbl_kpi_resumen = ft.Text(
            "0 enviadas · 0 activas · 0 resueltas · SLA 100%",
            size=12,
            color=PALETA_FLET["text_muted"],
        )

        # Controles de formulario "Nueva Solicitud"
        self.txt_asunto = ft.TextField(
            label="Asunto",
            hint_text="Ej: Mi laptop no conecta al Wi-Fi",
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            dense=True,
        )
        self.dd_tipo = ft.Dropdown(
            label="Categoría",
            value="Software",
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            dense=True,
            expand=True,
            options=[
                ft.dropdown.Option("Software"),
                ft.dropdown.Option("Hardware"),
                ft.dropdown.Option("Redes"),
                ft.dropdown.Option("Servidores"),
                ft.dropdown.Option("Accesos y Cuentas"),
            ],
            on_select=lambda _e: self.page.run_task(self._actualizar_preview_sla_async),
        )
        self.dd_urgencia = ft.Dropdown(
            label="Urgencia",
            value="Media",
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            dense=True,
            expand=True,
            options=[
                ft.dropdown.Option("Baja"),
                ft.dropdown.Option("Media"),
                ft.dropdown.Option("Alta"),
                ft.dropdown.Option("Crítica"),
            ],
            on_select=lambda _e: self.page.run_task(self._actualizar_preview_sla_async),
        )

        opciones_iniciales_activos = (
            [
                ft.dropdown.Option(
                    key=str(a.id),
                    text=f"{a.codigo_inventario} · {a.nombre}",
                )
                for a in self.activos_remotos
            ]
            if self.activos_remotos
            else [
                ft.dropdown.Option(key="1", text="ACT-0001 · Servidor Principal Campus Virtual"),
                ft.dropdown.Option(key="2", text="ACT-0002 · Firewall Perimetral FortiGate 100F"),
                ft.dropdown.Option(key="3", text="ACT-0003 · Cluster Base de Datos Académica"),
                ft.dropdown.Option(key="4", text="ACT-0004 · Switch Core Laboratorio Sistemas 204"),
                ft.dropdown.Option(key="5", text="ACT-0005 · Estación de Trabajo Nómina PC-018"),
                ft.dropdown.Option(key="6", text="ACT-0006 · Impresora Multifuncional Admisiones"),
            ]
        )
        valor_inicial_activo = str(self.activos_remotos[0].id) if self.activos_remotos else "1"

        self.dd_activo = ft.Dropdown(
            label="Equipo / Activo afectado",
            value=valor_inicial_activo,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            dense=True,
            expand=True,
            options=opciones_iniciales_activos,
            on_select=lambda _e: self.page.run_task(self._actualizar_preview_sla_async),
        )
        self.txt_desc = ft.TextField(
            label="Descripción",
            hint_text="Describe brevemente el problema...",
            multiline=True,
            min_lines=3,
            max_lines=4,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
        )
        self.lbl_sla_preview = ft.Text(
            "SLA estimado: Prioridad Media · Tiempo límite 8h",
            size=11,
            weight=ft.FontWeight.W_600,
            color=PALETA_FLET["ocean"],
        )

        tarjeta_formulario = ft.Container(
            width=360,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.all(16),
            content=ft.Column(
                spacing=12,
                tight=True,
                controls=[
                    ft.Text("Nueva Solicitud", size=15, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                    self.txt_asunto,
                    ft.Row(spacing=8, controls=[self.dd_tipo, self.dd_urgencia]),
                    ft.Row(controls=[self.dd_activo]),
                    ft.Container(
                        bgcolor=PALETA_FLET["surface_soft"],
                        border=ft.Border.all(1, PALETA_FLET["border"]),
                        border_radius=ft.BorderRadius.all(8),
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        content=ft.Row(
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.TIMER_OUTLINED, size=15, color=PALETA_FLET["ocean"]),
                                ft.Container(expand=True, content=self.lbl_sla_preview),
                            ],
                        ),
                    ),
                    self.txt_desc,
                    crear_boton_pildora(
                        "Enviar Solicitud",
                        ft.Icons.SEND_ROUNDED,
                        PALETA_FLET["ocean"],
                        on_click=lambda _e: self.page.run_task(self._crear_ticket_async),
                        width=328,
                        height=38,
                    ),
                ],
            ),
        )

        # Tabla derecha estilo Tipi Shared Inbox
        self.tabs_btns: Dict[str, ft.Container] = {}
        self.tabs_cnts: Dict[str, ft.Text] = {}

        def _crear_tab(nombre: str) -> ft.Container:
            lbl_c = ft.Text("0", size=11, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])
            self.tabs_cnts[nombre] = lbl_c
            c = ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                ink=True,
                on_click=lambda _e, n=nombre: self._cambiar_tab_filtro(n),
                content=ft.Row(
                    spacing=6,
                    tight=True,
                    controls=[
                        ft.Text(nombre, size=13, weight=ft.FontWeight.W_500, color=PALETA_FLET["text_dark"]),
                        ft.Container(
                            bgcolor=PALETA_FLET["surface_soft"],
                            border_radius=ft.BorderRadius.all(10),
                            padding=ft.Padding.symmetric(horizontal=7, vertical=1),
                            content=lbl_c,
                        ),
                    ],
                ),
            )
            self.tabs_btns[nombre] = c
            return c

        barra_tabs = ft.Container(
            padding=ft.Padding.only(left=12, right=12, top=2),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                spacing=4,
                controls=[
                    _crear_tab("Todas"),
                    _crear_tab("Activas"),
                    _crear_tab("Resueltas"),
                ],
            ),
        )

        cabecera_tabla = ft.Container(
            bgcolor=PALETA_FLET["surface_soft"],
            padding=ft.Padding.symmetric(horizontal=16, vertical=9),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                spacing=10,
                controls=[
                    ft.Container(width=80, content=ft.Text("Código", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(expand=True, content=ft.Text("Asunto / Respuesta Técnica", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=120, content=ft.Text("Categoría", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=145, content=ft.Text("Estado / SLA", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=110, alignment=ft.Alignment.CENTER_RIGHT, content=ft.Text("Chat", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                ],
            ),
        )

        self.lista_tickets_ctrl = ft.ListView(
            expand=True,
            spacing=0,
            padding=ft.Padding.only(bottom=50),
        )

        tarjeta_tabla = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[barra_tabs, cabecera_tabla, self.lista_tickets_ctrl],
            ),
        )

        self._actualizar_estilo_tabs()

        self._vista_portal_ctrl = ft.Column(
            spacing=14,
            expand=True,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text("Mis Solicitudes", size=22, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                                self.lbl_kpi_resumen,
                            ],
                        ),
                        crear_boton_neutro(
                            "Actualizar",
                            ft.Icons.REFRESH_ROUNDED,
                            lambda _e: self.page.run_task(self._refrescar_datos_async, False),
                        ),
                    ],
                ),
                ft.Row(
                    spacing=16,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[tarjeta_formulario, tarjeta_tabla],
                ),
            ],
        )

    def _actualizar_estilo_tabs(self) -> None:
        for nombre, c in self.tabs_btns.items():
            activo = nombre == self.tab_filtro
            c.border = (
                ft.Border.only(bottom=ft.BorderSide(2.5, PALETA_FLET["ocean"]))
                if activo
                else ft.Border.only(bottom=ft.BorderSide(2.5, ft.Colors.TRANSPARENT))
            )

    def _cambiar_tab_filtro(self, nombre: str) -> None:
        self.tab_filtro = nombre
        self._actualizar_estilo_tabs()
        self._renderizar_lista_tickets(actualizar=True)

    # =========================================================================
    # COMUNICACIÓN TCP + ACTUALIZACIÓN EN VIVO
    # =========================================================================
    async def _actualizar_preview_sla_async(self) -> None:
        urg = self.dd_urgencia.value or "Media"
        mapa_imp = {"Baja": "Bajo", "Media": "Medio", "Alta": "Alto", "Crítica": "Crítico"}
        crit = "Media"
        if self.dd_activo.value:
            for a in self.activos_remotos:
                if str(a.id) == str(self.dd_activo.value):
                    crit = a.criticidad or "Media"
                    break
        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "PREVISUALIZAR_SLA",
            {
                "impacto": mapa_imp.get(urg, "Medio"),
                "urgencia": urg,
                "criticidad_activo": crit,
            },
        )
        if resp.get("ok"):
            prio = resp.get("prioridad", "Media")
            horas = resp.get("horas_limite", 8)
            self.lbl_sla_preview.value = f"SLA estimado: Prioridad {prio} · Tiempo límite {horas}h"
            try:
                self.lbl_sla_preview.update()
            except Exception:
                self.page.update()

    async def _crear_ticket_async(self) -> None:
        asunto = (self.txt_asunto.value or "").strip()
        desc = (self.txt_desc.value or "").strip()
        if not asunto:
            self._snack("Escribe el asunto de la solicitud.", error=True)
            return
        if not desc:
            self._snack("Describe brevemente el problema.", error=True)
            return

        activo_id = self.dd_activo.value
        if not activo_id and self.activos_remotos:
            activo_id = str(self.activos_remotos[0].id)

        urg = self.dd_urgencia.value or "Media"
        mapa_imp = {"Baja": "Bajo", "Media": "Medio", "Alta": "Alto", "Crítica": "Crítico"}

        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "CREAR_TICKET",
            {
                "solicitante_id": str(self.usuario_actual.id),
                "solicitante_nombre": self.usuario_actual.nombre_completo,
                "activo_id": str(activo_id or "1"),
                "categoria": self.dd_tipo.value or "Software",
                "impacto": mapa_imp.get(urg, "Medio"),
                "urgencia": urg,
                "titulo": asunto,
                "descripcion": desc,
            },
        )
        if not resp.get("ok"):
            self._snack(resp.get("mensaje", "No se pudo crear el ticket."), error=True)
            return

        t_info = resp.get("ticket") or {}
        codigo = t_info.get("codigo", "Nuevo Ticket")
        self.txt_asunto.value = ""
        self.txt_desc.value = ""
        self._snack(f"Solicitud {codigo} enviada correctamente.")
        await self._refrescar_datos_async(silencioso=True)

    async def _refrescar_datos_async(self, silencioso: bool = True) -> None:
        if not self.usuario_actual:
            return

        if not self.activos_remotos:
            resp_act = await asyncio.to_thread(
                self.cliente_tcp.enviar_comando_sincrono,
                "LISTAR_ACTIVOS",
                {},
            )
            if resp_act.get("ok"):
                self.activos_remotos = [
                    ActivoTecnologico.from_dict(a) for a in resp_act.get("activos", [])
                ]
                if self.activos_remotos:
                    self.dd_activo.options = [
                        ft.dropdown.Option(
                            key=str(a.id),
                            text=f"{a.codigo_inventario} · {a.nombre}",
                        )
                        for a in self.activos_remotos
                    ]
                    ids_validos = {str(a.id) for a in self.activos_remotos}
                    if not self.dd_activo.value or str(self.dd_activo.value) not in ids_validos:
                        self.dd_activo.value = str(self.activos_remotos[0].id)
                    try:
                        self.dd_activo.update()
                    except Exception:
                        pass
                await self._actualizar_preview_sla_async()

        resp_t = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "LISTAR_TICKETS",
            {"solicitante_id": self.usuario_actual.id},
        )
        if not resp_t.get("ok"):
            if not silencioso:
                self._snack(resp_t.get("mensaje", "Error al consultar tickets."), error=True)
            return

        nuevos_tickets = [Ticket.from_dict(d) for d in resp_t.get("tickets", [])]
        firma_nueva = tuple(
            (t.id, t.estado, t.estado_sla, t.notas_solucion, t.prioridad, t.tecnico_nombre) for t in nuevos_tickets
        )
        hubo_cambio = firma_nueva != self._ultima_firma_tickets
        self.tickets_remotos = nuevos_tickets

        if self._chatbot and self._chatbot.ticket_activo:
            for tk in self.tickets_remotos:
                if str(tk.id) == str(self._chatbot.ticket_activo.id):
                    self._chatbot.actualizar_estado_ticket_en_vivo(tk)
                    break

        if hubo_cambio:
            self._ultima_firma_tickets = firma_nueva
            self._actualizar_kpis()
            self._renderizar_lista_tickets(actualizar=False)
            try:
                self.contenido_principal.update()
            except Exception:
                self.page.update()

        if not silencioso:
            self._snack("Solicitudes actualizadas.")

    def _actualizar_kpis(self) -> None:
        total = len(self.tickets_remotos)
        en_atencion = sum(1 for t in self.tickets_remotos if t.estado in ("Abierto", "Asignado", "En Proceso"))
        resueltas = sum(1 for t in self.tickets_remotos if t.estado in ("Resuelto", "Cerrado"))
        cumplidos = sum(1 for t in self.tickets_remotos if t.estado_sla != "Vencido")
        pct = round((cumplidos / total) * 100) if total > 0 else 100

        self.lbl_kpi_resumen.value = (
            f"{total} enviadas · {en_atencion} activas · {resueltas} resueltas · Cumplimiento SLA {pct}%"
        )
        if hasattr(self, "tabs_cnts"):
            self.tabs_cnts["Todas"].value = str(total)
            self.tabs_cnts["Activas"].value = str(en_atencion)
            self.tabs_cnts["Resueltas"].value = str(resueltas)

    def _renderizar_lista_tickets(self, actualizar: bool = True) -> None:
        filtro = self.filtro_texto.lower()
        self.lista_tickets_ctrl.controls.clear()

        filtrados: List[Ticket] = []
        for t in self.tickets_remotos:
            es_activo = t.estado in ("Abierto", "Asignado", "En Proceso")
            if self.tab_filtro == "Activas" and not es_activo:
                continue
            if self.tab_filtro == "Resueltas" and es_activo:
                continue
            if filtro and not (
                filtro in (t.codigo or "").lower()
                or filtro in (t.titulo or "").lower()
                or filtro in (t.estado or "").lower()
                or filtro in (t.categoria or "").lower()
            ):
                continue
            filtrados.append(t)

        if not filtrados:
            self.lista_tickets_ctrl.controls.append(
                ft.Container(
                    padding=ft.Padding.all(36),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        "No hay solicitudes en esta vista.",
                        size=13,
                        color=PALETA_FLET["text_muted"],
                    ),
                )
            )
            if actualizar:
                try:
                    self.contenido_principal.update()
                except Exception:
                    self.page.update()
            return

        for t in filtrados:
            es_activo = t.estado in ("Abierto", "Asignado", "En Proceso")
            sub_controles = [
                ft.Text(
                    t.titulo,
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=PALETA_FLET["ocean"],
                    no_wrap=True,
                ),
                ft.Text(
                    f"{t.activo_nombre} · Técnico: {t.tecnico_nombre or 'Sin asignar'} · {t.fecha_creacion}",
                    size=11,
                    color=PALETA_FLET["text_muted"],
                    no_wrap=True,
                ),
            ]
            if t.notas_solucion:
                sub_controles.append(
                    ft.Text(
                        f"✓ Solución: {t.notas_solucion}",
                        size=11,
                        weight=ft.FontWeight.W_500,
                        color=PALETA_FLET["success"],
                        no_wrap=True,
                    )
                )

            btn_chat = crear_boton_neutro(
                "Chat" if es_activo else "Historial",
                ft.Icons.CHAT_BUBBLE_OUTLINE_ROUNDED if es_activo else ft.Icons.HISTORY_ROUNDED,
                lambda _e, tk=t: self._chatbot.mostrar(ticket_directo=tk) if self._chatbot else None,
                alto=30,
            )

            fila = ft.Container(
                bgcolor=PALETA_FLET["surface"],
                padding=ft.Padding.symmetric(horizontal=16, vertical=11),
                border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
                ink=True,
                on_click=lambda _e, tk=t: self._chatbot.mostrar(ticket_directo=tk) if self._chatbot else None,
                content=ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=80,
                            content=ft.Text(t.codigo, size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                        ),
                        ft.Container(
                            expand=True,
                            content=ft.Column(spacing=2, tight=True, controls=sub_controles),
                        ),
                        ft.Container(
                            width=120,
                            content=ft.Text(t.categoria, size=12, color=PALETA_FLET["text_dark"], no_wrap=True),
                        ),
                        ft.Container(
                            width=145,
                            content=ft.Row(
                                spacing=5,
                                controls=[
                                    crear_badge_estado(t.estado),
                                    crear_badge_estado(t.estado_sla or "A tiempo"),
                                ],
                            ),
                        ),
                        ft.Container(
                            width=110,
                            alignment=ft.Alignment.CENTER_RIGHT,
                            content=btn_chat,
                        ),
                    ],
                ),
            )
            self.lista_tickets_ctrl.controls.append(fila)

        if actualizar:
            try:
                self.contenido_principal.update()
            except Exception:
                self.page.update()

    async def _bucle_sondeo_async(self) -> None:
        while self._sondeo_activo and self.usuario_actual is not None:
            await asyncio.sleep(4.0)
            if not self._sondeo_activo or self.usuario_actual is None:
                break
            try:
                await self._refrescar_datos_async(silencioso=True)
            except Exception:
                pass


def ejecutar_app_empleado_flet(
    host_servidor: str = "127.0.0.1",
    puerto_servidor: int = 7002,
    numero_terminal: int = 2,
) -> None:
    def _main(page: ft.Page):
        AppEmpleadoFlet(
            page=page,
            host_servidor=host_servidor,
            puerto_servidor=puerto_servidor,
            numero_terminal=numero_terminal,
        )

    ft.run(_main)
