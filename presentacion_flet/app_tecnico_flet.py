"""
Panel del Técnico de Soporte — Estilo Minimalista Shopify / Tipi Shared Inbox (Flet)
- Login limpio de 1 columna centrado inspirado en la imagen de referencia.
- Estructura tipo Shopify Admin + Tipi Customer Support Shared Inbox:
  * Barra superior oscura compacta con buscador central y selector de Modo Claro/Oscuro.
  * Menú lateral izquierdo limpio con íconos y etiquetas de texto.
  * Vista 'Inbox': tabla limpia con pestañas de estado ('Todos', 'Abiertos', 'En Proceso', 'Cerrados')
    y filtros rápidos.
  * Vista de detalle '← Asunto del Ticket': hilo de conversación estilo Tipi + barra de acciones
    ('[ Asignarme ] [ Estado ▾ ] [ Guardar Solución ]') a la izquierda, y tarjetas 'Solicitante:'
    y 'Tickets anteriores:' a la derecha.
  * Vistas 'Resumen' y 'Reportes PDF' (DatePicker visual, eliminar/vaciar y exportar PDF).
- Mantiene el 100% de la funcionalidad con Firebase Cloud Firestore y el servidor TCP (7002).
"""

import asyncio
import csv
import os
import queue
import subprocess
import sys
from datetime import datetime, date
from typing import Dict, Any, List, Optional
import flet as ft

from modelos.entidades import Usuario, Ticket, ReporteTextoPlano, MensajeChatTicket
from presentacion_flet.tema_flet import (
    PALETA_FLET,
    sombra_suave,
    obtener_tema_usuario,
    guardar_tema_usuario,
    aplicar_tema_paleta,
    es_modo_oscuro,
    crear_tarjeta_con_badge_superior,
    crear_boton_pildora,
    crear_boton_neutro,
    crear_badge_estado,
    obtener_iniciales,
)


