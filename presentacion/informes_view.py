"""
Exportación de Reportes — Estilo Web Dashboard Minimalista (Modo Claro)
Mantiene el flujo interno de guardar reportes en texto plano en Firebase Firestore
y exportarlos a PDF con ReportLab, presentado bajo una interfaz web limpia.
Incluye:
- Selector visual de fecha mediante Calendario Desplegable (sin escritura manual).
- Eliminación individual y vaciado total de reportes sincronizado con Firebase.
"""

import calendar
import os
import threading
from datetime import datetime, date
from tkinter import ttk, filedialog, messagebox
from typing import Dict, Optional, Callable
import customtkinter as ctk
from modelos.entidades import Usuario, ReporteTextoPlano
from servicios.informe_service import InformeService
from servicios.servicios_negocio import TicketService, UsuarioService
from presentacion.tema import EncabezadoSeccionMinimalista


NOMBRES_MESES = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]

DIAS_SEMANA = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]


class PopupCalendarioMinimalista(ctk.CTkToplevel):
    """
    Ventana emergente de calendario minimalista en Modo Claro para seleccionar
    una fecha con un clic sin escribirla manualmente.
    """

    def __init__(
        self,
        master,
        fecha_inicial: date,
        on_select: Callable[[str], None],
        x_pos: int,
        y_pos: int,
    ):
        super().__init__(master)
        self.on_select = on_select
        self.fecha_seleccionada = fecha_inicial
        self.anio_vista = fecha_inicial.year
        self.mes_vista = fecha_inicial.month

        self.title("Seleccionar Fecha")
        self.resizable(False, False)
        self.configure(fg_color="#FFFFFF")
        try:
            self.transient(master.winfo_toplevel())
            self.attributes("-topmost", True)
        except Exception:
            pass

        ancho_popup, alto_popup = 300, 325
        pantalla_w = self.winfo_screenwidth()
        pantalla_h = self.winfo_screenheight()
        x_final = max(10, min(x_pos, pantalla_w - ancho_popup - 20))
        y_final = max(10, min(y_pos, pantalla_h - alto_popup - 40))
        self.geometry(f"{ancho_popup}x{alto_popup}+{x_final}+{y_final}")

        self.contenedor = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#CBD5E1",
        )
        self.contenedor.pack(fill="both", expand=True, padx=4, pady=4)

        self._construir_cabecera_navegacion()
        self._construir_encabezado_dias()

        self.grid_dias = ctk.CTkFrame(self.contenedor, fg_color="transparent")
        self.grid_dias.pack(fill="both", expand=True, padx=10, pady=(2, 6))
        for c in range(7):
            self.grid_dias.grid_columnconfigure(c, weight=1)

        self._construir_pie_acciones()
        self._renderizar_mes()

        self.after(50, self._enfocar_popup)

    def _enfocar_popup(self) -> None:
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _construir_cabecera_navegacion(self) -> None:
        nav = ctk.CTkFrame(self.contenedor, fg_color="#F8FAFC", corner_radius=8)
        nav.pack(fill="x", padx=10, pady=(10, 6))

        btn_prev = ctk.CTkButton(
            nav,
            text="<",
            width=28,
            height=28,
            corner_radius=6,
            fg_color="#FFFFFF",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._mes_anterior,
        )
        btn_prev.pack(side="left", padx=(6, 4), pady=6)

        self.combo_mes = ctk.CTkOptionMenu(
            nav,
            values=NOMBRES_MESES,
            width=112,
            height=28,
            corner_radius=6,
            fg_color="#FFFFFF",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._al_cambiar_combo_mes,
        )
        self.combo_mes.set(NOMBRES_MESES[self.mes_vista - 1])
        self.combo_mes.pack(side="left", padx=2, pady=6)

        anios = [str(a) for a in range(2020, 2032)]
        if str(self.anio_vista) not in anios:
            anios.append(str(self.anio_vista))
            anios.sort()

        self.combo_anio = ctk.CTkOptionMenu(
            nav,
            values=anios,
            width=76,
            height=28,
            corner_radius=6,
            fg_color="#FFFFFF",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._al_cambiar_combo_anio,
        )
        self.combo_anio.set(str(self.anio_vista))
        self.combo_anio.pack(side="left", padx=2, pady=6)

        btn_next = ctk.CTkButton(
            nav,
            text=">",
            width=28,
            height=28,
            corner_radius=6,
            fg_color="#FFFFFF",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._mes_siguiente,
        )
        btn_next.pack(side="right", padx=(4, 6), pady=6)

    def _construir_encabezado_dias(self) -> None:
        fila_sem = ctk.CTkFrame(self.contenedor, fg_color="transparent")
        fila_sem.pack(fill="x", padx=10, pady=(2, 2))
        for idx, dia_nom in enumerate(DIAS_SEMANA):
            fila_sem.grid_columnconfigure(idx, weight=1)
            ctk.CTkLabel(
                fila_sem,
                text=dia_nom,
                font=ctk.CTkFont(size=10, weight="bold"),
                text_color="#64748B",
            ).grid(row=0, column=idx, pady=2)

    def _construir_pie_acciones(self) -> None:
        pie = ctk.CTkFrame(self.contenedor, fg_color="transparent")
        pie.pack(fill="x", padx=10, pady=(2, 10))

        ctk.CTkButton(
            pie,
            text="Inicio de Año",
            width=95,
            height=26,
            corner_radius=6,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#475569",
            font=ctk.CTkFont(size=10, weight="bold"),
            command=lambda: self._seleccionar_fecha(date(date.today().year, 1, 1)),
        ).pack(side="left")

        ctk.CTkButton(
            pie,
            text="Hoy",
            width=65,
            height=26,
            corner_radius=6,
            fg_color="#EBF3FF",
            hover_color="#DBEAFE",
            text_color="#0062FF",
            font=ctk.CTkFont(size=10, weight="bold"),
            command=lambda: self._seleccionar_fecha(date.today()),
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            pie,
            text="Cerrar",
            width=68,
            height=26,
            corner_radius=6,
            fg_color="#F8FAFC",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#64748B",
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self.destroy,
        ).pack(side="right")

    def _al_cambiar_combo_mes(self, nombre_mes: str) -> None:
        if nombre_mes in NOMBRES_MESES:
            self.mes_vista = NOMBRES_MESES.index(nombre_mes) + 1
            self._renderizar_mes()

    def _al_cambiar_combo_anio(self, anio_str: str) -> None:
        if anio_str.isdigit():
            self.anio_vista = int(anio_str)
            self._renderizar_mes()

    def _mes_anterior(self) -> None:
        if self.mes_vista == 1:
            self.mes_vista = 12
            self.anio_vista -= 1
        else:
            self.mes_vista -= 1
        self._sincronizar_combos()
        self._renderizar_mes()

    def _mes_siguiente(self) -> None:
        if self.mes_vista == 12:
            self.mes_vista = 1
            self.anio_vista += 1
        else:
            self.mes_vista += 1
        self._sincronizar_combos()
        self._renderizar_mes()

    def _sincronizar_combos(self) -> None:
        self.combo_mes.set(NOMBRES_MESES[self.mes_vista - 1])
        self.combo_anio.set(str(self.anio_vista))

    def _renderizar_mes(self) -> None:
        for w in self.grid_dias.winfo_children():
            w.destroy()

        cal = calendar.Calendar(firstweekday=0)
        semanas = cal.monthdatescalendar(self.anio_vista, self.mes_vista)
        hoy = date.today()

        for fila_idx, semana in enumerate(semanas):
            self.grid_dias.grid_rowconfigure(fila_idx, weight=1)
            for col_idx, fecha_dia in enumerate(semana):
                es_mes_actual = fecha_dia.month == self.mes_vista
                es_seleccionada = fecha_dia == self.fecha_seleccionada
                es_hoy = fecha_dia == hoy

                if es_seleccionada:
                    fg = "#0062FF"
                    hover = "#0051D5"
                    txt_color = "#FFFFFF"
                    peso = "bold"
                elif es_hoy and es_mes_actual:
                    fg = "#EBF3FF"
                    hover = "#DBEAFE"
                    txt_color = "#0062FF"
                    peso = "bold"
                elif es_mes_actual:
                    fg = "transparent"
                    hover = "#F1F5F9"
                    txt_color = "#1E293B"
                    peso = "normal"
                else:
                    fg = "transparent"
                    hover = "#F8FAFC"
                    txt_color = "#CBD5E1"
                    peso = "normal"

                btn = ctk.CTkButton(
                    self.grid_dias,
                    text=str(fecha_dia.day),
                    width=34,
                    height=28,
                    corner_radius=6,
                    fg_color=fg,
                    hover_color=hover,
                    text_color=txt_color,
                    font=ctk.CTkFont(size=11, weight=peso),
                    command=lambda f=fecha_dia: self._seleccionar_fecha(f),
                )
                btn.grid(row=fila_idx, column=col_idx, padx=1, pady=1, sticky="nsew")

    def _seleccionar_fecha(self, fecha_elegida: date) -> None:
        self.on_select(fecha_elegida.strftime("%Y-%m-%d"))
        self.destroy()


