"""
Ventana Modal — Crear Nuevo Ticket de Soporte
"""

from typing import Dict, Any
import customtkinter as ctk
from modelos.entidades import Usuario
from servicios.servicios_negocio import TicketService, ActivoService
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion.tema import PALETA


class ModalNuevoTicket(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        usuario_actual: Usuario,
        activo_service: ActivoService,
        cliente_tcp: ClienteTCPTickets,
        on_ticket_creado,
    ):
        super().__init__(master)
        self.title("Nuevo Ticket de Soporte")
        self.geometry("580x620")
        self.resizable(False, False)
        self.configure(fg_color=PALETA["bg_principal"])
        self.transient(master)
        self.grab_set()

        self.usuario_actual = usuario_actual
        self.activo_service = activo_service
        self.cliente_tcp = cliente_tcp
        self.on_ticket_creado = on_ticket_creado

        self.activos = self.activo_service.listar_activos(solo_activos=True)
        self.mapa_activos = {
            f"{a.codigo_inventario} - {a.nombre}": a.id for a in self.activos
        }

        contenedor = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=PALETA["bg_tarjeta"],
            border_width=1,
            border_color=PALETA["borde_tarjeta"],
        )
        contenedor.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkFrame(contenedor, height=5, corner_radius=3, fg_color="#4f46e5").pack(
            fill="x", padx=20, pady=(12, 8)
        )

        ctk.CTkLabel(
            contenedor,
            text="Nuevo Ticket de Soporte",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(2, 2))

        ctk.CTkLabel(
            contenedor,
            text="Complete los datos de la incidencia o requerimiento tecnológico.",
            font=ctk.CTkFont(size=12),
            text_color=PALETA["texto_secundario"],
        ).pack(anchor="w", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            contenedor,
            text="Asunto *",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(2, 2))
        self.entry_titulo = ctk.CTkEntry(
            contenedor,
            height=36,
            placeholder_text="Resumen breve del incidente",
        )
        self.entry_titulo.pack(fill="x", padx=20, pady=(0, 10))

        fila_cat = ctk.CTkFrame(contenedor, fg_color="transparent")
        fila_cat.pack(fill="x", padx=20, pady=(0, 10))
        fila_cat.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(fila_cat, text="Categoría *", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=(0, 2)
        )
        self.combo_categoria = ctk.CTkOptionMenu(
            fila_cat,
            values=TicketService.CATEGORIAS_VALIDAS,
            height=34,
        )
        self.combo_categoria.grid(row=1, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkLabel(
            fila_cat, text="Activo Afectado *", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=1, sticky="w", padx=(6, 0), pady=(0, 2))
        opciones_activos = list(self.mapa_activos.keys()) or ["Sin activos disponibles"]
        self.combo_activo = ctk.CTkOptionMenu(
            fila_cat,
            values=opciones_activos,
            height=34,
        )
        self.combo_activo.grid(row=1, column=1, sticky="ew", padx=(6, 0))

        fila_sla = ctk.CTkFrame(contenedor, fg_color="transparent")
        fila_sla.pack(fill="x", padx=20, pady=(0, 10))
        fila_sla.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(fila_sla, text="Impacto", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=(0, 2)
        )
        self.combo_impacto = ctk.CTkSegmentedButton(fila_sla, values=["Bajo", "Medio", "Alto"])
        self.combo_impacto.set("Medio")
        self.combo_impacto.grid(row=1, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkLabel(fila_sla, text="Urgencia", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=1, sticky="w", padx=(6, 0), pady=(0, 2)
        )
        self.combo_urgencia = ctk.CTkSegmentedButton(fila_sla, values=["Baja", "Media", "Alta"])
        self.combo_urgencia.set("Media")
        self.combo_urgencia.grid(row=1, column=1, sticky="ew", padx=(6, 0))

        ctk.CTkLabel(
            contenedor,
            text="Descripción *",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(4, 2))
        self.txt_descripcion = ctk.CTkTextbox(contenedor, height=130, corner_radius=8)
        self.txt_descripcion.pack(fill="x", padx=20, pady=(0, 8))

        self.lbl_estado = ctk.CTkLabel(
            contenedor,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#f43f5e",
            wraplength=520,
        )
        self.lbl_estado.pack(padx=20, pady=(2, 6))

        barra_botones = ctk.CTkFrame(contenedor, fg_color="transparent")
        barra_botones.pack(fill="x", padx=20, pady=(8, 16))

        ctk.CTkButton(
            barra_botones,
            text="Cancelar",
            fg_color="#334155",
            hover_color="#475569",
            width=110,
            command=self.destroy,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            barra_botones,
            text="Limpiar",
            fg_color="#475569",
            hover_color="#64748b",
            width=110,
            command=self._limpiar_formulario,
        ).pack(side="left")

        self.btn_guardar = ctk.CTkButton(
            barra_botones,
            text="Guardar Ticket",
            fg_color="#4f46e5",
            hover_color="#4338ca",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._guardar_ticket_via_tcp,
        )
        self.btn_guardar.pack(side="right")

    def _limpiar_formulario(self) -> None:
        self.entry_titulo.delete(0, "end")
        self.txt_descripcion.delete("1.0", "end")
        self.combo_impacto.set("Medio")
        self.combo_urgencia.set("Media")
        self.lbl_estado.configure(text="")

    def _guardar_ticket_via_tcp(self) -> None:
        titulo = self.entry_titulo.get().strip()
        descripcion = self.txt_descripcion.get("1.0", "end").strip()
        categoria = self.combo_categoria.get()
        llave_activo = self.combo_activo.get()
        activo_id = self.mapa_activos.get(llave_activo, "")
        impacto = self.combo_impacto.get()
        urgencia = self.combo_urgencia.get()

        if not titulo or not descripcion:
            self.lbl_estado.configure(
                text="Por favor complete el asunto y la descripción.",
                text_color="#f43f5e",
            )
            return

        self.btn_guardar.configure(state="disabled", text="Guardando...")
        datos_envio = {
            "titulo": titulo,
            "descripcion": descripcion,
            "categoria": categoria,
            "activo_id": activo_id,
            "solicitante_id": self.usuario_actual.id,
            "solicitante_nombre": self.usuario_actual.nombre_completo,
            "impacto": impacto,
            "urgencia": urgencia,
        }

        def _al_terminar_socket(respuesta: Dict[str, Any]):
            self.after(0, lambda: self._procesar_respuesta_gui(respuesta))

        self.cliente_tcp.enviar_comando_asincrono("CREAR_TICKET", datos_envio, _al_terminar_socket)

    def _procesar_respuesta_gui(self, respuesta: Dict[str, Any]) -> None:
        self.btn_guardar.configure(state="normal", text="Guardar Ticket")
        if not respuesta.get("ok"):
            self.lbl_estado.configure(
                text=respuesta.get("mensaje", "Error al registrar"), text_color="#f43f5e"
            )
            return
        self.on_ticket_creado(respuesta)
        self.destroy()
