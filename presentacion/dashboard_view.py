"""
Resumen General (Dashboard Minimalista Modo Claro) — ServiceDesk Express
Inspirado en la maqueta web Rideway v1.0:
- 4 tarjetas KPI blancas con números grandes centrados.
- 3 tarjetas de estado estilo Rideway (franja rosa/roja para alertas de SLA y tarjetas blancas de verificación).
- 2 gráficas limpias de Matplotlib sobre fondo blanco.
"""

import threading
from typing import Dict, Any
import customtkinter as ctk
from presentacion.tema import (
    EncabezadoSeccionMinimalista,
    TarjetaKPIMinimalista,
)
from red_multihilo.motor_concurrencia import CoordinadorMultihilo

try:
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    MATPLOTLIB_DISPONIBLE = True
except ImportError:
    MATPLOTLIB_DISPONIBLE = False


class DashboardView(ctk.CTkFrame):
    def __init__(self, master, coordinador: CoordinadorMultihilo):
        super().__init__(master, fg_color="transparent")
        self.coordinador = coordinador

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure((0, 1), weight=1)

        self._construir_encabezado()
        self._construir_tarjetas_kpi()
        self._construir_tarjetas_alertas_rideway()
        self._construir_area_graficos()
        self.actualizar_dashboard_asincrono()

    def _construir_encabezado(self) -> None:
        self.banner = EncabezadoSeccionMinimalista(
            self,
            titulo="Métricas en Vivo",
            subtitulo="ServiceDesk  |  Indicadores de operaciones y cumplimiento de SLA",
            etiqueta_derecha="En tiempo real",
        )
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

    def _construir_tarjetas_kpi(self) -> None:
        fila_kpi = ctk.CTkFrame(self, fg_color="transparent")
        fila_kpi.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        fila_kpi.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.tarjetas_kpi: Dict[str, TarjetaKPIMinimalista] = {}
        definiciones = [
            ("abiertos", "Operaciones Activas", "En atención técnica", "#0062FF"),
            ("vencidos", "Impactos de SLA", "Vencidos o por vencer", "#F43F5E"),
            ("cumplimiento", "Progreso de SLA", "Cumplimiento global", "#10B981"),
            ("cerrados", "Casos Resueltos", "Operaciones finalizadas", "#0062FF"),
        ]

        for idx, (clave, titulo, sub, color) in enumerate(definiciones):
            px = (0, 8) if idx == 0 else ((8, 0) if idx == 3 else 8)
            card = TarjetaKPIMinimalista(fila_kpi, titulo, "0", sub, color_acento=color)
            card.grid(row=0, column=idx, sticky="nsew", padx=px)
            self.tarjetas_kpi[clave] = card

    def _construir_tarjetas_alertas_rideway(self) -> None:
        """
        Construye las 3 tarjetas de estado inspiradas en la fila inferior de Rideway v1.0:
        1) Tarjeta con cabecera rosa/roja (#F43F5E) para alertas urgentes de SLA.
        2) Tarjeta blanca de estado verificado para activos tecnológicos.
        3) Tarjeta blanca de estado verificado para balanceo de técnicos.
        """
        fila_cards = ctk.CTkFrame(self, fg_color="transparent")
        fila_cards.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        fila_cards.grid_columnconfigure((0, 1, 2), weight=1)

        # Tarjeta 1: Alertas Activas (Cabecera Rosa/Carmesí #F43F5E como en Rideway)
        card1 = ctk.CTkFrame(
            fila_cards,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        card1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        head1 = ctk.CTkFrame(card1, height=58, corner_radius=8, fg_color="#F43F5E")
        head1.pack(fill="x", padx=6, pady=(6, 10))
        head1.pack_propagate(False)

        self.lbl_alerta_head = ctk.CTkLabel(
            head1,
            text="Alertas de SLA Activas",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#FFFFFF",
        )
        self.lbl_alerta_head.pack(anchor="w", padx=16, pady=(10, 0))

        self.lbl_alerta_sub = ctk.CTkLabel(
            head1,
            text="Monitoreo continuo en segundo plano",
            font=ctk.CTkFont(size=11),
            text_color="#FFE4E6",
        )
        self.lbl_alerta_sub.pack(anchor="w", padx=16, pady=(0, 8))

        self.lbl_alerta_body = ctk.CTkLabel(
            card1,
            text="Verificando solicitudes críticas...",
            font=ctk.CTkFont(size=12),
            text_color="#475569",
            justify="left",
            anchor="w",
        )
        self.lbl_alerta_body.pack(fill="x", padx=18, pady=(2, 14))

        # Tarjeta 2: Estado de Activos (Cabecera Blanca Limpia como "Everything in Check")
        card2 = ctk.CTkFrame(
            fila_cards,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        card2.grid(row=0, column=1, sticky="nsew", padx=8)

        head2 = ctk.CTkFrame(card2, height=58, corner_radius=8, fg_color="#F8FAFC")
        head2.pack(fill="x", padx=6, pady=(6, 10))
        head2.pack_propagate(False)

        ctk.CTkLabel(
            head2,
            text="Inventario en Verificación",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#1E293B",
        ).pack(anchor="w", padx=16, pady=(10, 0))

        self.lbl_check2_sub = ctk.CTkLabel(
            head2,
            text="Activos tecnológicos vinculados",
            font=ctk.CTkFont(size=11),
            text_color="#0062FF",
        )
        self.lbl_check2_sub.pack(anchor="w", padx=16, pady=(0, 8))

        self.lbl_check2_body = ctk.CTkLabel(
            card2,
            text="Todos los equipos reportados cuentan con trazabilidad.",
            font=ctk.CTkFont(size=12),
            text_color="#475569",
            justify="left",
            anchor="w",
        )
        self.lbl_check2_body.pack(fill="x", padx=18, pady=(2, 14))

        # Tarjeta 3: Asignación Automática y Red
        card3 = ctk.CTkFrame(
            fila_cards,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        card3.grid(row=0, column=2, sticky="nsew", padx=(8, 0))

        head3 = ctk.CTkFrame(card3, height=58, corner_radius=8, fg_color="#F8FAFC")
        head3.pack(fill="x", padx=6, pady=(6, 10))
        head3.pack_propagate(False)

        ctk.CTkLabel(
            head3,
            text="Asignación Automática al Día",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#1E293B",
        ).pack(anchor="w", padx=16, pady=(10, 0))

        ctk.CTkLabel(
            head3,
            text="Balanceo de carga entre técnicos",
            font=ctk.CTkFont(size=11),
            text_color="#10B981",
        ).pack(anchor="w", padx=16, pady=(0, 8))

        self.lbl_check3_body = ctk.CTkLabel(
            card3,
            text="Las nuevas solicitudes se distribuyen automáticamente.",
            font=ctk.CTkFont(size=12),
            text_color="#475569",
            justify="left",
            anchor="w",
        )
        self.lbl_check3_body.pack(fill="x", padx=18, pady=(2, 14))

    def _construir_area_graficos(self) -> None:
        self.frame_grafico_izq = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        self.frame_grafico_izq.grid(row=3, column=0, sticky="nsew", padx=(0, 8))

        cab_izq = ctk.CTkFrame(self.frame_grafico_izq, fg_color="transparent")
        cab_izq.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            cab_izq,
            text="Distribución por Estado",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left")

        self.contenedor_plot_izq = ctk.CTkFrame(self.frame_grafico_izq, fg_color="transparent")
        self.contenedor_plot_izq.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.frame_grafico_der = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        self.frame_grafico_der.grid(row=3, column=1, sticky="nsew", padx=(8, 0))

        cab_der = ctk.CTkFrame(self.frame_grafico_der, fg_color="transparent")
        cab_der.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            cab_der,
            text="Solicitudes por Categoría",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left")

        self.btn_refrescar = ctk.CTkButton(
            cab_der,
            text="Actualizar Métricas",
            height=28,
            width=135,
            corner_radius=6,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.actualizar_dashboard_asincrono,
        )
        self.btn_refrescar.pack(side="right")

        self.contenedor_plot_der = ctk.CTkFrame(self.frame_grafico_der, fg_color="transparent")
        self.contenedor_plot_der.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def actualizar_dashboard_asincrono(self) -> None:
        self.btn_refrescar.configure(state="disabled", text="Actualizando...")

        def _tarea_fondo():
            datos = self.coordinador.cargar_datos_dashboard_con_barrera()
            self.after(0, lambda: self._pintar_dashboard(datos))

        threading.Thread(target=_tarea_fondo, name="DashboardLoader", daemon=True).start()

    def _pintar_dashboard(self, datos: Dict[str, Any]) -> None:
        self.btn_refrescar.configure(state="normal", text="Actualizar Métricas")
        metricas = datos.get("metricas", {})

        abiertos = metricas.get("tickets_abiertos", 0)
        cerrados = metricas.get("tickets_cerrados", 0)
        vencidos = metricas.get("tickets_vencidos_sla", 0)
        por_vencer = metricas.get("tickets_por_vencer_sla", 0)
        cumpl = metricas.get("cumplimiento_sla_pct", 100.0)

        self.tarjetas_kpi["abiertos"].actualizar(str(abiertos), "En atención técnica")
        self.tarjetas_kpi["vencidos"].actualizar(str(vencidos + por_vencer), f"{vencidos} vencidos · {por_vencer} por vencer")
        self.tarjetas_kpi["cumplimiento"].actualizar(f"{cumpl}%", "Acuerdo de nivel de servicio")
        self.tarjetas_kpi["cerrados"].actualizar(str(cerrados), "Operaciones completadas")

        criticos = metricas.get("tickets_criticos_pendientes", [])
        self.lbl_alerta_head.configure(text=f"{len(criticos)} Solicitudes Pendientes")
        if criticos:
            primero = criticos[0]
            self.lbl_alerta_body.configure(
                text=f"Prioritario: {primero.get('codigo')} — {primero.get('titulo')[:42]}"
            )
        else:
            self.lbl_alerta_body.configure(text="Sin alertas críticas pendientes.")

        self.lbl_check2_sub.configure(text=f"{datos.get('total_activos', 0)} activos tecnológicos registrados")
        self._renderizar_graficos_matplotlib(
            metricas.get("distribucion_estado", {}),
            metricas.get("incidentes_por_categoria", {}),
        )

    def _renderizar_graficos_matplotlib(self, dist_estado: Dict[str, int], dist_cat: Dict[str, int]) -> None:
        for w in self.contenedor_plot_izq.winfo_children():
            w.destroy()
        for w in self.contenedor_plot_der.winfo_children():
            w.destroy()

        if not MATPLOTLIB_DISPONIBLE:
            return

        bg_fig = "#FFFFFF"
        fg_txt = "#475569"

        fig1 = Figure(figsize=(4.2, 2.3), dpi=95, facecolor=bg_fig)
        ax1 = fig1.add_subplot(111)
        ax1.set_facecolor(bg_fig)

        if dist_estado:
            etiquetas = list(dist_estado.keys())
            valores = list(dist_estado.values())
            colores = ["#0062FF", "#38BDF8", "#10B981", "#F59E0B", "#94A3B8"][: len(etiquetas)]
            _, _, autotexts = ax1.pie(
                valores,
                labels=etiquetas,
                autopct="%1.0f%%",
                startangle=135,
                colors=colores,
                wedgeprops=dict(width=0.45, edgecolor=bg_fig, linewidth=2),
                textprops=dict(color=fg_txt, fontsize=8.5, weight="bold"),
            )
            for autotext in autotexts:
                autotext.set_color("#FFFFFF")
        else:
            ax1.text(0.5, 0.5, "Sin datos", ha="center", va="center", color=fg_txt)

        fig1.tight_layout()
        canvas1 = FigureCanvasTkAgg(fig1, master=self.contenedor_plot_izq)
        canvas1.draw()
        canvas1.get_tk_widget().pack(fill="both", expand=True)

        fig2 = Figure(figsize=(4.4, 2.3), dpi=95, facecolor=bg_fig)
        ax2 = fig2.add_subplot(111)
        ax2.set_facecolor(bg_fig)

        if dist_cat:
            cats = list(dist_cat.keys())
            cantidades = list(dist_cat.values())
            paleta_barras = ["#0062FF", "#3385FF", "#10B981", "#F59E0B", "#F43F5E"][: len(cats)]
            barras = ax2.bar(cats, cantidades, color=paleta_barras, width=0.46)
            ax2.tick_params(axis="x", colors=fg_txt, labelsize=8)
            ax2.tick_params(axis="y", colors=fg_txt, labelsize=8)
            for spine in ("top", "right"):
                ax2.spines[spine].set_visible(False)
            for spine in ("bottom", "left"):
                ax2.spines[spine].set_color("#E2E8F0")
            for b in barras:
                h = b.get_height()
                ax2.annotate(
                    f"{int(h)}",
                    xy=(b.get_x() + b.get_width() / 2, h),
                    xytext=(0, 2),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    color="#1E293B",
                    fontsize=8.5,
                    fontweight="bold",
                )
        else:
            ax2.text(0.5, 0.5, "Sin datos", ha="center", va="center", color=fg_txt)

        fig2.tight_layout()
        canvas2 = FigureCanvasTkAgg(fig2, master=self.contenedor_plot_der)
        canvas2.draw()
        canvas2.get_tk_widget().pack(fill="both", expand=True)