class SelectorFechaCalendario(ctk.CTkFrame):
    """
    Campo selector de fecha de solo lectura que despliega el calendario visual al hacer clic.
    Impide la escritura manual para evitar errores de formato.
    """

    def __init__(self, master, valor_inicial: str = "2026-01-01", width: int = 128, height: int = 32):
        super().__init__(master, fg_color="transparent")
        self._valor = valor_inicial
        self._popup: Optional[PopupCalendarioMinimalista] = None

        self.btn_fecha = ctk.CTkButton(
            self,
            text=f"{self._valor}   ▾",
            width=width,
            height=height,
            corner_radius=6,
            fg_color="#F8FAFC",
            hover_color="#F1F5F9",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._abrir_calendario,
        )
        self.btn_fecha.pack(fill="both", expand=True)

    def get(self) -> str:
        return self._valor

    def set(self, nueva_fecha: str) -> None:
        self._valor = nueva_fecha.strip()
        self.btn_fecha.configure(text=f"{self._valor}   ▾")

    def _abrir_calendario(self) -> None:
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
            self._popup = None
            return

        try:
            fecha_obj = datetime.strptime(self._valor, "%Y-%m-%d").date()
        except ValueError:
            fecha_obj = date.today()

        x = self.btn_fecha.winfo_rootx()
        y = self.btn_fecha.winfo_rooty() + self.btn_fecha.winfo_height() + 4
        self._popup = PopupCalendarioMinimalista(
            self,
            fecha_inicial=fecha_obj,
            on_select=self.set,
            x_pos=x,
            y_pos=y,
        )