class AppTecnicoFlet:
    def __init__(
        self,
        page: ft.Page,
        componentes: tuple,
        auto_login_tecnico: bool = False,
        abrir_empleado_al_iniciar: bool = False,
        auto_login_admin: bool = False,
    ):
        self.page = page
        (
            self.gestor_db,
            self.auth_service,
            self.usuario_service,
            self.activo_service,
            self.ticket_service,
            self.sla_service,
            self.informe_service,
            self.coordinador,
            self.gestor_servidor_tcp,
            self.cliente_tcp,
        ) = componentes

        self.auto_login_tecnico = auto_login_tecnico
        self.auto_login_admin = auto_login_admin
        self.abrir_empleado_al_iniciar = abrir_empleado_al_iniciar
        self.ip_lan = self.gestor_servidor_tcp.ip_lan

        self.usuario_actual: Optional[Usuario] = None
        self.modulo_actual: str = "tickets"  # "tickets", "dashboard", "usuarios" (Admin), "informes" (Admin)
        self.mostrando_detalle_ticket: bool = False

        self.tickets_cache: Dict[str, Ticket] = {}
        self.ticket_sel: Optional[Ticket] = None
        self._ticket_id_chat_render: Optional[str] = None
        self._ids_chat_render: set[str] = set()
        self._enviando_chat = False

        self.usuarios_cache: Dict[str, Usuario] = {}
        self.usuario_edit_id: Optional[str] = None
        self.mostrar_claves_tabla: bool = True

        self.reportes_cache: Dict[str, ReporteTextoPlano] = {}
        self.reporte_sel: Optional[ReporteTextoPlano] = None
        self.fecha_desde: str = "2026-01-01"
        self.fecha_hasta: str = datetime.now().strftime("%Y-%m-%d")

        self.filtro_texto: str = ""
        self.tab_inbox: str = "Todos"  # "Todos", "Abiertos", "En Proceso", "Cerrados"
        self.filtro_prioridad: str = "Todas"
        self.filtro_sla: str = "Todos"

        self._corriendo = True
        self._file_picker = ft.FilePicker()

        self._configurar_ventana()
        self._construir_pickers()

        if self.auto_login_admin:
            ok, _msg, u_adm = self.auth_service.autenticar("admin", "admin123")
            if ok and u_adm:
                self._iniciar_sesion_exitosa(u_adm)
            else:
                self._mostrar_login()
        elif self.auto_login_tecnico:
            ok, _msg, u_tec = self.auth_service.autenticar("tecnico", "tecnico123")
            if ok and u_tec:
                self._iniciar_sesion_exitosa(u_tec)
            else:
                self._mostrar_login()
        else:
            self._mostrar_login()

        if self.abrir_empleado_al_iniciar:
            self.page.run_task(self._lanzar_empleado_con_retraso)

    def _es_admin(self) -> bool:
        return bool(self.usuario_actual and self.usuario_actual.rol == "Administrador")

    def _configurar_ventana(self) -> None:
        self.page.title = "ServiceDesk Express — Shared Inbox (Técnico)"
        aplicar_tema_paleta(obtener_tema_usuario("tecnico"), self.page)
        self.page.padding = 0
        self.page.window.width = 1340
        self.page.window.height = 820
        self.page.window.min_width = 1060
        self.page.window.min_height = 660
        self.page.theme = ft.Theme(
            color_scheme_seed=PALETA_FLET["ocean"],
            font_family="Segoe UI",
        )

    def _construir_pickers(self) -> None:
        self.dp_desde = ft.DatePicker(
            first_date=date(2020, 1, 1),
            last_date=date(2032, 12, 31),
            value=date(2026, 1, 1),
            help_text="Seleccionar fecha inicial (DESDE)",
            on_change=self._al_cambiar_fecha_desde,
        )
        self.dp_hasta = ft.DatePicker(
            first_date=date(2020, 1, 1),
            last_date=date(2032, 12, 31),
            value=date.today(),
            help_text="Seleccionar fecha final (HASTA)",
            on_change=self._al_cambiar_fecha_hasta,
        )
        self.page.services.append(self._file_picker)

    def _notificar(self, texto: str, color: Optional[str] = None) -> None:
        sb = ft.SnackBar(
            bgcolor=color or PALETA_FLET["ocean"],
            content=ft.Text(texto, color="#FFFFFF", size=13, weight=ft.FontWeight.W_600),
            duration=2500,
        )
        self.page.show_dialog(sb)

    async def _lanzar_empleado_con_retraso(self) -> None:
        await asyncio.sleep(0.5)
        self._abrir_ventana_empleado()

    def _abrir_ventana_empleado(self, _e=None) -> None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        script_emp = os.path.join(base_dir, "vista_empleado.py")
        try:
            subprocess.Popen([sys.executable, script_emp], cwd=base_dir)
        except Exception as exc:
            self._notificar(f"No se pudo abrir la Vista Empleado: {exc}", PALETA_FLET["danger"])

    # =========================================================================
    # LOGIN MINIMALISTA CENTRADO (ESTILO IMAGEN 5 - SIN ACCESOS DIRECTOS)
    # =========================================================================
    def _mostrar_login(self) -> None:
        self.usuario_actual = None
        self.page.controls.clear()

        self.txt_login_user = ft.TextField(
            hint_text="Username",
            border=ft.InputBorder.NONE,
            color="#1F2937",
            hint_style=ft.TextStyle(color="#6B7280", size=13),
            text_size=13,
            expand=True,
            autofocus=True,
            on_submit=self._intentar_login,
        )
        self.txt_login_pass = ft.TextField(
            hint_text="Password",
            password=True,
            can_reveal_password=True,
            border=ft.InputBorder.NONE,
            color="#1F2937",
            hint_style=ft.TextStyle(color="#6B7280", size=13),
            text_size=13,
            expand=True,
            on_submit=self._intentar_login,
        )
        self.lbl_login_err = ft.Text("", size=12, color="#FCA5A5", weight=ft.FontWeight.W_600)

        def _campo_icono(icono: ft.IconData, field: ft.TextField) -> ft.Container:
            return ft.Container(
                height=44,
                bgcolor="#E5E7EB",
                border_radius=ft.BorderRadius.all(6),
                padding=ft.Padding.symmetric(horizontal=12),
                content=ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(icono, size=18, color="#374151"),
                        ft.Container(width=1, height=20, bgcolor="#9CA3AF"),
                        field,
                    ],
                ),
            )

        tarjeta_login = ft.Container(
            width=400,
            bgcolor=PALETA_FLET["login_card"],
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.symmetric(horizontal=36, vertical=34),
            shadow=sombra_suave(20, 6, 0.18),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                tight=True,
                spacing=14,
                controls=[
                    ft.Icon(ft.Icons.GROUPS_OUTLINED, size=68, color="#FFFFFF"),
                    ft.Text(
                        "ServiceDesk · Técnico / Administrador",
                        size=15,
                        weight=ft.FontWeight.W_600,
                        color="#E0F2FE",
                    ),
                    ft.Container(height=2),
                    _campo_icono(ft.Icons.PERSON_OUTLINE_ROUNDED, self.txt_login_user),
                    _campo_icono(ft.Icons.LOCK_OUTLINE_ROUNDED, self.txt_login_pass),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=4,
                                controls=[
                                    ft.Icon(ft.Icons.LAN_OUTLINED, size=14, color="#BFDBFE"),
                                    ft.Text(f"TCP {self.ip_lan}:7002", size=11, color="#BFDBFE"),
                                ],
                            ),
                            ft.Container(
                                ink=True,
                                on_click=self._abrir_ventana_empleado,
                                padding=ft.Padding.symmetric(horizontal=4, vertical=2),
                                content=ft.Row(
                                    spacing=4,
                                    controls=[
                                        ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, size=13, color="#E0F2FE"),
                                        ft.Text("Portal Empleado", size=11, color="#E0F2FE"),
                                    ],
                                ),
                            ),
                        ],
                    ),
                    self.lbl_login_err,
                    ft.Container(
                        width=328,
                        height=42,
                        bgcolor=PALETA_FLET["login_btn"],
                        border_radius=ft.BorderRadius.all(6),
                        alignment=ft.Alignment.CENTER,
                        ink=True,
                        on_click=self._intentar_login,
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

    def _intentar_login(self, _e=None) -> None:
        u_txt = (self.txt_login_user.value or "").strip()
        p_txt = (self.txt_login_pass.value or "").strip()
        ok, msg, usuario = self.auth_service.autenticar(u_txt, p_txt)
        if not ok or not usuario:
            self.lbl_login_err.value = msg
            self.page.update()
            return
        if usuario.rol == "Usuario solicitante":
            self.lbl_login_err.value = "Esta cuenta es de empleado. Usa el Portal Empleado."
            self.page.update()
            return
        self._iniciar_sesion_exitosa(usuario)

    def _iniciar_sesion_exitosa(self, usuario: Usuario) -> None:
        self.usuario_actual = usuario
        self.modulo_actual = "tickets"
        self.cliente_tcp.usuario_activo = usuario.nombre_completo
        rol_tag = "Admin" if usuario.rol == "Administrador" else "Tecnico"
        self.cliente_tcp.nodo_id = f"{rol_tag} ({usuario.username})"
        self.page.title = (
            "ServiceDesk Express — Panel Super Administrador"
            if usuario.rol == "Administrador"
            else "ServiceDesk Express — Shared Inbox (Técnico)"
        )
        aplicar_tema_paleta(obtener_tema_usuario(usuario.username), self.page)

        self._construir_shell_principal()
        self.page.run_task(self._bucle_eventos_y_actualizacion_async)

    def _alternar_tema_usuario(self, _e=None) -> None:
        nuevo_modo = "claro" if es_modo_oscuro() else "oscuro"
        clave_u = self.usuario_actual.username if self.usuario_actual else "tecnico"
        guardar_tema_usuario(clave_u, nuevo_modo)
        aplicar_tema_paleta(nuevo_modo, self.page)
        if self.usuario_actual:
            mod_prev = self.modulo_actual
            det_prev = self.mostrando_detalle_ticket
            tk_prev = self.ticket_sel
            self._construir_shell_principal()
            self._cambiar_modulo(mod_prev)
            if mod_prev == "tickets" and det_prev and tk_prev is not None:
                self._abrir_detalle_ticket(tk_prev)
        else:
            self._mostrar_login()

    # =========================================================================
    # SHELL PRINCIPAL ESTILO SHOPIFY / TIPI (TOPBAR OSCURA + SIDEBAR LIMPIA)
    # =========================================================================
    def _construir_shell_principal(self) -> None:
        assert self.usuario_actual is not None
        self.page.controls.clear()

        # Buscador central en la barra superior (estilo Shopify)
        self.txt_busqueda_top = ft.TextField(
            hint_text="Buscar tickets por código, asunto o solicitante...",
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
                        content=self.txt_busqueda_top,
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

        # Sidebar izquierda con etiquetas claras (Inbox, Resumen, Reportes PDF)
        self.lbl_badge_sidebar = ft.Text("0", size=10, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_muted"])
        self.btns_sidebar: Dict[str, ft.Container] = {}
        self.icons_sidebar: Dict[str, ft.Icon] = {}
        self.texts_sidebar: Dict[str, ft.Text] = {}

        if self._es_admin():
            items_nav = [
                ("tickets", ft.Icons.INBOX_ROUNDED, "Todos los Tickets"),
                ("dashboard", ft.Icons.HOME_OUTLINED, "Resumen"),
                ("usuarios", ft.Icons.MANAGE_ACCOUNTS_OUTLINED, "Usuarios y Claves"),
                ("informes", ft.Icons.DESCRIPTION_OUTLINED, "Reportes PDF"),
            ]
        else:
            items_nav = [
                ("tickets", ft.Icons.INBOX_ROUNDED, "Inbox"),
                ("dashboard", ft.Icons.HOME_OUTLINED, "Resumen"),
            ]

        nav_controls = []
        for clave, ic, etiqueta in items_nav:
            ic_ctrl = ft.Icon(ic, size=18, color=PALETA_FLET["sidebar_text"])
            txt_ctrl = ft.Text(etiqueta, size=13, weight=ft.FontWeight.W_500, color=PALETA_FLET["sidebar_text"])
            self.icons_sidebar[clave] = ic_ctrl
            self.texts_sidebar[clave] = txt_ctrl

            fila_item = [ic_ctrl, ft.Container(expand=True, content=txt_ctrl)]
            if clave == "tickets":
                fila_item.append(self.lbl_badge_sidebar)

            btn_nav = ft.Container(
                height=36,
                border_radius=ft.BorderRadius.all(8),
                padding=ft.Padding.symmetric(horizontal=10),
                ink=True,
                on_click=lambda _e, k=clave: self._cambiar_modulo(k),
                content=ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=fila_item,
                ),
            )
            self.btns_sidebar[clave] = btn_nav
            nav_controls.append(btn_nav)

        sidebar = ft.Container(
            width=210,
            bgcolor=PALETA_FLET["sidebar_bg"],
            border=ft.Border.only(right=ft.BorderSide(1, PALETA_FLET["border"])),
            padding=ft.Padding.symmetric(horizontal=10, vertical=14),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=4,
                        controls=[
                            *nav_controls,
                            ft.Container(height=14),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10),
                                content=ft.Text(
                                    "Accesos",
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=PALETA_FLET["sidebar_muted"],
                                ),
                            ),
                            ft.Container(
                                height=34,
                                border_radius=ft.BorderRadius.all(8),
                                padding=ft.Padding.symmetric(horizontal=10),
                                ink=True,
                                on_click=self._abrir_ventana_empleado,
                                content=ft.Row(
                                    spacing=10,
                                    controls=[
                                        ft.Icon(ft.Icons.OPEN_IN_NEW_ROUNDED, size=16, color=PALETA_FLET["sidebar_muted"]),
                                        ft.Text("Portal Empleado", size=12, color=PALETA_FLET["sidebar_text"]),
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

        self.contenedor_modulo = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["canvas"],
            padding=ft.Padding.symmetric(horizontal=28, vertical=20),
        )

        self.page.add(
            ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    topbar,
                    ft.Row(
                        spacing=0,
                        expand=True,
                        controls=[sidebar, self.contenedor_modulo],
                    ),
                ],
            )
        )

        self._construir_vistas_internas()
        self._cambiar_modulo(self.modulo_actual)

    def _construir_vistas_internas(self) -> None:
        self.vista_inbox_tabla_ctrl = self._crear_vista_inbox_tabla()
        self.vista_inbox_detalle_ctrl = self._crear_vista_inbox_detalle()
        self.vista_dashboard_ctrl = self._crear_vista_dashboard()
        if self._es_admin():
            self.vista_usuarios_ctrl = self._crear_vista_usuarios()
            self.vista_informes_ctrl = self._crear_vista_informes()

    def _cambiar_modulo(self, clave: str) -> None:
        if not self._es_admin() and clave in ("usuarios", "informes"):
            clave = "tickets"
        self.modulo_actual = clave
        self.mostrando_detalle_ticket = False
        for k, btn in self.btns_sidebar.items():
            activo = k == clave
            btn.bgcolor = PALETA_FLET["sidebar_active_bg"] if activo else ft.Colors.TRANSPARENT
            self.texts_sidebar[k].weight = ft.FontWeight.W_600 if activo else ft.FontWeight.W_400

        if clave == "tickets":
            self.contenedor_modulo.content = self.vista_inbox_tabla_ctrl
            self.page.run_task(self._refrescar_tickets_async)
        elif clave == "dashboard":
            self.contenedor_modulo.content = self.vista_dashboard_ctrl
            self.page.run_task(self._refrescar_dashboard_async)
        elif clave == "usuarios" and self._es_admin():
            self.contenedor_modulo.content = self.vista_usuarios_ctrl
            self.page.run_task(self._refrescar_usuarios_async)
        elif clave == "informes" and self._es_admin():
            self.contenedor_modulo.content = self.vista_informes_ctrl
            self.page.run_task(self._refrescar_reportes_async)

        self.page.update()

    def _al_buscar_topbar(self, e) -> None:
        self.filtro_texto = (e.control.value or "").strip()
        if self.modulo_actual != "tickets" or self.mostrando_detalle_ticket:
            self.modulo_actual = "tickets"
            self.mostrando_detalle_ticket = False
            self.contenedor_modulo.content = self.vista_inbox_tabla_ctrl
        self.page.run_task(self._refrescar_tickets_async)

    # =========================================================================
    # VISTA 1A: INBOX (TABLA LIMPIA ESTILO TIPI / SHOPIFY - IMÁGENES 1 Y 3)
    # =========================================================================
    def _crear_vista_inbox_tabla(self) -> ft.Control:
        self.tabs_inbox_btns: Dict[str, ft.Container] = {}
        self.tabs_inbox_cnts: Dict[str, ft.Text] = {}

        def _crear_tab_filtro(nombre: str) -> ft.Container:
            lbl_cnt = ft.Text("0", size=11, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])
            self.tabs_inbox_cnts[nombre] = lbl_cnt
            c = ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                ink=True,
                on_click=lambda _e, n=nombre: self._seleccionar_tab_inbox(n),
                content=ft.Row(
                    spacing=6,
                    tight=True,
                    controls=[
                        ft.Text(nombre, size=13, weight=ft.FontWeight.W_500, color=PALETA_FLET["text_dark"]),
                        ft.Container(
                            bgcolor=PALETA_FLET["surface_soft"],
                            border_radius=ft.BorderRadius.all(10),
                            padding=ft.Padding.symmetric(horizontal=7, vertical=1),
                            content=lbl_cnt,
                        ),
                    ],
                ),
            )
            self.tabs_inbox_btns[nombre] = c
            return c

        self.dd_f_prio = ft.Dropdown(
            value="Todas",
            width=145,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            options=[
                ft.dropdown.Option("Todas", "Prioridad: Todas"),
                ft.dropdown.Option("Crítica", "Crítica"),
                ft.dropdown.Option("Alta", "Alta"),
                ft.dropdown.Option("Media", "Media"),
                ft.dropdown.Option("Baja", "Baja"),
            ],
            on_select=self._al_filtrar_inbox,
        )
        self.dd_f_sla = ft.Dropdown(
            value="Todos",
            width=145,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            options=[
                ft.dropdown.Option("Todos", "SLA: Todos"),
                ft.dropdown.Option("A tiempo", "A tiempo"),
                ft.dropdown.Option("Por vencer", "Por vencer"),
                ft.dropdown.Option("Vencido", "Vencido"),
            ],
            on_select=self._al_filtrar_inbox,
        )

        barra_tabs = ft.Container(
            padding=ft.Padding.only(left=12, right=14, top=4, bottom=0),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=4,
                        controls=[
                            _crear_tab_filtro("Todos"),
                            _crear_tab_filtro("Abiertos"),
                            _crear_tab_filtro("En Proceso"),
                            _crear_tab_filtro("Cerrados"),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            self.dd_f_prio,
                            self.dd_f_sla,
                        ],
                    ),
                ],
            ),
        )

        # Cabecera de columnas de la tabla (Customer | Subject | Status | Assigned To | Waiting Since)
        cabecera_tabla = ft.Container(
            bgcolor=PALETA_FLET["surface_soft"],
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                spacing=12,
                controls=[
                    ft.Container(
                        width=85,
                        content=ft.Text("Código", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                    ft.Container(
                        width=170,
                        content=ft.Text("Solicitante", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                    ft.Container(
                        expand=True,
                        content=ft.Text("Asunto", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                    ft.Container(
                        width=165,
                        content=ft.Text("Estado / SLA", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                    ft.Container(
                        width=200,
                        content=ft.Text("Técnico Asignado", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                    ft.Container(
                        width=125,
                        alignment=ft.Alignment.CENTER_RIGHT,
                        content=ft.Text("Fecha", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                    ),
                ],
            ),
        )

        self.lista_filas_inbox = ft.ListView(expand=True, spacing=0)

        tarjeta_tabla = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[barra_tabs, cabecera_tabla, self.lista_filas_inbox],
            ),
        )

        self._actualizar_estilo_tabs_inbox()

        return ft.Column(
            spacing=14,
            expand=True,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text("Inbox", size=22, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                        ft.Row(
                            spacing=8,
                            controls=[
                                crear_boton_neutro(
                                    "Exportar CSV",
                                    ft.Icons.DOWNLOAD_ROUNDED,
                                    lambda _e: self.page.run_task(self._exportar_csv_async),
                                ),
                                crear_boton_neutro(
                                    "Actualizar",
                                    ft.Icons.REFRESH_ROUNDED,
                                    lambda _e: self.page.run_task(self._refrescar_tickets_async),
                                ),
                            ],
                        ),
                    ],
                ),
                tarjeta_tabla,
            ],
        )

    def _actualizar_estilo_tabs_inbox(self) -> None:
        for nombre, c in self.tabs_inbox_btns.items():
            activo = nombre == self.tab_inbox
            c.border = (
                ft.Border.only(bottom=ft.BorderSide(2.5, PALETA_FLET["ocean"]))
                if activo
                else ft.Border.only(bottom=ft.BorderSide(2.5, ft.Colors.TRANSPARENT))
            )

    def _seleccionar_tab_inbox(self, nombre: str) -> None:
        self.tab_inbox = nombre
        self._actualizar_estilo_tabs_inbox()
        self.page.run_task(self._refrescar_tickets_async)

    def _al_filtrar_inbox(self, _e=None) -> None:
        self.filtro_prioridad = self.dd_f_prio.value or "Todas"
        self.filtro_sla = self.dd_f_sla.value or "Todos"
        self.page.run_task(self._refrescar_tickets_async)

    # =========================================================================
    # VISTA 1B: DETALLE DE TICKET & CHAT EN VIVO ESTILO TIPI (IMÁGENES 2 Y 4)
    # =========================================================================
    def _crear_vista_inbox_detalle(self) -> ft.Control:
        self.lbl_det_header_titulo = ft.Text(
            "Detalle de Ticket",
            size=20,
            weight=ft.FontWeight.BOLD,
            color=PALETA_FLET["text_dark"],
        )

        self.dd_det_estado = ft.Dropdown(
            width=155,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            value="En Proceso",
            options=[
                ft.dropdown.Option("Abierto", "Estado: Abierto"),
                ft.dropdown.Option("Asignado", "Estado: Asignado"),
                ft.dropdown.Option("En Proceso", "Estado: En Proceso"),
                ft.dropdown.Option("Resuelto", "Estado: Resuelto"),
                ft.dropdown.Option("Cerrado", "Estado: Cerrado"),
            ],
        )

        self.txt_det_notas = ft.TextField(
            label="Nota de solución técnica (visible para el empleado)",
            hint_text="Describe el diagnóstico o la solución aplicada a este ticket...",
            multiline=True,
            min_lines=2,
            max_lines=3,
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["surface_soft"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
        )

        self.dd_det_tecnico = ft.Dropdown(
            width=215,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            hint_text="Seleccionar técnico...",
            options=[],
        )

        # Barra de acciones superior dentro de la tarjeta (Asignación exclusiva del Administrador)
        controles_izq_toolbar: List[ft.Control] = []
        if self._es_admin():
            controles_izq_toolbar.extend(
                [
                    self.dd_det_tecnico,
                    crear_boton_neutro(
                        "Asignar Técnico",
                        ft.Icons.PERSON_ADD_ALT_1_OUTLINED,
                        lambda _e: self.page.run_task(self._asignar_tecnico_seleccionado_async),
                    ),
                ]
            )
        controles_izq_toolbar.extend(
            [
                self.dd_det_estado,
                crear_boton_pildora(
                    "Guardar Solución y Estado",
                    ft.Icons.CHECK_ROUNDED,
                    PALETA_FLET["ocean"],
                    lambda _e: self.page.run_task(self._guardar_solucion_async),
                    alto=34,
                ),
            ]
        )

        toolbar_conversacion = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        wrap=True,
                        controls=controles_izq_toolbar,
                    ),
                    crear_boton_neutro(
                        "Refrescar chat",
                        ft.Icons.REFRESH_ROUNDED,
                        lambda _e: self.page.run_task(self._refrescar_chat_ticket_async, False),
                    ),
                ],
            ),
        )

        # Lista de mensajes del hilo (estilo Tipi: bloques limpios de ancho completo)
        self.lista_chat_tecnico = ft.ListView(
            expand=True,
            spacing=12,
            padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            auto_scroll=False,
        )

        self.txt_chat_tec = ft.TextField(
            expand=True,
            border=ft.InputBorder.NONE,
            hint_text="Escribir respuesta en vivo al solicitante...",
            text_size=13,
            color=PALETA_FLET["text_dark"],
            on_submit=lambda _e: self.page.run_task(self._enviar_chat_tecnico_async),
        )
        self.btn_enviar_chat_tec = crear_boton_pildora(
            "Enviar",
            ft.Icons.SEND_ROUNDED,
            PALETA_FLET["ocean"],
            lambda _e: self.page.run_task(self._enviar_chat_tecnico_async),
            alto=34,
        )

        barra_respuesta = ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            border=ft.Border.only(top=ft.BorderSide(1, PALETA_FLET["border"])),
            bgcolor=PALETA_FLET["surface_soft"],
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        expand=True,
                        bgcolor=PALETA_FLET["surface"],
                        border=ft.Border.all(1, PALETA_FLET["border"]),
                        border_radius=ft.BorderRadius.all(8),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=2),
                        content=self.txt_chat_tec,
                    ),
                    self.btn_enviar_chat_tec,
                ],
            ),
        )

        tarjeta_conversacion = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    toolbar_conversacion,
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                        border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
                        content=self.txt_det_notas,
                    ),
                    self.lista_chat_tecnico,
                    barra_respuesta,
                ],
            ),
        )

        # Columna derecha: Tarjeta "Solicitante:" y Tarjeta "Tickets anteriores:" (Imágenes 2 y 4)
        self.lbl_cust_nombre = ft.Text("-", size=12, color=PALETA_FLET["text_dark"], weight=ft.FontWeight.W_500)
        self.lbl_cust_activo = ft.Text("-", size=12, color=PALETA_FLET["text_dark"])
        self.lbl_cust_cat = ft.Text("-", size=12, color=PALETA_FLET["text_dark"])
        self.lbl_cust_prio = ft.Text("-", size=12, color=PALETA_FLET["ocean"], weight=ft.FontWeight.W_600)
        self.lbl_cust_sla = ft.Text("-", size=12, color=PALETA_FLET["text_dark"])
        self.lbl_cust_tec = ft.Text("-", size=12, color=PALETA_FLET["text_dark"])

        def _fila_meta(etiqueta: str, valor_ctrl: ft.Control) -> ft.Container:
            return ft.Container(
                padding=ft.Padding.symmetric(vertical=7),
                border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(etiqueta, size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"]),
                        ft.Container(expand=True, alignment=ft.Alignment.CENTER_RIGHT, content=valor_ctrl),
                    ],
                ),
            )

        tarjeta_customer = ft.Container(
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.all(16),
            content=ft.Column(
                spacing=2,
                tight=True,
                controls=[
                    ft.Text("Solicitante:", size=14, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                    ft.Container(height=4),
                    _fila_meta("Nombre", self.lbl_cust_nombre),
                    _fila_meta("Equipo", self.lbl_cust_activo),
                    _fila_meta("Categoría", self.lbl_cust_cat),
                    _fila_meta("Prioridad", self.lbl_cust_prio),
                    _fila_meta("SLA", self.lbl_cust_sla),
                    _fila_meta("Técnico", self.lbl_cust_tec),
                ],
            ),
        )

        self.col_tickets_previos = ft.Column(spacing=6, tight=True)
        tarjeta_previos = ft.Container(
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.all(16),
            content=ft.Column(
                spacing=8,
                tight=True,
                controls=[
                    ft.Text("Tickets anteriores:", size=14, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                    self.col_tickets_previos,
                ],
            ),
        )

        columna_derecha = ft.Container(
            width=300,
            content=ft.Column(
                spacing=14,
                controls=[tarjeta_customer, tarjeta_previos],
            ),
        )

        return ft.Column(
            spacing=14,
            expand=True,
            controls=[
                ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=32,
                            height=32,
                            border_radius=ft.BorderRadius.all(6),
                            bgcolor=PALETA_FLET["surface"],
                            border=ft.Border.all(1, PALETA_FLET["border"]),
                            alignment=ft.Alignment.CENTER,
                            ink=True,
                            tooltip="Volver a Inbox",
                            on_click=lambda _e: self._volver_a_tabla_inbox(),
                            content=ft.Icon(ft.Icons.ARROW_BACK_ROUNDED, size=16, color=PALETA_FLET["text_dark"]),
                        ),
                        self.lbl_det_header_titulo,
                    ],
                ),
                ft.Row(
                    spacing=16,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[tarjeta_conversacion, columna_derecha],
                ),
            ],
        )

    def _abrir_detalle_ticket(self, ticket: Ticket) -> None:
        self.ticket_sel = ticket
        self.mostrando_detalle_ticket = True
        self.contenedor_modulo.content = self.vista_inbox_detalle_ctrl
        self._poblar_datos_detalle_ticket(ticket, limpiar_chat=True)
        self.page.update()

    def _volver_a_tabla_inbox(self) -> None:
        self.mostrando_detalle_ticket = False
        self.contenedor_modulo.content = self.vista_inbox_tabla_ctrl
        self.page.run_task(self._refrescar_tickets_async)

    def _poblar_datos_detalle_ticket(self, t: Ticket, limpiar_chat: bool = False) -> None:
        self.lbl_det_header_titulo.value = f"{t.codigo} · {t.titulo}"
        self.dd_det_estado.value = t.estado
        self.txt_det_notas.value = t.notas_solucion or ""

        self.lbl_cust_nombre.value = t.solicitante_nombre
        self.lbl_cust_activo.value = t.activo_nombre
        self.lbl_cust_cat.value = t.categoria
        self.lbl_cust_prio.value = f"{t.prioridad} (Urg. {t.urgencia})"
        self.lbl_cust_sla.value = f"{t.estado_sla} ({t.horas_transcurridas:.1f}h / {t.horas_limite_sla:.0f}h)"
        self.lbl_cust_tec.value = t.tecnico_nombre or "Sin asignar"

        if self._es_admin() and hasattr(self, "dd_det_tecnico"):
            tecs = [
                u for u in self.usuario_service.listar_usuarios()
                if u.activo and u.rol == "Técnico de soporte"
            ]
            self.dd_det_tecnico.options = [
                ft.dropdown.Option(key=str(u.id), text=u.nombre_completo) for u in tecs
            ]
            ids_tecs = {str(u.id) for u in tecs}
            if t.tecnico_id and str(t.tecnico_id) in ids_tecs:
                self.dd_det_tecnico.value = str(t.tecnico_id)
            else:
                self.dd_det_tecnico.value = str(tecs[0].id) if tecs else None

        es_activo = t.estado in ("Abierto", "Asignado", "En Proceso")
        self.txt_chat_tec.disabled = not es_activo
        self.txt_chat_tec.hint_text = (
            f"Responder a {t.solicitante_nombre.split()[0]} sobre {t.codigo}..."
            if es_activo
            else f"Ticket {t.estado.lower()} — conversación en solo lectura"
        )

        # Poblar lista de tickets anteriores del mismo solicitante
        self.col_tickets_previos.controls.clear()
        previos = [
            otro
            for otro in self.tickets_cache.values()
            if str(otro.solicitante_id) == str(t.solicitante_id) and str(otro.id) != str(t.id)
        ]
        if not previos:
            self.col_tickets_previos.controls.append(
                ft.Text("Sin otros tickets registrados.", size=12, color=PALETA_FLET["text_muted"])
            )
        else:
            for otro in previos[:5]:
                self.col_tickets_previos.controls.append(
                    ft.Container(
                        ink=True,
                        on_click=lambda _e, tk=otro: self._abrir_detalle_ticket(tk),
                        padding=ft.Padding.symmetric(vertical=2),
                        content=ft.Row(
                            spacing=6,
                            controls=[
                                ft.Text("•", size=13, color=PALETA_FLET["text_muted"]),
                                ft.Text(
                                    f"{otro.codigo}: {otro.titulo}",
                                    size=12,
                                    color=PALETA_FLET["ocean"],
                                    no_wrap=True,
                                    expand=True,
                                ),
                            ],
                        ),
                    )
                )

        cambio_ticket = self._ticket_id_chat_render != str(t.id)
        self.page.run_task(self._refrescar_chat_ticket_async, limpiar_chat or cambio_ticket)

    def _construir_bloque_mensaje_tipi(
        self,
        autor: str,
        rol: str,
        texto: str,
        fecha: str,
    ) -> ft.Container:
        """Bloque de mensaje limpio estilo Tipi (Imágenes 2 y 4)."""
        es_staff = rol in ("Técnico de soporte", "Bot")
        bg = PALETA_FLET["msg_staff_bg"] if es_staff else PALETA_FLET["surface"]
        color_av = PALETA_FLET["ocean"] if es_staff else "#9CA3AF"
        iniciales = "AI" if rol == "Bot" else obtener_iniciales(autor)

        return ft.Container(
            bgcolor=bg,
            border=None if es_staff else ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(8),
            padding=ft.Padding.all(14),
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.START,
                spacing=12,
                controls=[
                    ft.Container(
                        width=32,
                        height=32,
                        border_radius=ft.BorderRadius.all(16),
                        bgcolor=color_av,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Text(iniciales, size=11, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                    ),
                    ft.Column(
                        spacing=6,
                        expand=True,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(autor, size=12, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                                    ft.Text(fecha, size=11, color=PALETA_FLET["text_muted"]),
                                ],
                            ),
                            ft.Text(texto, size=13, color=PALETA_FLET["text_dark"]),
                        ],
                    ),
                ],
            ),
        )

    async def _refrescar_tickets_async(self) -> None:
        if self._es_admin():
            tickets_all = await asyncio.to_thread(self.ticket_service.consultar_tickets)
        else:
            tec_id = str(self.usuario_actual.id) if self.usuario_actual else None
            tickets_all = await asyncio.to_thread(
                self.ticket_service.consultar_tickets,
                "",
                "Todos",
                "Todas",
                "Todas",
                "Todos",
                None,
                tec_id,
            )
        self.tickets_cache = {str(t.id): t for t in tickets_all}

        cnt_todos = len(tickets_all)
        cnt_abiertos = sum(1 for t in tickets_all if t.estado in ("Abierto", "Asignado"))
        cnt_proceso = sum(1 for t in tickets_all if t.estado == "En Proceso")
        cnt_cerrados = sum(1 for t in tickets_all if t.estado in ("Resuelto", "Cerrado"))

        self.lbl_badge_sidebar.value = str(cnt_abiertos + cnt_proceso)
        if hasattr(self, "tabs_inbox_cnts"):
            self.tabs_inbox_cnts["Todos"].value = str(cnt_todos)
            self.tabs_inbox_cnts["Abiertos"].value = str(cnt_abiertos)
            self.tabs_inbox_cnts["En Proceso"].value = str(cnt_proceso)
            self.tabs_inbox_cnts["Cerrados"].value = str(cnt_cerrados)

        # Filtrar para la tabla Inbox
        q = self.filtro_texto.lower()
        filtrados: List[Ticket] = []
        for t in tickets_all:
            if self.tab_inbox == "Abiertos" and t.estado not in ("Abierto", "Asignado"):
                continue
            if self.tab_inbox == "En Proceso" and t.estado != "En Proceso":
                continue
            if self.tab_inbox == "Cerrados" and t.estado not in ("Resuelto", "Cerrado"):
                continue
            if self.filtro_prioridad != "Todas" and t.prioridad != self.filtro_prioridad:
                continue
            if self.filtro_sla != "Todos" and t.estado_sla != self.filtro_sla:
                continue
            if q and not (
                q in t.codigo.lower()
                or q in t.titulo.lower()
                or q in t.solicitante_nombre.lower()
                or q in t.categoria.lower()
            ):
                continue
            filtrados.append(t)

        self.lista_filas_inbox.controls.clear()
        if not filtrados:
            self.lista_filas_inbox.controls.append(
                ft.Container(
                    padding=36,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        "No hay tickets en esta bandeja.",
                        size=13,
                        color=PALETA_FLET["text_muted"],
                    ),
                )
            )
        else:
            for t in filtrados:
                fila = ft.Container(
                    bgcolor=PALETA_FLET["surface"],
                    padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                    border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
                    ink=True,
                    on_click=lambda _e, tk=t: self._abrir_detalle_ticket(tk),
                    content=ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=85,
                                content=ft.Text(
                                    t.codigo,
                                    size=12,
                                    weight=ft.FontWeight.W_600,
                                    color=PALETA_FLET["text_muted"],
                                ),
                            ),
                            ft.Container(
                                width=170,
                                content=ft.Text(
                                    t.solicitante_nombre,
                                    size=13,
                                    color=PALETA_FLET["text_dark"],
                                    no_wrap=True,
                                ),
                            ),
                            ft.Container(
                                expand=True,
                                content=ft.Text(
                                    t.titulo,
                                    size=13,
                                    weight=ft.FontWeight.W_600,
                                    color=PALETA_FLET["ocean"],
                                    no_wrap=True,
                                ),
                            ),
                            ft.Container(
                                width=165,
                                content=ft.Row(
                                    spacing=6,
                                    controls=[
                                        crear_badge_estado(t.estado),
                                        crear_badge_estado(t.prioridad),
                                    ],
                                ),
                            ),
                            ft.Container(
                                width=200,
                                content=ft.Text(
                                    t.tecnico_nombre or "Sin asignar",
                                    size=12,
                                    weight=ft.FontWeight.W_500,
                                    color=PALETA_FLET["text_dark"] if t.tecnico_id else PALETA_FLET["amber"],
                                    no_wrap=True,
                                ),
                            ),
                            ft.Container(
                                width=125,
                                alignment=ft.Alignment.CENTER_RIGHT,
                                content=ft.Text(
                                    t.fecha_creacion,
                                    size=12,
                                    color=PALETA_FLET["text_muted"],
                                    no_wrap=True,
                                ),
                            ),
                        ],
                    ),
                )
                self.lista_filas_inbox.controls.append(fila)

        # Si el técnico está dentro del detalle de un ticket, mantenerlo sincronizado
        if self.mostrando_detalle_ticket and self.ticket_sel is not None:
            t_act = self.tickets_cache.get(str(self.ticket_sel.id))
            if t_act is not None:
                self.ticket_sel = t_act
                self._poblar_datos_detalle_ticket(t_act, limpiar_chat=False)

        self.page.update()

    async def _refrescar_chat_ticket_async(self, limpiar: bool = False) -> None:
        if self._enviando_chat or not self.ticket_sel:
            return

        tid = str(self.ticket_sel.id)
        if limpiar or self._ticket_id_chat_render != tid:
            self._ticket_id_chat_render = tid
            self._ids_chat_render.clear()
            self.lista_chat_tecnico.controls.clear()
            # Primer bloque siempre muestra la descripción inicial del solicitante
            self.lista_chat_tecnico.controls.append(
                self._construir_bloque_mensaje_tipi(
                    autor=f"{self.ticket_sel.solicitante_nombre} (Solicitud inicial)",
                    rol="Usuario solicitante",
                    texto=self.ticket_sel.descripcion,
                    fecha=self.ticket_sel.fecha_creacion,
                )
            )

        resp_chat = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "LISTAR_MENSAJES_CHAT",
            {"ticket_id": tid},
        )
        if resp_chat.get("ok") and isinstance(resp_chat.get("mensajes"), list):
            mensajes = [MensajeChatTicket.from_dict(d) for d in resp_chat["mensajes"]]
        else:
            mensajes = await asyncio.to_thread(self.ticket_service.listar_mensajes_chat, tid)

        hubo_nuevos = False
        for m in mensajes:
            mid = str(m.id)
            if mid in self._ids_chat_render:
                continue
            self._ids_chat_render.add(mid)
            self.lista_chat_tecnico.controls.append(
                self._construir_bloque_mensaje_tipi(
                    autor=m.autor_nombre,
                    rol=m.autor_rol,
                    texto=m.mensaje,
                    fecha=m.fecha,
                )
            )
            hubo_nuevos = True

        if hubo_nuevos or limpiar:
            try:
                self.lista_chat_tecnico.update()
                if hubo_nuevos:
                    await self.lista_chat_tecnico.scroll_to(offset=-1, duration=120)
            except Exception:
                self.page.update()

    async def _enviar_chat_tecnico_async(self) -> None:
        if not self.ticket_sel or not self.usuario_actual:
            return
        if self.ticket_sel.estado in ("Resuelto", "Cerrado"):
            self._notificar(f"El ticket {self.ticket_sel.codigo} está {self.ticket_sel.estado}.", PALETA_FLET["amber"])
            return
        texto = (self.txt_chat_tec.value or "").strip()
        if not texto:
            return
        self.txt_chat_tec.value = ""
        self.page.update()

        tid = str(self.ticket_sel.id)
        self._enviando_chat = True
        try:
            resp = await asyncio.to_thread(
                self.cliente_tcp.enviar_comando_sincrono,
                "ENVIAR_MENSAJE_CHAT",
                {
                    "ticket_id": tid,
                    "autor_nombre": self.usuario_actual.nombre_completo,
                    "autor_rol": "Técnico de soporte",
                    "mensaje": texto,
                },
            )
            if not resp.get("ok"):
                self._notificar(resp.get("mensaje", "Error al enviar mensaje."), PALETA_FLET["danger"])
            else:
                msg_d = resp.get("chat_msg")
                if isinstance(msg_d, dict) and msg_d.get("id"):
                    mid = str(msg_d["id"])
                    if mid not in self._ids_chat_render:
                        self._ids_chat_render.add(mid)
                        self.lista_chat_tecnico.controls.append(
                            self._construir_bloque_mensaje_tipi(
                                autor=self.usuario_actual.nombre_completo,
                                rol="Técnico de soporte",
                                texto=msg_d.get("mensaje", texto),
                                fecha=str(msg_d.get("fecha", "")),
                            )
                        )
                        try:
                            self.lista_chat_tecnico.update()
                            await self.lista_chat_tecnico.scroll_to(offset=-1, duration=120)
                        except Exception:
                            self.page.update()
        finally:
            self._enviando_chat = False

        await self._refrescar_chat_ticket_async(False)

    async def _asignar_tecnico_seleccionado_async(self) -> None:
        if not self._es_admin() or not self.ticket_sel or not self.usuario_actual:
            return
        tec_id = self.dd_det_tecnico.value
        if not tec_id:
            self._notificar("Selecciona un técnico de soporte para asignar el ticket.", PALETA_FLET["amber"])
            return
        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "ASIGNAR_TICKET",
            {
                "ticket_id": self.ticket_sel.id,
                "tecnico_id": str(tec_id),
                "usuario_responsable": self.usuario_actual.nombre_completo,
            },
        )
        if not resp.get("ok"):
            self._notificar(resp.get("mensaje", "No se pudo asignar el ticket."), PALETA_FLET["danger"])
            return
        t_resp = resp.get("ticket") or {}
        tec_nom = t_resp.get("tecnico_nombre", "técnico seleccionado")
        self._notificar(f"Ticket {self.ticket_sel.codigo} asignado a {tec_nom}.", PALETA_FLET["success"])
        await self._refrescar_tickets_async()

    async def _guardar_solucion_async(self) -> None:
        if not self.ticket_sel or not self.usuario_actual:
            return
        nuevo_est = self.dd_det_estado.value or "En Proceso"
        notas = (self.txt_det_notas.value or "").strip()

        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "ACTUALIZAR_ESTADO",
            {
                "ticket_id": self.ticket_sel.id,
                "nuevo_estado": nuevo_est,
                "notas_solucion": notas,
                "usuario_responsable": self.usuario_actual.nombre_completo,
            },
        )
        if not resp.get("ok"):
            self._notificar(resp.get("mensaje", "Error al guardar solución."), PALETA_FLET["danger"])
            return

        self._notificar(f"Ticket {self.ticket_sel.codigo} actualizado a '{nuevo_est}'.", PALETA_FLET["success"])
        await self._refrescar_tickets_async()

    async def _exportar_csv_async(self) -> None:
        if not self.tickets_cache:
            self._notificar("No hay tickets para exportar.", PALETA_FLET["amber"])
            return
        ruta = await self._file_picker.save_file(
            dialog_title="Exportar Bandeja de Tickets a CSV",
            file_name=f"tickets_servicedesk_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            allowed_extensions=["csv"],
        )
        if not ruta:
            return
        try:
            with open(ruta, mode="w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Código", "Título", "Categoría", "Prioridad", "Estado", "SLA", "Solicitante", "Técnico", "Fecha"])
                for t in self.tickets_cache.values():
                    w.writerow([t.codigo, t.titulo, t.categoria, t.prioridad, t.estado, t.estado_sla, t.solicitante_nombre, t.tecnico_nombre, t.fecha_creacion])
            self._notificar(f"CSV exportado: {os.path.basename(ruta)}", PALETA_FLET["success"])
        except Exception as exc:
            self._notificar(f"Error al exportar CSV: {exc}", PALETA_FLET["danger"])

    # =========================================================================
    # VISTA 2: RESUMEN GENERAL LIMPIO
    # =========================================================================
    def _crear_vista_dashboard(self) -> ft.Control:
        self.card_abiertos = crear_tarjeta_con_badge_superior(
            "0", ft.Icons.INBOX_OUTLINED, "Abiertos / Asignados", "En cola",
            on_click=lambda _e: self._cambiar_modulo("tickets"),
        )
        self.card_proceso = crear_tarjeta_con_badge_superior(
            "0", ft.Icons.AUTORENEW_ROUNDED, "En Proceso", "En atención",
            on_click=lambda _e: self._cambiar_modulo("tickets"),
        )
        self.card_resueltos = crear_tarjeta_con_badge_superior(
            "0", ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED, "Resueltos / Cerrados", "Completados",
            on_click=lambda _e: self._cambiar_modulo("tickets"),
        )
        self.card_sla = crear_tarjeta_con_badge_superior(
            "100%", ft.Icons.VERIFIED_OUTLINED, "Cumplimiento SLA", "0 vencidos",
            on_click=lambda _e: self._cambiar_modulo("tickets"),
        )

        self.col_barras_cat = ft.Column(spacing=10)
        self.lbl_resumen_red = ft.Text(
            f"Servidor TCP activo en {self.ip_lan}:7002 · Sincronizado con Firebase (servicedesk-3fefa)",
            size=12,
            color=PALETA_FLET["text_muted"],
        )

        return ft.Column(
            spacing=16,
            expand=True,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text("Resumen General", size=22, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                                self.lbl_resumen_red,
                            ],
                        ),
                        crear_boton_pildora(
                            "Ir a Inbox",
                            ft.Icons.INBOX_ROUNDED,
                            PALETA_FLET["ocean"],
                            lambda _e: self._cambiar_modulo("tickets"),
                        ),
                    ],
                ),
                ft.Row(
                    spacing=14,
                    controls=[
                        ft.Container(expand=True, content=self.card_abiertos),
                        ft.Container(expand=True, content=self.card_proceso),
                        ft.Container(expand=True, content=self.card_resueltos),
                        ft.Container(expand=True, content=self.card_sla),
                    ],
                ),
                ft.Container(
                    bgcolor=PALETA_FLET["surface"],
                    border=ft.Border.all(1, PALETA_FLET["border"]),
                    border_radius=ft.BorderRadius.all(10),
                    padding=ft.Padding.all(20),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Text("Distribución de Tickets por Categoría", size=14, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                            self.col_barras_cat,
                        ],
                    ),
                ),
            ],
        )

    async def _refrescar_dashboard_async(self) -> None:
        tickets = await asyncio.to_thread(self.sla_service.recalcular_todos_los_tickets, False)
        kpis = await asyncio.to_thread(self.ticket_service.calcular_metricas_dashboard, tickets)
        dist_estado = kpis.get("distribucion_estado", {})

        abiertos = dist_estado.get("Abierto", 0) + dist_estado.get("Asignado", 0)
        en_proceso = dist_estado.get("En Proceso", 0)
        resueltos = dist_estado.get("Resuelto", 0) + dist_estado.get("Cerrado", 0)
        vencidos = kpis.get("tickets_vencidos_sla", 0)
        pct_sla = kpis.get("cumplimiento_sla_pct", 100.0)

        self.card_abiertos.data["lbl_badge"].value = str(abiertos)
        self.card_proceso.data["lbl_badge"].value = str(en_proceso)
        self.card_resueltos.data["lbl_badge"].value = str(resueltos)
        self.card_sla.data["lbl_badge"].value = f"{pct_sla:.0f}%"
        self.card_sla.data["lbl_sub"].value = f"{vencidos} vencidos"
        self.lbl_badge_sidebar.value = str(abiertos + en_proceso)

        por_cat = kpis.get("incidentes_por_categoria", {})
        total_t = max(len(tickets), 1)
        self.col_barras_cat.controls.clear()
        for cat, cant in list(por_cat.items()):
            prop = min(max(cant / total_t, 0.04), 1.0) if cant > 0 else 0.0
            self.col_barras_cat.controls.append(
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(cat, size=12, color=PALETA_FLET["text_dark"]),
                                ft.Text(f"{cant} tickets", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["ocean"]),
                            ],
                        ),
                        ft.ProgressBar(value=prop, height=6, color=PALETA_FLET["ocean"], bgcolor=PALETA_FLET["surface_soft"]),
                    ],
                )
            )
        self.page.update()

    # =========================================================================
    # VISTA 3: EXPORTAR REPORTES PDF (CALENDARIO VISUAL + ELIMINAR + PDF)
    # =========================================================================
    def _crear_vista_informes(self) -> ft.Control:
        self.lbl_fecha_desde = ft.Text(self.fecha_desde, size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_dark"])
        self.lbl_fecha_hasta = ft.Text(self.fecha_hasta, size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_dark"])

        btn_cal_desde = crear_boton_neutro(
            f"Desde: {self.fecha_desde}",
            ft.Icons.CALENDAR_MONTH_OUTLINED,
            lambda _e: self.page.show_dialog(self.dp_desde),
        )
        btn_cal_hasta = crear_boton_neutro(
            f"Hasta: {self.fecha_hasta}",
            ft.Icons.EVENT_OUTLINED,
            lambda _e: self.page.show_dialog(self.dp_hasta),
        )
        self._btn_cal_desde_ref = btn_cal_desde
        self._btn_cal_hasta_ref = btn_cal_hasta

        self.dd_rep_estado = ft.Dropdown(
            width=155,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            value="Todos",
            options=[
                ft.dropdown.Option("Todos", "Estado: Todos"),
                ft.dropdown.Option("Abierto", "Abierto"),
                ft.dropdown.Option("Asignado", "Asignado"),
                ft.dropdown.Option("En Proceso", "En Proceso"),
                ft.dropdown.Option("Resuelto", "Resuelto"),
                ft.dropdown.Option("Cerrado", "Cerrado"),
            ],
        )

        tecnicos = self.usuario_service.listar_tecnicos_activos()
        self.dd_rep_tecnico = ft.Dropdown(
            width=190,
            dense=True,
            text_size=12,
            border_radius=8,
            border_color=PALETA_FLET["border"],
            bgcolor=PALETA_FLET["surface"],
            color=PALETA_FLET["text_dark"],
            value="Todos",
            options=[ft.dropdown.Option("Todos", "Técnico: Todos")]
            + [ft.dropdown.Option(t.nombre_completo, t.nombre_completo) for t in tecnicos],
        )

        self.lista_reportes_ui = ft.ListView(expand=True, spacing=6)
        self.lbl_visor_rep_titulo = ft.Text("Seleccione o genere un reporte", size=14, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"])
        self.txt_visor_reporte = ft.TextField(
            multiline=True,
            read_only=True,
            expand=True,
            min_lines=16,
            text_size=12,
            text_style=ft.TextStyle(font_family="Consolas", color=PALETA_FLET["text_dark"]),
            bgcolor=PALETA_FLET["surface_soft"],
            border_color=PALETA_FLET["border"],
            border_radius=8,
        )

        barra_filtros = ft.Container(
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            btn_cal_desde,
                            btn_cal_hasta,
                            self.dd_rep_estado,
                            self.dd_rep_tecnico,
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            crear_boton_pildora(
                                "Generar Reporte",
                                ft.Icons.NOTE_ADD_OUTLINED,
                                PALETA_FLET["ocean"],
                                lambda _e: self.page.run_task(self._generar_reporte_async),
                            ),
                            crear_boton_pildora(
                                "Exportar a PDF",
                                ft.Icons.PICTURE_AS_PDF_OUTLINED,
                                PALETA_FLET["mint"],
                                lambda _e: self.page.run_task(self._exportar_pdf_async),
                            ),
                        ],
                    ),
                ],
            ),
        )

        panel_izq = ft.Container(
            width=330,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=14,
            content=ft.Column(
                spacing=10,
                expand=True,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Reportes Guardados", size=14, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                            crear_boton_neutro(
                                "Vaciar",
                                ft.Icons.DELETE_SWEEP_OUTLINED,
                                lambda _e: self._confirmar_vaciar_reportes(),
                                alto=28,
                            ),
                        ],
                    ),
                    ft.Divider(height=1, color=PALETA_FLET["border"]),
                    self.lista_reportes_ui,
                ],
            ),
        )

        panel_der = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=16,
            content=ft.Column(
                spacing=10,
                expand=True,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            self.lbl_visor_rep_titulo,
                            crear_boton_neutro(
                                "Eliminar",
                                ft.Icons.DELETE_OUTLINE_ROUNDED,
                                lambda _e: self._confirmar_eliminar_reporte_actual(),
                                alto=30,
                            ),
                        ],
                    ),
                    ft.Divider(height=1, color=PALETA_FLET["border"]),
                    self.txt_visor_reporte,
                ],
            ),
        )

        return ft.Column(
            spacing=14,
            expand=True,
            controls=[
                ft.Text("Reportes PDF", size=22, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                barra_filtros,
                ft.Row(spacing=14, expand=True, controls=[panel_izq, panel_der]),
            ],
        )

    def _al_cambiar_fecha_desde(self, e) -> None:
        val = e.control.value
        if val:
            self.fecha_desde = val.strftime("%Y-%m-%d")
            if hasattr(self, "_btn_cal_desde_ref"):
                self._btn_cal_desde_ref.content.controls[-1].value = f"Desde: {self.fecha_desde}"
            self.page.update()

    def _al_cambiar_fecha_hasta(self, e) -> None:
        val = e.control.value
        if val:
            self.fecha_hasta = val.strftime("%Y-%m-%d")
            if hasattr(self, "_btn_cal_hasta_ref"):
                self._btn_cal_hasta_ref.content.controls[-1].value = f"Hasta: {self.fecha_hasta}"
            self.page.update()

    async def _refrescar_reportes_async(self) -> None:
        reportes = await asyncio.to_thread(self.informe_service.listar_reportes_texto_plano)
        self.reportes_cache = {str(r.id): r for r in reportes}
        self.lista_reportes_ui.controls.clear()

        if not reportes:
            self.reporte_sel = None
            self.lbl_visor_rep_titulo.value = "Sin reportes almacenados"
            self.txt_visor_reporte.value = "Usa los selectores de fecha y pulsa 'Generar Reporte'."
            self.lista_reportes_ui.controls.append(
                ft.Container(
                    padding=20,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text("No hay reportes.", size=12, color=PALETA_FLET["text_muted"]),
                )
            )
        else:
            sel_id = str(self.reporte_sel.id) if self.reporte_sel and str(self.reporte_sel.id) in self.reportes_cache else str(reportes[0].id)
            for r in reportes:
                es_sel = str(r.id) == sel_id
                item = ft.Container(
                    bgcolor=PALETA_FLET["ocean_soft"] if es_sel else PALETA_FLET["surface_soft"],
                    border=ft.Border.all(1, PALETA_FLET["ocean"] if es_sel else PALETA_FLET["border"]),
                    border_radius=ft.BorderRadius.all(8),
                    padding=10,
                    ink=True,
                    on_click=lambda _e, rep=r: self._seleccionar_reporte(rep),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(f"{r.codigo_reporte} · {r.total_tickets} tickets", size=12, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                                    ft.Text(f"{r.fecha_inicio} a {r.fecha_fin}", size=11, color=PALETA_FLET["text_muted"]),
                                ],
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                icon_color=PALETA_FLET["danger"],
                                icon_size=18,
                                tooltip="Eliminar reporte",
                                on_click=lambda _e, rep=r: self._confirmar_eliminar_reporte(rep),
                            ),
                        ],
                    ),
                )
                self.lista_reportes_ui.controls.append(item)
            self._seleccionar_reporte(self.reportes_cache[sel_id], actualizar_lista=False)
        self.page.update()

    def _seleccionar_reporte(self, rep: ReporteTextoPlano, actualizar_lista: bool = True) -> None:
        self.reporte_sel = rep
        self.lbl_visor_rep_titulo.value = f"{rep.codigo_reporte} ({rep.total_tickets} tickets)"
        self.txt_visor_reporte.value = rep.contenido_texto_plano
        self.page.update()
        if actualizar_lista:
            self.page.run_task(self._refrescar_reportes_async)

    def _confirmar_eliminar_reporte_actual(self) -> None:
        if not self.reporte_sel:
            self._notificar("Seleccione primero un reporte.", PALETA_FLET["amber"])
            return
        self._confirmar_eliminar_reporte(self.reporte_sel)

    def _confirmar_eliminar_reporte(self, rep: ReporteTextoPlano) -> None:
        def _si(_e):
            self.page.pop_dialog()
            self.informe_service.eliminar_reporte(
                rep.id,
                usuario_autor=self.usuario_actual.nombre_completo if self.usuario_actual else "Técnico",
            )
            self.reporte_sel = None
            self._notificar(f"Reporte {rep.codigo_reporte} eliminado.", PALETA_FLET["success"])
            self.page.run_task(self._refrescar_reportes_async)

        dlg = ft.AlertDialog(
            title=ft.Text("Eliminar Reporte"),
            content=ft.Text(f"¿Desea eliminar el reporte {rep.codigo_reporte} de Firebase?"),
            actions=[
                ft.TextButton(content="Cancelar", on_click=lambda _e: self.page.pop_dialog()),
                ft.FilledButton(content="Eliminar", bgcolor=PALETA_FLET["danger"], on_click=_si),
            ],
        )
        self.page.show_dialog(dlg)

    def _confirmar_vaciar_reportes(self) -> None:
        if not self.reportes_cache:
            self._notificar("No hay reportes para eliminar.", PALETA_FLET["amber"])
            return

        def _si(_e):
            self.page.pop_dialog()
            self.informe_service.vaciar_reportes(
                usuario_autor=self.usuario_actual.nombre_completo if self.usuario_actual else "Técnico",
            )
            self.reporte_sel = None
            self._notificar("Todos los reportes fueron eliminados.", PALETA_FLET["success"])
            self.page.run_task(self._refrescar_reportes_async)

        dlg = ft.AlertDialog(
            title=ft.Text("Vaciar Reportes"),
            content=ft.Text(f"¿Desea eliminar todos los reportes ({len(self.reportes_cache)}) de Firebase?"),
            actions=[
                ft.TextButton(content="Cancelar", on_click=lambda _e: self.page.pop_dialog()),
                ft.FilledButton(content="Vaciar Todo", bgcolor=PALETA_FLET["danger"], on_click=_si),
            ],
        )
        self.page.show_dialog(dlg)

    async def _generar_reporte_async(self) -> None:
        if not self.usuario_actual:
            return
        ok, msg, nuevo = await asyncio.to_thread(
            self.informe_service.generar_y_guardar_en_texto_plano,
            self.fecha_desde,
            self.fecha_hasta,
            self.dd_rep_estado.value or "Todos",
            self.dd_rep_tecnico.value or "Todos",
            self.usuario_actual.nombre_completo,
            self.usuario_actual.rol,
        )
        if not ok or not nuevo:
            self._notificar(msg, PALETA_FLET["amber"])
            return
        self.reporte_sel = nuevo
        self._notificar(f"Reporte {nuevo.codigo_reporte} guardado en Firebase.", PALETA_FLET["success"])
        await self._refrescar_reportes_async()

    async def _exportar_pdf_async(self) -> None:
        if not self.reporte_sel or not self.usuario_actual:
            self._notificar("Seleccione o genere primero un reporte.", PALETA_FLET["amber"])
            return
        nombre_def = f"Informe_ServiceDesk_{self.reporte_sel.codigo_reporte}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        ruta = await self._file_picker.save_file(
            dialog_title="Exportar Informe a PDF",
            file_name=nombre_def,
            allowed_extensions=["pdf"],
        )
        if not ruta:
            return
        ok, msg = await asyncio.to_thread(
            self.informe_service.convertir_texto_plano_a_pdf,
            self.reporte_sel.contenido_texto_plano,
            ruta,
            self.usuario_actual.nombre_completo,
        )
        if not ok:
            self._notificar(msg, PALETA_FLET["danger"])
            return
        self._notificar(f"PDF exportado: {os.path.basename(ruta)}", PALETA_FLET["success"])
        try:
            os.startfile(ruta)  # type: ignore[attr-defined]
        except Exception:
            pass

    # =========================================================================
    # VISTA 4: GESTIÓN DE USUARIOS Y CONTRASEÑAS (SOLO ADMINISTRADOR)
    # =========================================================================
    def _crear_vista_usuarios(self) -> ft.Control:
        self.lbl_usr_form_titulo = ft.Text(
            "Crear Nuevo Usuario",
            size=15,
            weight=ft.FontWeight.BOLD,
            color=PALETA_FLET["text_dark"],
        )
        self.txt_usr_username = ft.TextField(
            label="Usuario (username)",
            hint_text="Ej: empleado3 o tecnico2",
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            dense=True,
        )
        self.txt_usr_nombre = ft.TextField(
            label="Nombre completo",
            hint_text="Ej: María Fernanda Gómez (Sistemas)",
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            dense=True,
        )
        self.txt_usr_email = ft.TextField(
            label="Correo electrónico",
            hint_text="usuario@unitropico.edu.co",
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            dense=True,
        )
        self.dd_usr_rol = ft.Dropdown(
            label="Rol en el sistema",
            value="Usuario solicitante",
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            dense=True,
            expand=True,
            options=[
                ft.dropdown.Option("Usuario solicitante", "Usuario solicitante (Empleado)"),
                ft.dropdown.Option("Técnico de soporte", "Técnico de soporte"),
                ft.dropdown.Option("Administrador", "Administrador (Super Usuario)"),
            ],
        )
        self.txt_usr_password = ft.TextField(
            label="Contraseña",
            hint_text="Escribe o edita la contraseña",
            text_size=12,
            border_radius=8,
            bgcolor=PALETA_FLET["input_bg"],
            color=PALETA_FLET["text_dark"],
            border_color=PALETA_FLET["border"],
            focused_border_color=PALETA_FLET["ocean"],
            dense=True,
        )

        self.lista_usuarios_ui = ft.ListView(expand=True, spacing=0)
        self.btn_toggle_claves = crear_boton_neutro(
            "Ocultar claves" if self.mostrar_claves_tabla else "Ver claves",
            ft.Icons.VISIBILITY_OFF_OUTLINED if self.mostrar_claves_tabla else ft.Icons.VISIBILITY_OUTLINED,
            lambda _e: self._alternar_visibilidad_claves(),
        )

        tarjeta_form = ft.Container(
            width=350,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.all(16),
            content=ft.Column(
                spacing=12,
                tight=True,
                controls=[
                    self.lbl_usr_form_titulo,
                    self.txt_usr_username,
                    self.txt_usr_nombre,
                    self.txt_usr_email,
                    ft.Row(controls=[self.dd_usr_rol]),
                    self.txt_usr_password,
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Container(
                                expand=True,
                                content=crear_boton_pildora(
                                    "Guardar Usuario",
                                    ft.Icons.SAVE_OUTLINED,
                                    PALETA_FLET["ocean"],
                                    lambda _e: self.page.run_task(self._guardar_usuario_async),
                                    alto=38,
                                ),
                            ),
                            crear_boton_neutro(
                                "Nuevo",
                                ft.Icons.ADD_ROUNDED,
                                lambda _e: self._limpiar_form_usuario(),
                                alto=38,
                            ),
                        ],
                    ),
                ],
            ),
        )

        cabecera_tabla = ft.Container(
            bgcolor=PALETA_FLET["surface_soft"],
            padding=ft.Padding.symmetric(horizontal=14, vertical=9),
            border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
            content=ft.Row(
                spacing=10,
                controls=[
                    ft.Container(width=115, content=ft.Text("Usuario", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(expand=True, content=ft.Text("Nombre / Correo", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=125, content=ft.Text("Rol", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=110, content=ft.Text("Contraseña", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=72, content=ft.Text("Estado", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                    ft.Container(width=112, alignment=ft.Alignment.CENTER_RIGHT, content=ft.Text("Acciones", size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_muted"])),
                ],
            ),
        )

        tarjeta_lista = ft.Container(
            expand=True,
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(10),
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[cabecera_tabla, self.lista_usuarios_ui],
            ),
        )

        return ft.Column(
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
                                ft.Text("Usuarios y Claves", size=22, weight=ft.FontWeight.BOLD, color=PALETA_FLET["text_dark"]),
                                ft.Text(
                                    "Crea, edita y administra todas las cuentas y contraseñas del sistema en tiempo real.",
                                    size=12,
                                    color=PALETA_FLET["text_muted"],
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=8,
                            controls=[
                                self.btn_toggle_claves,
                                crear_boton_neutro(
                                    "Actualizar",
                                    ft.Icons.REFRESH_ROUNDED,
                                    lambda _e: self.page.run_task(self._refrescar_usuarios_async),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Row(
                    spacing=16,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[tarjeta_form, tarjeta_lista],
                ),
            ],
        )

    def _alternar_visibilidad_claves(self) -> None:
        self.mostrar_claves_tabla = not self.mostrar_claves_tabla
        if hasattr(self, "btn_toggle_claves"):
            self.btn_toggle_claves.content.controls[0].name = (
                ft.Icons.VISIBILITY_OFF_OUTLINED if self.mostrar_claves_tabla else ft.Icons.VISIBILITY_OUTLINED
            )
            self.btn_toggle_claves.content.controls[-1].value = (
                "Ocultar claves" if self.mostrar_claves_tabla else "Ver claves"
            )
        self.page.run_task(self._refrescar_usuarios_async)

    def _limpiar_form_usuario(self) -> None:
        self.usuario_edit_id = None
        self.lbl_usr_form_titulo.value = "Crear Nuevo Usuario"
        self.txt_usr_username.value = ""
        self.txt_usr_nombre.value = ""
        self.txt_usr_email.value = ""
        self.dd_usr_rol.value = "Usuario solicitante"
        self.txt_usr_password.value = ""
        self.page.update()

    def _cargar_usuario_en_form(self, u: Usuario) -> None:
        self.usuario_edit_id = str(u.id)
        self.lbl_usr_form_titulo.value = f"Editando: {u.username}"
        self.txt_usr_username.value = u.username
        self.txt_usr_nombre.value = u.nombre_completo
        self.txt_usr_email.value = u.email
        self.dd_usr_rol.value = u.rol
        self.txt_usr_password.value = u.password_visible or ""
        self.page.update()

    async def _refrescar_usuarios_async(self) -> None:
        usuarios = await asyncio.to_thread(self.usuario_service.listar_usuarios)
        self.usuarios_cache = {str(u.id): u for u in usuarios}
        self.lista_usuarios_ui.controls.clear()

        if not usuarios:
            self.lista_usuarios_ui.controls.append(
                ft.Container(
                    padding=30,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text("No hay usuarios registrados.", size=13, color=PALETA_FLET["text_muted"]),
                )
            )
        else:
            for u in usuarios:
                clave_mostrar = (
                    (u.password_visible or "••••••")
                    if self.mostrar_claves_tabla
                    else "••••••••"
                )
                es_sel = self.usuario_edit_id == str(u.id)
                badge_activo = ft.Container(
                    bgcolor=PALETA_FLET["success_soft"] if u.activo else PALETA_FLET["danger_soft"],
                    border_radius=ft.BorderRadius.all(6),
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    content=ft.Text(
                        "Activo" if u.activo else "Inactivo",
                        size=10,
                        weight=ft.FontWeight.W_600,
                        color=PALETA_FLET["success"] if u.activo else PALETA_FLET["danger"],
                    ),
                )
                fila = ft.Container(
                    bgcolor=PALETA_FLET["ocean_soft"] if es_sel else PALETA_FLET["surface"],
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                    border=ft.Border.only(bottom=ft.BorderSide(1, PALETA_FLET["border"])),
                    ink=True,
                    on_click=lambda _e, usr=u: self._cargar_usuario_en_form(usr),
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=115,
                                content=ft.Text(
                                    u.username,
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                    color=PALETA_FLET["ocean"],
                                    no_wrap=True,
                                ),
                            ),
                            ft.Container(
                                expand=True,
                                content=ft.Column(
                                    spacing=1,
                                    tight=True,
                                    controls=[
                                        ft.Text(u.nombre_completo, size=12, weight=ft.FontWeight.W_600, color=PALETA_FLET["text_dark"], no_wrap=True),
                                        ft.Text(u.email, size=11, color=PALETA_FLET["text_muted"], no_wrap=True),
                                    ],
                                ),
                            ),
                            ft.Container(
                                width=125,
                                content=ft.Text(u.rol, size=11, color=PALETA_FLET["text_dark"], no_wrap=True),
                            ),
                            ft.Container(
                                width=110,
                                content=ft.Text(
                                    clave_mostrar,
                                    size=12,
                                    font_family="Consolas",
                                    weight=ft.FontWeight.W_600,
                                    color=PALETA_FLET["text_dark"],
                                    no_wrap=True,
                                ),
                            ),
                            ft.Container(width=72, content=badge_activo),
                            ft.Container(
                                width=112,
                                content=ft.Row(
                                    alignment=ft.MainAxisAlignment.END,
                                    spacing=0,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.EDIT_OUTLINED,
                                            icon_size=17,
                                            icon_color=PALETA_FLET["ocean"],
                                            tooltip="Editar usuario y clave",
                                            on_click=lambda _e, usr=u: self._cargar_usuario_en_form(usr),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.TOGGLE_ON_OUTLINED if u.activo else ft.Icons.TOGGLE_OFF_OUTLINED,
                                            icon_size=19,
                                            icon_color=PALETA_FLET["success"] if u.activo else PALETA_FLET["text_muted"],
                                            tooltip="Desactivar cuenta" if u.activo else "Activar cuenta",
                                            on_click=lambda _e, usr=u: self.page.run_task(self._alternar_estado_usuario_async, usr),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                            icon_size=17,
                                            icon_color=PALETA_FLET["danger"],
                                            tooltip="Eliminar usuario",
                                            on_click=lambda _e, usr=u: self._confirmar_eliminar_usuario(usr),
                                        ),
                                    ],
                                ),
                            ),
                        ],
                    ),
                )
                self.lista_usuarios_ui.controls.append(fila)
        self.page.update()

    async def _guardar_usuario_async(self) -> None:
        if not self.usuario_actual:
            return
        username = (self.txt_usr_username.value or "").strip()
        nombre = (self.txt_usr_nombre.value or "").strip()
        email = (self.txt_usr_email.value or "").strip()
        rol = self.dd_usr_rol.value or "Usuario solicitante"
        pwd = (self.txt_usr_password.value or "").strip()

        if self.usuario_edit_id:
            ok, msg = await asyncio.to_thread(
                self.usuario_service.actualizar_usuario,
                self.usuario_edit_id,
                username,
                nombre,
                email,
                rol,
                pwd,
                self.usuario_actual.nombre_completo,
            )
        else:
            ok, msg, _nuevo = await asyncio.to_thread(
                self.usuario_service.crear_usuario,
                username,
                nombre,
                email,
                rol,
                pwd,
                self.usuario_actual.nombre_completo,
            )

        if not ok:
            self._notificar(msg, PALETA_FLET["danger"])
            return

        self._notificar(msg, PALETA_FLET["success"])
        self._limpiar_form_usuario()
        await self._refrescar_usuarios_async()

    async def _alternar_estado_usuario_async(self, u: Usuario) -> None:
        if not self.usuario_actual:
            return
        if str(u.id) == "1" and u.activo:
            self._notificar("No se puede desactivar el Super Administrador principal.", PALETA_FLET["amber"])
            return
        ok, msg = await asyncio.to_thread(
            self.usuario_service.cambiar_estado_usuario,
            u.id,
            not u.activo,
            self.usuario_actual.nombre_completo,
        )
        self._notificar(msg, PALETA_FLET["success"] if ok else PALETA_FLET["danger"])
        await self._refrescar_usuarios_async()

    def _confirmar_eliminar_usuario(self, u: Usuario) -> None:
        if str(u.id) == "1":
            self._notificar("No se puede eliminar la cuenta Super Administrador principal.", PALETA_FLET["amber"])
            return

        def _si(_e):
            self.page.pop_dialog()
            ok, msg = self.usuario_service.eliminar_usuario(
                u.id,
                usuario_autor=self.usuario_actual.nombre_completo if self.usuario_actual else "Administrador",
            )
            if ok and self.usuario_edit_id == str(u.id):
                self._limpiar_form_usuario()
            self._notificar(msg, PALETA_FLET["success"] if ok else PALETA_FLET["danger"])
            self.page.run_task(self._refrescar_usuarios_async)

        dlg = ft.AlertDialog(
            title=ft.Text("Eliminar Usuario"),
            content=ft.Text(f"¿Desea eliminar permanentemente la cuenta '{u.username}' ({u.nombre_completo})?"),
            actions=[
                ft.TextButton(content="Cancelar", on_click=lambda _e: self.page.pop_dialog()),
                ft.FilledButton(content="Eliminar", bgcolor=PALETA_FLET["danger"], on_click=_si),
            ],
        )
        self.page.show_dialog(dlg)

    # =========================================================================
    # BUCLE DE EVENTOS EN TIEMPO REAL
    # =========================================================================
    async def _bucle_eventos_y_actualizacion_async(self) -> None:
        ticks = 0
        while self._corriendo and self.usuario_actual is not None:
            hubo_evento = False
            try:
                while True:
                    ev = self.coordinador.cola_eventos_gui.get_nowait()
                    tipo = ev.get("tipo")
                    if tipo in ("NUEVO_TICKET_RED", "TICKET_ACTUALIZADO", "SLA_RECALCULADO", "FIREBASE_SINCRONIZADO", "NUEVO_MENSAJE_CHAT"):
                        hubo_evento = True
            except queue.Empty:
                pass

            if hubo_evento:
                if self.modulo_actual == "dashboard":
                    await self._refrescar_dashboard_async()
                elif self.modulo_actual == "tickets":
                    await self._refrescar_tickets_async()
                    if self.mostrando_detalle_ticket:
                        await self._refrescar_chat_ticket_async(False)
                elif self.modulo_actual == "usuarios" and self._es_admin():
                    await self._refrescar_usuarios_async()
                elif self.modulo_actual == "informes" and self._es_admin():
                    await self._refrescar_reportes_async()
            elif self.modulo_actual == "tickets" and self.mostrando_detalle_ticket and self.ticket_sel is not None:
                await self._refrescar_chat_ticket_async(False)
            elif ticks % 4 == 0 and self.modulo_actual == "tickets":
                await self._refrescar_tickets_async()

            ticks += 1
            await asyncio.sleep(1.0)


def ejecutar_app_tecnico_flet(
    componentes: tuple,
    auto_login_tecnico: bool = False,
    abrir_empleado_al_iniciar: bool = False,
    auto_login_admin: bool = False,
) -> None:
    def _main(page: ft.Page):
        app = AppTecnicoFlet(
            page,
            componentes=componentes,
            auto_login_tecnico=auto_login_tecnico,
            abrir_empleado_al_iniciar=abrir_empleado_al_iniciar,
            auto_login_admin=auto_login_admin,
        )

        def _on_disconnect(_e):
            app._corriendo = False
            componentes[7].detener_hilos()
            componentes[8].detener()

        page.on_disconnect = _on_disconnect

    ft.run(_main)
