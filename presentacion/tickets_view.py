"""
Bandeja de Tickets del Técnico de Soporte — Estilo Web Dashboard Minimalista (Modo Claro)
Inspirado en Rideway v1.0:
- Encabezado minimalista con ícono cuadrado azul.
- 4 tarjetas KPI blancas minimalistas con números grandes centrados.
- Tabla blanca limpia a la izquierda y tarjeta de resolución con franja de estado a la derecha.
- Cero emojis y amplio espacio en blanco.
"""

import csv
from datetime import datetime
from tkinter import ttk, messagebox, filedialog
from typing import Optional, Dict, Any
import customtkinter as ctk
from modelos.entidades import Usuario, Ticket, MensajeChatTicket
from servicios.servicios_negocio import TicketService, ActivoService, UsuarioService
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion.chatbot_claro_popup import IconoAgenteIACanvas, AvatarUsuarioCoralCanvas
from presentacion.tema import (
    PALETA,
    EncabezadoSeccionMinimalista,
    TarjetaKPIMinimalista,
)


class TicketsView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        usuario_actual: Usuario,
        ticket_service: TicketService,
        activo_service: ActivoService,
        usuario_service: UsuarioService,
        cliente_tcp: ClienteTCPTickets,
        ip_lan_servidor: str = "127.0.0.1",
    ):
        super().__init__(master, fg_color="transparent")
        self.usuario_actual = usuario_actual
        self.ticket_service = ticket_service
        self.activo_service = activo_service
        self.usuario_service = usuario_service
        self.cliente_tcp = cliente_tcp
        self.ip_lan_servidor = ip_lan_servidor

        self.tickets_cache: Dict[str, Ticket] = {}
        self.ticket_seleccionado: Optional[Ticket] = None
        self.filtro_texto_actual: str = ""
        self.modo_panel_derecho: str = "solucion"  # "solucion" o "chat"
        self._ticket_id_chat_renderizado: Optional[str] = None
        self._ids_mensajes_renderizados_tec: set[str] = set()
        self._aviso_vacio_chat_tec: Optional[ctk.CTkFrame] = None
        self._suprimir_evento_seleccion: bool = False
        self._enviando_mensaje_tec: bool = False

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)

        self._construir_encabezado()
        self._construir_tarjetas_resumen()
        self._construir_barra_filtros()
        self._construir_panel_tabla()
        self._construir_panel_resolucion()
        self.refrescar_por_red()
        self.after(2000, self._ciclo_sondeo_chat_tecnico)

    def _construir_encabezado(self) -> None:
        self.banner = EncabezadoSeccionMinimalista(
            self,
            titulo="Bandeja de Tickets",
            subtitulo="ServiceDesk  |  Atención de solicitudes asignadas automáticamente",
            etiqueta_derecha="Sincronizado",
        )
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

    def _construir_tarjetas_resumen(self) -> None:
        fila_kpi = ctk.CTkFrame(self, fg_color="transparent")
        fila_kpi.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        fila_kpi.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.kpi_total = TarjetaKPIMinimalista(
            fila_kpi, "Tickets en Bandeja", "0", "Asignados automáticamente", "#0062FF"
        )
        self.kpi_total.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.kpi_proceso = TarjetaKPIMinimalista(
            fila_kpi, "En Atención Activa", "0", "Abiertos o en proceso", "#0062FF"
        )
        self.kpi_proceso.grid(row=0, column=1, sticky="nsew", padx=8)

        self.kpi_alertas = TarjetaKPIMinimalista(
            fila_kpi, "Alertas de SLA", "0", "Por vencer o vencidos", "#F43F5E"
        )
        self.kpi_alertas.grid(row=0, column=2, sticky="nsew", padx=8)

        self.kpi_resueltos = TarjetaKPIMinimalista(
            fila_kpi, "Operaciones Resueltas", "0", "Casos completados", "#10B981"
        )
        self.kpi_resueltos.grid(row=0, column=3, sticky="nsew", padx=(8, 0))

    def _construir_barra_filtros(self) -> None:
        barra = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        barra.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 14))

        fila = ctk.CTkFrame(barra, fg_color="transparent")
        fila.pack(fill="x", padx=16, pady=10)

        ctk.CTkLabel(
            fila, text="ESTADO", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(4, 6))
        self.filtro_estado = ctk.CTkOptionMenu(
            fila,
            width=120,
            height=30,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            values=["Todos"] + TicketService.ESTADOS_VALIDOS,
            command=lambda _v: self.refrescar_por_red(),
        )
        self.filtro_estado.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            fila, text="PRIORIDAD", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(4, 6))
        self.filtro_prioridad = ctk.CTkOptionMenu(
            fila,
            width=110,
            height=30,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            values=["Todas", "Crítica", "Alta", "Media", "Baja"],
            command=lambda _v: self.refrescar_por_red(),
        )
        self.filtro_prioridad.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            fila, text="SLA", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(4, 6))
        self.filtro_sla = ctk.CTkOptionMenu(
            fila,
            width=115,
            height=30,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            values=["Todos", "A tiempo", "Por vencer", "Vencido"],
            command=lambda _v: self.refrescar_por_red(),
        )
        self.filtro_sla.pack(side="left", padx=(0, 12))

        ctk.CTkButton(
            fila,
            text="Exportar CSV",
            width=110,
            height=30,
            corner_radius=6,
            fg_color="#F8FAFC",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._exportar_excel,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            fila,
            text="Actualizar",
            width=100,
            height=30,
            corner_radius=6,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._recalcular_sla_via_socket,
        ).pack(side="right")

    def _construir_panel_tabla(self) -> None:
        panel_izq = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        panel_izq.grid(row=3, column=0, sticky="nsew", padx=(0, 10))
        panel_izq.grid_rowconfigure(1, weight=1)
        panel_izq.grid_columnconfigure(0, weight=1)

        cab = ctk.CTkFrame(panel_izq, fg_color="transparent")
        cab.grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(14, 8))

        ctk.CTkLabel(
            cab,
            text="Solicitudes Registradas",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left")

        ctk.CTkLabel(
            cab,
            text="Rojo: Vencido   |   Ámbar: Por vencer   |   Verde: A tiempo",
            font=ctk.CTkFont(size=11),
            text_color="#64748B",
        ).pack(side="right")

        columnas = ("codigo", "titulo", "categoria", "prioridad", "estado", "sla", "tecnico")
        self.tabla = ttk.Treeview(
            panel_izq,
            columns=columnas,
            show="headings",
            style="ServiceDesk.Treeview",
        )
        definiciones = [
            ("codigo", "CÓDIGO", 85, "center"),
            ("titulo", "ASUNTO", 220, "w"),
            ("categoria", "CATEGORÍA", 105, "center"),
            ("prioridad", "PRIORIDAD", 85, "center"),
            ("estado", "ESTADO", 95, "center"),
            ("sla", "SLA", 95, "center"),
            ("tecnico", "TÉCNICO ASIGNADO", 150, "w"),
        ]
        for col_id, texto, ancho, alin in definiciones:
            self.tabla.heading(col_id, text=texto)
            self.tabla.column(col_id, width=ancho, anchor=alin)

        self.tabla.tag_configure("sla_a_tiempo", foreground="#1E293B")
        self.tabla.tag_configure("sla_por_vencer", foreground="#D97706")
        self.tabla.tag_configure("sla_vencido", foreground="#E11D48")

        scroll_y = ttk.Scrollbar(panel_izq, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)

        self.tabla.grid(row=1, column=0, sticky="nsew", padx=(14, 0), pady=(0, 14))
        scroll_y.grid(row=1, column=1, sticky="ns", padx=(0, 12), pady=(0, 14))
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar_fila)

    def _construir_panel_resolucion(self) -> None:
        panel_der = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        panel_der.grid(row=3, column=1, sticky="nsew", padx=(10, 0))
        panel_der.grid_rowconfigure(2, weight=1)
        panel_der.grid_columnconfigure(0, weight=1)

        # 1. Cabecera de estado del ticket seleccionado
        self.header_estado_card = ctk.CTkFrame(
            panel_der,
            height=56,
            corner_radius=8,
            fg_color="#F8FAFC",
        )
        self.header_estado_card.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        self.header_estado_card.pack_propagate(False)

        self.lbl_codigo_detalle = ctk.CTkLabel(
            self.header_estado_card,
            text="Seleccione una solicitud",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        )
        self.lbl_codigo_detalle.pack(anchor="w", padx=16, pady=(8, 0))

        self.lbl_sub_detalle = ctk.CTkLabel(
            self.header_estado_card,
            text="Haga clic en un ticket de la tabla para ver su información",
            font=ctk.CTkFont(size=11),
            text_color="#64748B",
        )
        self.lbl_sub_detalle.pack(anchor="w", padx=16, pady=(0, 6))

        # 2. Barra de pestañas superior bien visible: "Detalles y Solución" vs "✦ Chat en Vivo"
        barra_tabs = ctk.CTkFrame(panel_der, fg_color="#F1F5F9", corner_radius=8, height=36)
        barra_tabs.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        barra_tabs.grid_columnconfigure((0, 1), weight=1)

        self.btn_tab_solucion = ctk.CTkButton(
            barra_tabs,
            text="Detalles y Solución",
            height=30,
            corner_radius=6,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self.cambiar_pestana_panel_derecho("solucion"),
        )
        self.btn_tab_solucion.grid(row=0, column=0, sticky="ew", padx=(3, 2), pady=3)

        self.btn_tab_chat = ctk.CTkButton(
            barra_tabs,
            text="✦ Chat en Vivo (0)",
            height=30,
            corner_radius=6,
            fg_color="transparent",
            hover_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self.cambiar_pestana_panel_derecho("chat"),
        )
        self.btn_tab_chat.grid(row=0, column=1, sticky="ew", padx=(2, 3), pady=3)

        # 3A. Contenedor Pestaña 1: Detalles y Solución (Layout Grid adaptable para que Guardar Solución siempre sea visible)
        self.contenedor_tab_solucion = ctk.CTkFrame(panel_der, fg_color="transparent")
        self.contenedor_tab_solucion.grid(row=2, column=0, sticky="nsew")
        self.contenedor_tab_solucion.grid_columnconfigure(0, weight=1)
        self.contenedor_tab_solucion.grid_rowconfigure(0, weight=2)
        self.contenedor_tab_solucion.grid_rowconfigure(3, weight=1)

        self.txt_info_ticket = ctk.CTkTextbox(
            self.contenedor_tab_solucion,
            height=64,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_width=1,
            border_color="#E6EAF0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.txt_info_ticket.grid(row=0, column=0, sticky="nsew", padx=16, pady=(0, 6))
        self.txt_info_ticket.configure(state="disabled")

        bloque_estado = ctk.CTkFrame(self.contenedor_tab_solucion, fg_color="transparent")
        bloque_estado.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))

        ctk.CTkLabel(
            bloque_estado,
            text="ESTADO DE LA SOLICITUD",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
        ).pack(anchor="w", pady=(0, 3))

        self.combo_nuevo_estado = ctk.CTkSegmentedButton(
            bloque_estado,
            values=["Asignado", "En Proceso", "Resuelto", "Cerrado"],
            height=30,
            fg_color="#F1F5F9",
            selected_color="#0062FF",
            selected_hover_color="#0051D5",
            unselected_color="#F1F5F9",
            unselected_hover_color="#E2E8F0",
            text_color="#FFFFFF",
        )
        self.combo_nuevo_estado.set("En Proceso")
        self.combo_nuevo_estado.pack(fill="x")

        ctk.CTkLabel(
            self.contenedor_tab_solucion,
            text="NOTA TÉCNICA DE SOLUCIÓN",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B",
        ).grid(row=2, column=0, sticky="w", padx=16, pady=(0, 3))

        self.txt_nota_solucion = ctk.CTkTextbox(
            self.contenedor_tab_solucion,
            height=46,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.txt_nota_solucion.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 8))

        fila_acciones_sol = ctk.CTkFrame(self.contenedor_tab_solucion, fg_color="transparent")
        fila_acciones_sol.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))
        fila_acciones_sol.grid_columnconfigure((0, 1), weight=1)

        self.btn_actualizar_estado = ctk.CTkButton(
            fila_acciones_sol,
            text="Guardar Solución",
            height=36,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._actualizar_estado_via_socket,
        )
        self.btn_actualizar_estado.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.btn_ir_a_chat = ctk.CTkButton(
            fila_acciones_sol,
            text="✦ Abrir Chat en Vivo",
            height=36,
            corner_radius=8,
            fg_color="#EBF3FF",
            hover_color="#DBEAFE",
            border_width=1,
            border_color="#BFDBFE",
            text_color="#0062FF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self.cambiar_pestana_panel_derecho("chat"),
        )
        self.btn_ir_a_chat.grid(row=0, column=1, sticky="ew", padx=(5, 0))

        # 3B. Contenedor Pestaña 2: Chat en Vivo Estilizado (Estilo AI Agent)
        self.contenedor_tab_chat = ctk.CTkFrame(
            panel_der,
            corner_radius=14,
            fg_color="#F4F6FA",
            border_width=1,
            border_color="#E2E8F0",
        )
        self.contenedor_tab_chat.grid_rowconfigure(0, weight=1)
        self.contenedor_tab_chat.grid_columnconfigure(0, weight=1)

        self.area_burbujas_tecnico = ctk.CTkScrollableFrame(
            self.contenedor_tab_chat,
            corner_radius=0,
            fg_color="#F4F6FA",
            scrollbar_button_color="#CBD5E1",
            scrollbar_button_hover_color="#94A3B8",
        )
        self.area_burbujas_tecnico.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 4))
        self.area_burbujas_tecnico.grid_columnconfigure(0, weight=1)

        barra_input_tec = ctk.CTkFrame(
            self.contenedor_tab_chat,
            height=50,
            corner_radius=16,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E2E8F0",
        )
        barra_input_tec.grid(row=1, column=0, sticky="ew", padx=10, pady=(2, 10))
        barra_input_tec.grid_propagate(False)

        self.entry_mensaje_tecnico = ctk.CTkEntry(
            barra_input_tec,
            height=32,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=0,
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.entry_mensaje_tecnico.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=9)
        self.entry_mensaje_tecnico.bind("<Return>", lambda _e: self._enviar_mensaje_chat_tecnico())

        self.btn_enviar_chat_tecnico = ctk.CTkButton(
            barra_input_tec,
            text="Enviar",
            width=72,
            height=32,
            corner_radius=12,
            fg_color="#1E6BFF",
            hover_color="#1554D1",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._enviar_mensaje_chat_tecnico,
        )
        self.btn_enviar_chat_tecnico.pack(side="right", padx=(0, 8), pady=9)

    def cambiar_pestana_panel_derecho(self, modo: str) -> None:
        self.modo_panel_derecho = modo
        if modo == "chat":
            self.contenedor_tab_solucion.grid_forget()
            self.contenedor_tab_chat.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 12))
            self.btn_tab_chat.configure(fg_color="#0062FF", text_color="#FFFFFF", hover_color="#0051D5")
            self.btn_tab_solucion.configure(fg_color="transparent", text_color="#1E293B", hover_color="#E2E8F0")
            self.refrescar_chat_ticket_actual(forzar_render=False)
            self._solicitar_scroll_chat_tecnico()
        else:
            self.contenedor_tab_chat.grid_forget()
            self.contenedor_tab_solucion.grid(row=2, column=0, sticky="nsew")
            self.btn_tab_solucion.configure(fg_color="#0062FF", text_color="#FFFFFF", hover_color="#0051D5")
            self.btn_tab_chat.configure(fg_color="transparent", text_color="#1E293B", hover_color="#E2E8F0")

    def aplicar_busqueda_externa(self, texto: str) -> None:
        self.filtro_texto_actual = texto
        self.refrescar_por_red()

    def refrescar_por_red(self) -> None:
        tecnico_filtro = None
        if hasattr(self, "seg_alcance") and self.seg_alcance.get() == "Mis Asignados":
            if self.usuario_actual.rol == "Técnico de soporte":
                tecnico_filtro = self.usuario_actual.id

        filtros = {
            "texto_busqueda": self.filtro_texto_actual,
            "estado": self.filtro_estado.get(),
            "prioridad": self.filtro_prioridad.get(),
            "estado_sla": self.filtro_sla.get(),
            "solicitante_id": None,
            "tecnico_id": tecnico_filtro,
        }

        def _al_recibir(resp: Dict[str, Any]):
            self.after(0, lambda: self._actualizar_tabla_gui(resp))

        self.cliente_tcp.enviar_comando_asincrono("LISTAR_TICKETS", filtros, _al_recibir)

    def _recalcular_sla_via_socket(self) -> None:
        def _al_recibir(resp: Dict[str, Any]):
            self.after(0, lambda: self._actualizar_tabla_gui(resp))

        self.cliente_tcp.enviar_comando_asincrono("RECALCULAR_SLA", {}, _al_recibir)

    def _actualizar_tabla_gui(self, resp: Dict[str, Any]) -> None:
        if not resp.get("ok"):
            self.banner.actualizar_textos(etiqueta_derecha="Sin conexión")
            return

        lista_dicts = resp.get("tickets", [])
        self.banner.actualizar_textos(etiqueta_derecha=f"{len(lista_dicts)} tickets")

        for item in self.tabla.get_children():
            self.tabla.delete(item)
        self.tickets_cache.clear()

        en_proceso = 0
        alertas = 0
        resueltos = 0

        for d in lista_dicts:
            t = Ticket.from_dict(d)
            self.tickets_cache[t.id] = t

            if t.estado in ("Abierto", "Asignado", "En Proceso"):
                en_proceso += 1
            if t.estado in ("Resuelto", "Cerrado"):
                resueltos += 1
            if t.estado_sla in ("Vencido", "Por vencer") and t.estado not in ("Resuelto", "Cerrado"):
                alertas += 1

            if t.estado_sla == "Vencido":
                tag = "sla_vencido"
            elif t.estado_sla == "Por vencer":
                tag = "sla_por_vencer"
            else:
                tag = "sla_a_tiempo"

            self.tabla.insert(
                "",
                "end",
                iid=t.id,
                values=(
                    t.codigo,
                    t.titulo,
                    t.categoria,
                    t.prioridad,
                    t.estado,
                    t.estado_sla,
                    (t.tecnico_nombre or "Asignado").split("(")[0].strip(),
                ),
                tags=(tag,),
            )

        self.kpi_total.actualizar(str(len(lista_dicts)), "Asignados automáticamente")
        self.kpi_proceso.actualizar(str(en_proceso), "En atención activa")
        self.kpi_alertas.actualizar(str(alertas), "Requieren prioridad")
        self.kpi_resueltos.actualizar(str(resueltos), "Casos finalizados")

        if self.ticket_seleccionado and self.ticket_seleccionado.id in self.tickets_cache:
            self._suprimir_evento_seleccion = True
            try:
                self.tabla.selection_set(self.ticket_seleccionado.id)
            finally:
                self._suprimir_evento_seleccion = False
            self._mostrar_detalle_ticket(
                self.tickets_cache[self.ticket_seleccionado.id],
                preservar_edicion=True,
            )
        elif self.tickets_cache:
            primer_id = next(iter(self.tickets_cache))
            self._suprimir_evento_seleccion = True
            try:
                self.tabla.selection_set(primer_id)
            finally:
                self._suprimir_evento_seleccion = False
            self._mostrar_detalle_ticket(self.tickets_cache[primer_id], preservar_edicion=False)
        else:
            self.ticket_seleccionado = None
            self.header_estado_card.configure(fg_color="#F8FAFC")
            self.lbl_codigo_detalle.configure(
                text="Seleccione una solicitud",
                text_color="#1E293B",
            )
            self.lbl_sub_detalle.configure(
                text="Haga clic en un ticket de la tabla para ver su información",
                text_color="#64748B",
            )
            self.txt_info_ticket.configure(state="normal")
            self.txt_info_ticket.delete("1.0", "end")
            self.txt_info_ticket.configure(state="disabled")
            self.txt_nota_solucion.delete("1.0", "end")
            self._limpiar_burbujas_chat_tecnico()
            self.btn_tab_chat.configure(text="✦ Chat en Vivo (0)")

    def _al_seleccionar_fila(self, _event=None) -> None:
        if self._suprimir_evento_seleccion:
            return
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        ticket = self.tickets_cache.get(seleccion[0])
        if ticket:
            mismo = self.ticket_seleccionado is not None and self.ticket_seleccionado.id == ticket.id
            self._mostrar_detalle_ticket(ticket, preservar_edicion=mismo)

    def _configurar_estado_entrada_chat_tecnico(self, ticket: Ticket) -> None:
        es_activo = ticket.estado in ("Abierto", "Asignado", "En Proceso")
        if es_activo:
            if self.entry_mensaje_tecnico.cget("state") != "normal":
                self.entry_mensaje_tecnico.configure(state="normal", text_color="#1E293B")
            self.btn_enviar_chat_tecnico.configure(
                state="normal",
                fg_color="#1E6BFF",
                hover_color="#1554D1",
                text="Enviar",
            )
        else:
            self.entry_mensaje_tecnico.configure(state="normal")
            self.entry_mensaje_tecnico.delete(0, "end")
            self.entry_mensaje_tecnico.configure(state="disabled")
            self.btn_enviar_chat_tecnico.configure(
                state="disabled",
                fg_color="#94A3B8",
                text="Cerrado",
            )

    def _mostrar_detalle_ticket(self, t: Ticket, preservar_edicion: bool = False) -> None:
        cambio_de_ticket = self._ticket_id_chat_renderizado != str(t.id)
        self.ticket_seleccionado = t
        self._configurar_estado_entrada_chat_tecnico(t)

        if t.estado_sla == "Vencido":
            self.header_estado_card.configure(fg_color="#F43F5E")
            self.lbl_codigo_detalle.configure(
                text=f"{t.codigo}  —  SLA Vencido ({t.porcentaje_sla:.0f}%)",
                text_color="#FFFFFF",
            )
            self.lbl_sub_detalle.configure(
                text=f"Prioridad {t.prioridad}  |  Límite: {t.horas_limite_sla:.0f}h",
                text_color="#FFE4E6",
            )
        else:
            self.header_estado_card.configure(fg_color="#F8FAFC")
            self.lbl_codigo_detalle.configure(
                text=f"{t.codigo}  —  {t.estado_sla} ({t.porcentaje_sla:.0f}%)",
                text_color="#1E293B",
            )
            self.lbl_sub_detalle.configure(
                text=f"Prioridad {t.prioridad}  |  Tiempo: {t.horas_transcurridas:.1f}h de {t.horas_limite_sla:.0f}h",
                text_color="#0062FF",
            )

        detalle_texto = (
            f"Asunto: {t.titulo}\n"
            f"Solicitante: {t.solicitante_nombre}\n"
            f"Activo: {t.activo_nombre}\n"
            f"Técnico Asignado: {t.tecnico_nombre}\n"
            f"Fecha: {t.fecha_creacion}\n\n"
            f"Descripción:\n{t.descripcion}"
        )
        self.txt_info_ticket.configure(state="normal")
        self.txt_info_ticket.delete("1.0", "end")
        self.txt_info_ticket.insert("1.0", detalle_texto)
        self.txt_info_ticket.configure(state="disabled")

        if not preservar_edicion:
            estado_val = t.estado if t.estado in ("Asignado", "En Proceso", "Resuelto", "Cerrado") else "Asignado"
            self.combo_nuevo_estado.set(estado_val)
            self.txt_nota_solucion.delete("1.0", "end")
            if t.notas_solucion:
                self.txt_nota_solucion.insert("1.0", t.notas_solucion)

        self.refrescar_chat_ticket_actual(forzar_render=cambio_de_ticket)

    def _ciclo_sondeo_chat_tecnico(self) -> None:
        if not self.winfo_exists():
            return
        if self.ticket_seleccionado is not None:
            self.refrescar_chat_ticket_actual(forzar_render=False)
        self.after(2000, self._ciclo_sondeo_chat_tecnico)

    def _limpiar_burbujas_chat_tecnico(self) -> None:
        self._ticket_id_chat_renderizado = None
        self._ids_mensajes_renderizados_tec.clear()
        self._aviso_vacio_chat_tec = None
        for w in self.area_burbujas_tecnico.winfo_children():
            w.destroy()

    def _agregar_una_burbuja_chat_tecnico(self, m: MensajeChatTicket) -> None:
        if self._aviso_vacio_chat_tec is not None and self._aviso_vacio_chat_tec.winfo_exists():
            self._aviso_vacio_chat_tec.destroy()
        self._aviso_vacio_chat_tec = None

        hora_corta = m.fecha.split(" ")[-1][:5] if " " in m.fecha else m.fecha[:5]
        fila = ctk.CTkFrame(self.area_burbujas_tecnico, fg_color="transparent")
        fila.pack(fill="x", padx=4, pady=5)

        if m.autor_rol == "Técnico de soporte":
            burbuja = ctk.CTkFrame(fila, corner_radius=16, fg_color="#1E6BFF")
            burbuja.pack(side="right", padx=(36, 4))
            ctk.CTkLabel(
                burbuja,
                text=m.mensaje,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color="#FFFFFF",
                wraplength=240,
                justify="left",
                anchor="w",
            ).pack(anchor="w", padx=14, pady=(10, 2))
            ctk.CTkLabel(
                burbuja,
                text=f"Tú (Técnico) · {hora_corta}",
                font=ctk.CTkFont(family="Segoe UI", size=9),
                text_color="#DBEAFE",
            ).pack(anchor="e", padx=12, pady=(0, 6))
        elif m.autor_rol == "Bot":
            icono = IconoAgenteIACanvas(fila, diametro=28, bg_parent="#F4F6FA")
            icono.pack(side="left", anchor="n", padx=(2, 6), pady=2)

            col_b = ctk.CTkFrame(fila, fg_color="transparent")
            col_b.pack(side="left", anchor="w")

            burbuja = ctk.CTkFrame(col_b, corner_radius=16, fg_color="#2B4CFF")
            burbuja.pack(anchor="w")
            ctk.CTkLabel(
                burbuja,
                text=m.mensaje,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color="#FFFFFF",
                wraplength=235,
                justify="left",
                anchor="w",
            ).pack(anchor="w", padx=14, pady=10)

            badge = ctk.CTkFrame(
                col_b,
                height=20,
                corner_radius=10,
                fg_color="#FFFFFF",
                border_width=1,
                border_color="#E2E8F0",
            )
            badge.pack(anchor="center", pady=(3, 0))
            ctk.CTkLabel(
                badge,
                text="✦ Answered by AI",
                font=ctk.CTkFont(family="Segoe UI", size=9, weight="bold"),
                text_color="#4F46E5",
            ).pack(padx=10, pady=1)
        else:
            partes = [p for p in m.autor_nombre.split() if p]
            ini = ((partes[0][0] + partes[1][0]) if len(partes) >= 2 else m.autor_nombre[:2]).upper()
            avatar = AvatarUsuarioCoralCanvas(fila, iniciales=ini, diametro=28, bg_parent="#F4F6FA")
            avatar.pack(side="left", anchor="n", padx=(2, 6), pady=2)

            burbuja = ctk.CTkFrame(
                fila,
                corner_radius=16,
                fg_color="#FFFFFF",
                border_width=1,
                border_color="#E2E8F0",
            )
            burbuja.pack(side="left", padx=(0, 28))
            ctk.CTkLabel(
                burbuja,
                text=f"{m.autor_nombre} · {hora_corta}",
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
                text_color="#E11D48",
            ).pack(anchor="w", padx=14, pady=(7, 0))
            ctk.CTkLabel(
                burbuja,
                text=m.mensaje,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color="#1E293B",
                wraplength=235,
                justify="left",
                anchor="w",
            ).pack(anchor="w", padx=14, pady=(2, 10))

        self._vincular_scroll_rueda_tec(fila)

    def _vincular_scroll_rueda_tec(self, widget) -> None:
        def _on_mousewheel(event):
            try:
                canvas = self.area_burbujas_tecnico._parent_canvas
                pasos = int(-1 * (event.delta / 120)) if event.delta else 0
                if pasos != 0:
                    canvas.yview_scroll(pasos, "units")
            except Exception:
                pass

        try:
            widget.bind("<MouseWheel>", _on_mousewheel, add="+")
            for child in widget.winfo_children():
                self._vincular_scroll_rueda_tec(child)
        except Exception:
            pass

    def _solicitar_scroll_chat_tecnico(self) -> None:
        self.after(20, self._desplazar_chat_tecnico_al_final)
        self.after(120, self._desplazar_chat_tecnico_al_final)

    def _sincronizar_burbujas_chat_tecnico(self, tid: str, mensajes: list[MensajeChatTicket], forzar_limpieza: bool = False) -> None:
        if forzar_limpieza or self._ticket_id_chat_renderizado != str(tid):
            for w in self.area_burbujas_tecnico.winfo_children():
                w.destroy()
            self._ticket_id_chat_renderizado = str(tid)
            self._ids_mensajes_renderizados_tec.clear()
            self._aviso_vacio_chat_tec = None

        if not mensajes and not self._ids_mensajes_renderizados_tec:
            if self._aviso_vacio_chat_tec is None or not self._aviso_vacio_chat_tec.winfo_exists():
                aviso = ctk.CTkFrame(
                    self.area_burbujas_tecnico,
                    corner_radius=14,
                    fg_color="#FFFFFF",
                    border_width=1,
                    border_color="#E2E8F0",
                )
                aviso.pack(fill="x", padx=12, pady=18)
                ctk.CTkLabel(
                    aviso,
                    text="Sin mensajes aún en este ticket.\nSi el ticket está activo, puedes escribir abajo para iniciar el chat con el solicitante.",
                    font=ctk.CTkFont(family="Segoe UI", size=12),
                    text_color="#64748B",
                    wraplength=260,
                    justify="center",
                ).pack(padx=14, pady=16)
                self._aviso_vacio_chat_tec = aviso
            return

        hubo_nuevos = False
        for m in mensajes:
            if m.id in self._ids_mensajes_renderizados_tec:
                continue
            self._ids_mensajes_renderizados_tec.add(m.id)
            self._agregar_una_burbuja_chat_tecnico(m)
            hubo_nuevos = True

        if hubo_nuevos:
            self._solicitar_scroll_chat_tecnico()

    def _desplazar_chat_tecnico_al_final(self) -> None:
        try:
            if not self.winfo_exists():
                return
            self.area_burbujas_tecnico.update_idletasks()
            canvas = self.area_burbujas_tecnico._parent_canvas
            bbox = canvas.bbox("all")
            if bbox:
                canvas.configure(scrollregion=bbox)
            canvas.yview_moveto(1.0)
        except Exception:
            pass

    def refrescar_chat_ticket_actual(self, forzar_render: bool = False) -> None:
        if not self.ticket_seleccionado or (self._enviando_mensaje_tec and not forzar_render):
            return
        tid = str(self.ticket_seleccionado.id)

        def _al_recibir(resp: Dict[str, Any]):
            def _gui():
                if (
                    not self.winfo_exists()
                    or (self._enviando_mensaje_tec and not forzar_render)
                    or not self.ticket_seleccionado
                    or str(self.ticket_seleccionado.id) != tid
                ):
                    return
                if not resp.get("ok"):
                    return
                mensajes = [MensajeChatTicket.from_dict(d) for d in resp.get("mensajes", [])]
                self.btn_tab_chat.configure(text=f"✦ Chat en Vivo ({len(mensajes)})")
                self.btn_ir_a_chat.configure(text=f"✦ Abrir Chat en Vivo ({len(mensajes)})")
                self._sincronizar_burbujas_chat_tecnico(tid, mensajes, forzar_limpieza=forzar_render)

            try:
                if self.winfo_exists():
                    self.after(0, _gui)
            except Exception:
                pass

        self.cliente_tcp.enviar_comando_asincrono(
            "LISTAR_MENSAJES_CHAT",
            {"ticket_id": tid},
            _al_recibir,
        )

    def _enviar_mensaje_chat_tecnico(self) -> None:
        if not self.ticket_seleccionado:
            messagebox.showwarning("Selección requerida", "Seleccione primero un ticket para enviar un mensaje.")
            return
        if self.ticket_seleccionado.estado in ("Resuelto", "Cerrado"):
            messagebox.showwarning(
                "Ticket finalizado",
                f"El ticket {self.ticket_seleccionado.codigo} está {self.ticket_seleccionado.estado}. "
                "El chat solo está habilitado mientras el ticket se encuentra activo.",
            )
            return

        texto = self.entry_mensaje_tecnico.get().strip()
        if not texto:
            return
        self.entry_mensaje_tecnico.delete(0, "end")

        tid = str(self.ticket_seleccionado.id)
        self._enviando_mensaje_tec = True
        datos = {
            "ticket_id": tid,
            "autor_nombre": self.usuario_actual.nombre_completo,
            "autor_rol": "Técnico de soporte",
            "mensaje": texto,
        }

        def _al_enviar(resp: Dict[str, Any]):
            def _gui_envio():
                self._enviando_mensaje_tec = False
                if not self.winfo_exists():
                    return
                if not resp.get("ok"):
                    messagebox.showwarning("Chat", resp.get("mensaje", "No se pudo enviar."))
                    return
                msg_dict = resp.get("chat_msg")
                if (
                    isinstance(msg_dict, dict)
                    and msg_dict.get("id")
                    and self.ticket_seleccionado
                    and str(self.ticket_seleccionado.id) == tid
                ):
                    m_obj = MensajeChatTicket.from_dict(msg_dict)
                    if self._ticket_id_chat_renderizado == tid and m_obj.id not in self._ids_mensajes_renderizados_tec:
                        self._ids_mensajes_renderizados_tec.add(m_obj.id)
                        self._agregar_una_burbuja_chat_tecnico(m_obj)
                        self._solicitar_scroll_chat_tecnico()
                self.refrescar_chat_ticket_actual(forzar_render=False)
                self.after(200, self.refrescar_por_red)

            try:
                if self.winfo_exists():
                    self.after(0, _gui_envio)
            except Exception:
                self._enviando_mensaje_tec = False

        self.cliente_tcp.enviar_comando_asincrono("ENVIAR_MENSAJE_CHAT", datos, _al_enviar)

    def _actualizar_estado_via_socket(self) -> None:
        if not self.ticket_seleccionado:
            messagebox.showwarning("Selección requerida", "Seleccione primero un ticket de la tabla.")
            return

        nuevo_estado = self.combo_nuevo_estado.get()
        notas = self.txt_nota_solucion.get("1.0", "end").strip()
        datos = {
            "ticket_id": self.ticket_seleccionado.id,
            "nuevo_estado": nuevo_estado,
            "notas_solucion": notas,
            "usuario_responsable": self.usuario_actual.nombre_completo,
        }

        def _al_terminar(resp: Dict[str, Any]):
            def _gui():
                if resp.get("ok"):
                    messagebox.showinfo("Ticket Actualizado", resp.get("mensaje", ""))
                    self.refrescar_por_red()
                else:
                    messagebox.showwarning("Atención", resp.get("mensaje", ""))

            self.after(0, _gui)

        self.cliente_tcp.enviar_comando_asincrono("ACTUALIZAR_ESTADO", datos, _al_terminar)

    def _exportar_excel(self) -> None:
        if not self.tickets_cache:
            messagebox.showwarning("Sin datos", "No hay tickets en la vista actual para exportar.")
            return

        nombre_sug = f"Reporte_Tickets_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        ruta = filedialog.asksaveasfilename(
            title="Exportar Tickets a CSV",
            defaultextension=".csv",
            initialfile=nombre_sug,
            filetypes=[("Archivo Excel CSV (*.csv)", "*.csv")],
        )
        if not ruta:
            return

        with open(ruta, mode="w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(
                [
                    "Código",
                    "Asunto",
                    "Categoría",
                    "Prioridad",
                    "Estado",
                    "Estado SLA",
                    "Horas Transcurridas",
                    "Horas Límite SLA",
                    "Activo Afectado",
                    "Solicitante",
                    "Técnico Asignado",
                    "Fecha Creación",
                    "Nota de Solución",
                ]
            )
            for t in self.tickets_cache.values():
                writer.writerow(
                    [
                        t.codigo,
                        t.titulo,
                        t.categoria,
                        t.prioridad,
                        t.estado,
                        t.estado_sla,
                        t.horas_transcurridas,
                        t.horas_limite_sla,
                        t.activo_nombre,
                        t.solicitante_nombre,
                        t.tecnico_nombre,
                        t.fecha_creacion,
                        t.notas_solucion,
                    ]
                )
        messagebox.showinfo("Exportación Completada", f"Archivo guardado en:\n{ruta}")