class InformesView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        usuario_actual: Usuario,
        informe_service: InformeService,
        usuario_service: UsuarioService,
    ):
        super().__init__(master, fg_color="transparent")
        self.usuario_actual = usuario_actual
        self.informe_service = informe_service
        self.usuario_service = usuario_service

        self.reportes_cache: Dict[str, ReporteTextoPlano] = {}
        self.reporte_seleccionado: Optional[ReporteTextoPlano] = None

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=2)
        self.grid_columnconfigure(1, weight=3)

        self._construir_banner()
        self._construir_panel_filtros()
        self._construir_panel_historial()
        self._construir_visor_y_exportacion_pdf()
        self.cargar_historial_reportes()

    def _construir_banner(self) -> None:
        self.banner = EncabezadoSeccionMinimalista(
            self,
            titulo="Exportar Reportes",
            subtitulo="ServiceDesk  |  Generación de informes ejecutivos, gestión y exportación a PDF",
            etiqueta_derecha="Sincronizado",
        )
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

    def _construir_panel_filtros(self) -> None:
        top = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        top.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))

        controles = ctk.CTkFrame(top, fg_color="transparent")
        controles.pack(fill="x", padx=18, pady=12)

        ctk.CTkLabel(
            controles, text="DESDE", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(0, 6))

        self.entry_fecha_ini = SelectorFechaCalendario(
            controles,
            valor_inicial="2026-01-01",
            width=128,
            height=32,
        )
        self.entry_fecha_ini.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(
            controles, text="HASTA", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(0, 6))

        self.entry_fecha_fin = SelectorFechaCalendario(
            controles,
            valor_inicial=datetime.now().strftime("%Y-%m-%d"),
            width=128,
            height=32,
        )
        self.entry_fecha_fin.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(
            controles, text="ESTADO", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(0, 6))
        self.combo_estado = ctk.CTkOptionMenu(
            controles,
            width=120,
            height=32,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            values=["Todos"] + TicketService.ESTADOS_VALIDOS,
        )
        self.combo_estado.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(
            controles, text="TÉCNICO", font=ctk.CTkFont(size=10, weight="bold"), text_color="#64748B"
        ).pack(side="left", padx=(0, 6))
        tecnicos = ["Todos"] + [u.nombre_completo for u in self.usuario_service.listar_tecnicos_activos()]
        self.combo_tecnico = ctk.CTkOptionMenu(
            controles,
            width=185,
            height=32,
            corner_radius=6,
            fg_color="#F8FAFC",
            button_color="#E2E8F0",
            button_hover_color="#CBD5E1",
            text_color="#1E293B",
            values=tecnicos,
        )
        self.combo_tecnico.pack(side="left", padx=(0, 14))

        self.btn_generar_txt = ctk.CTkButton(
            controles,
            text="Generar Reporte",
            height=34,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._generar_reporte,
        )
        self.btn_generar_txt.pack(side="right")

    def _construir_panel_historial(self) -> None:
        izq = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        izq.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        izq.grid_rowconfigure(1, weight=1)
        izq.grid_columnconfigure(0, weight=1)

        cab_izq = ctk.CTkFrame(izq, fg_color="transparent")
        cab_izq.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(12, 8))

        ctk.CTkLabel(
            cab_izq,
            text="Reportes Recientes",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left")

        self.btn_vaciar_reportes = ctk.CTkButton(
            cab_izq,
            text="Vaciar Todo",
            width=86,
            height=28,
            corner_radius=6,
            fg_color="#F8FAFC",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#64748B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._vaciar_todos_los_reportes,
        )
        self.btn_vaciar_reportes.pack(side="right", padx=(6, 0))

        self.btn_eliminar_sel_izq = ctk.CTkButton(
            cab_izq,
            text="Eliminar",
            width=76,
            height=28,
            corner_radius=6,
            fg_color="#FFF1F2",
            hover_color="#FFE4E6",
            border_width=1,
            border_color="#FECDD3",
            text_color="#E11D48",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._eliminar_reporte_seleccionado,
        )
        self.btn_eliminar_sel_izq.pack(side="right")

        cols = ("codigo", "periodo", "tickets", "fecha")
        self.tabla_reportes = ttk.Treeview(
            izq,
            columns=cols,
            show="headings",
            style="ServiceDesk.Treeview",
        )
        self.tabla_reportes.heading("codigo", text="CÓDIGO")
        self.tabla_reportes.heading("periodo", text="PERIODO")
        self.tabla_reportes.heading("tickets", text="TICKETS")
        self.tabla_reportes.heading("fecha", text="FECHA")

        self.tabla_reportes.column("codigo", width=85, anchor="center")
        self.tabla_reportes.column("periodo", width=165, anchor="center")
        self.tabla_reportes.column("tickets", width=65, anchor="center")
        self.tabla_reportes.column("fecha", width=135, anchor="center")

        scroll_y = ttk.Scrollbar(izq, orient="vertical", command=self.tabla_reportes.yview)
        self.tabla_reportes.configure(yscrollcommand=scroll_y.set)

        self.tabla_reportes.grid(row=1, column=0, sticky="nsew", padx=(14, 0), pady=(0, 14))
        scroll_y.grid(row=1, column=1, sticky="ns", padx=(0, 12), pady=(0, 14))
        self.tabla_reportes.bind("<<TreeviewSelect>>", self._al_seleccionar_reporte)
        self.tabla_reportes.bind("<Delete>", lambda _e: self._eliminar_reporte_seleccionado())

    def _construir_visor_y_exportacion_pdf(self) -> None:
        der = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        der.grid(row=2, column=1, sticky="nsew", padx=(10, 0))
        der.grid_rowconfigure(1, weight=1)
        der.grid_columnconfigure(0, weight=1)

        barra_visor = ctk.CTkFrame(der, fg_color="transparent")
        barra_visor.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 8))

        self.lbl_visor_titulo = ctk.CTkLabel(
            barra_visor,
            text="Vista Previa del Informe",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        )
        self.lbl_visor_titulo.pack(side="left")

        self.btn_descargar_pdf = ctk.CTkButton(
            barra_visor,
            text="Exportar PDF",
            width=130,
            height=34,
            corner_radius=8,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._exportar_pdf,
        )
        self.btn_descargar_pdf.pack(side="right")

        self.btn_eliminar_reporte = ctk.CTkButton(
            barra_visor,
            text="Eliminar Reporte",
            width=125,
            height=34,
            corner_radius=8,
            fg_color="#FFF1F2",
            hover_color="#FFE4E6",
            border_width=1,
            border_color="#FECDD3",
            text_color="#E11D48",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._eliminar_reporte_seleccionado,
        )
        self.btn_eliminar_reporte.pack(side="right", padx=(0, 8))

        self.txt_visor_plano = ctk.CTkTextbox(
            der,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_width=1,
            border_color="#E6EAF0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Consolas", size=11),
            wrap="none",
        )
        self.txt_visor_plano.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 14))

    def cargar_historial_reportes(self) -> None:
        self.informe_service.reporte_repo.db.sincronizar_desde_nube(
            colecciones=["reportes_texto", "tickets", "contadores"],
            notificar=False,
        )
        reportes = self.informe_service.listar_reportes_texto_plano()
        self.banner.actualizar_textos(etiqueta_derecha=f"{len(reportes)} reportes")

        for item in self.tabla_reportes.get_children():
            self.tabla_reportes.delete(item)
        self.reportes_cache.clear()

        for r in reportes:
            self.reportes_cache[r.id] = r
            self.tabla_reportes.insert(
                "",
                "end",
                iid=r.id,
                values=(
                    r.codigo_reporte,
                    f"{r.fecha_inicio} a {r.fecha_fin}",
                    r.total_tickets,
                    r.fecha_generacion,
                ),
            )

        if reportes:
            primero = reportes[0]
            self.tabla_reportes.selection_set(primero.id)
            self._mostrar_texto_plano(primero)
        else:
            self.reporte_seleccionado = None
            self.lbl_visor_titulo.configure(text="Vista Previa del Informe")
            self.txt_visor_plano.delete("1.0", "end")

    def _al_seleccionar_reporte(self, _event=None) -> None:
        sel = self.tabla_reportes.selection()
        if not sel:
            return
        rep = self.reportes_cache.get(sel[0])
        if rep:
            self._mostrar_texto_plano(rep)

    def _mostrar_texto_plano(self, reporte: ReporteTextoPlano) -> None:
        self.reporte_seleccionado = reporte
        self.lbl_visor_titulo.configure(
            text=f"Vista Previa  —  {reporte.codigo_reporte} ({reporte.total_tickets} tickets)"
        )
        self.txt_visor_plano.delete("1.0", "end")
        self.txt_visor_plano.insert("1.0", reporte.contenido_texto_plano)

    def _eliminar_reporte_seleccionado(self) -> None:
        sel = self.tabla_reportes.selection()
        rep = self.reportes_cache.get(sel[0]) if sel else self.reporte_seleccionado
        if not rep:
            messagebox.showwarning(
                "Selección requerida",
                "Seleccione primero un reporte de la lista para eliminarlo.",
            )
            return

        confirmar = messagebox.askyesno(
            "Eliminar Reporte",
            f"¿Desea eliminar permanentemente el reporte {rep.codigo_reporte} ({rep.fecha_inicio} a {rep.fecha_fin})?",
        )
        if not confirmar:
            return

        self.informe_service.eliminar_reporte(
            rep.id,
            usuario_autor=self.usuario_actual.nombre_completo,
        )
        self.reporte_seleccionado = None
        self.cargar_historial_reportes()

    def _vaciar_todos_los_reportes(self) -> None:
        if not self.reportes_cache:
            messagebox.showinfo("Sin reportes", "No hay reportes registrados para eliminar.")
            return

        total = len(self.reportes_cache)
        confirmar = messagebox.askyesno(
            "Vaciar Reportes",
            f"¿Está seguro de que desea eliminar todos los reportes ({total} registros) de Firebase?",
        )
        if not confirmar:
            return

        self.informe_service.vaciar_reportes(usuario_autor=self.usuario_actual.nombre_completo)
        self.reporte_seleccionado = None
        self.cargar_historial_reportes()

    def _generar_reporte(self) -> None:
        f_ini = self.entry_fecha_ini.get().strip()
        f_fin = self.entry_fecha_fin.get().strip()
        f_est = self.combo_estado.get()
        f_tec = self.combo_tecnico.get()

        ok, msg, nuevo_rep = self.informe_service.generar_y_guardar_en_texto_plano(
            fecha_inicio=f_ini,
            fecha_fin=f_fin,
            filtro_estado=f_est,
            filtro_tecnico=f_tec,
            autor_nombre=self.usuario_actual.nombre_completo,
            rol_autor=self.usuario_actual.rol,
        )
        if not ok or not nuevo_rep:
            messagebox.showwarning("Atención", msg)
            return

        self.cargar_historial_reportes()
        self.tabla_reportes.selection_set(nuevo_rep.id)
        self._mostrar_texto_plano(nuevo_rep)
        messagebox.showinfo("Reporte Generado", f"El reporte {nuevo_rep.codigo_reporte} está listo para exportar.")

    def _exportar_pdf(self) -> None:
        texto_actual = self.txt_visor_plano.get("1.0", "end").strip()
        if not texto_actual:
            messagebox.showwarning("Sin contenido", "Seleccione o genere primero un informe.")
            return

        codigo_sug = self.reporte_seleccionado.codigo_reporte if self.reporte_seleccionado else "REP-0001"
        nombre_default = f"Informe_ServiceDesk_{codigo_sug}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"

        ruta_pdf = filedialog.asksaveasfilename(
            title="Exportar Informe a PDF",
            defaultextension=".pdf",
            initialfile=nombre_default,
            filetypes=[("Documento PDF (*.pdf)", "*.pdf")],
        )
        if not ruta_pdf:
            return

        self.btn_descargar_pdf.configure(state="disabled", text="Exportando...")

        def _hilo_conversion():
            ok, msg = self.informe_service.convertir_texto_plano_a_pdf(
                texto_plano=texto_actual,
                ruta_destino_pdf=ruta_pdf,
                usuario_descarga=self.usuario_actual.nombre_completo,
            )

            def _al_terminar():
                self.btn_descargar_pdf.configure(state="normal", text="Exportar PDF")
                if not ok:
                    messagebox.showerror("Error al Exportar", msg)
                    return

                abrir = messagebox.askyesno(
                    "PDF Exportado",
                    f"El informe se guardó correctamente en:\n{ruta_pdf}\n\n¿Desea abrir el documento ahora?",
                )
                if abrir and os.path.exists(ruta_pdf):
                    try:
                        os.startfile(ruta_pdf)  # type: ignore[attr-defined]
                    except Exception:
                        pass

            self.after(0, _al_terminar)

        threading.Thread(target=_hilo_conversion, name="Worker-TxtToPdf", daemon=True).start()
