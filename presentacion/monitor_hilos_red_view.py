"""
Estado de Red y Servicios Concurrentes — Estilo Web Dashboard Minimalista (Modo Claro)
"""

import threading
from tkinter import ttk, messagebox
from typing import Callable
import customtkinter as ctk
from modelos.entidades import Usuario
from red_multihilo.motor_concurrencia import CoordinadorMultihilo
from red_multihilo.cliente_tcp import ClienteTCPTickets
from repositorios.conexion_firestore import GestorFirestore
from presentacion.tema import EncabezadoSeccionMinimalista, TarjetaKPIMinimalista


class MonitorHilosRedView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        usuario_actual: Usuario,
        coordinador: CoordinadorMultihilo,
        cliente_tcp: ClienteTCPTickets,
        gestor_firestore: GestorFirestore,
        on_tickets_creados_rafaga: Callable[[], None],
    ):
        super().__init__(master, fg_color="transparent")
        self.usuario_actual = usuario_actual
        self.coordinador = coordinador
        self.cliente_tcp = cliente_tcp
        self.gestor_firestore = gestor_firestore
        self.on_tickets_creados_rafaga = on_tickets_creados_rafaga

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure((0, 1), weight=1)

        self._construir_banner()
        self._construir_tarjetas()
        self._construir_acciones_diagnostico()
        self._construir_tablas_y_consola()
        self.actualizar_vista_monitor()

    def _construir_banner(self) -> None:
        self.banner = EncabezadoSeccionMinimalista(
            self,
            titulo="Estado de Red y Conexiones",
            subtitulo="ServiceDesk  |  Terminales conectadas, procesos activos y sincronización en la nube",
            etiqueta_derecha="Puerto 7002 Activo",
        )
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

    def _construir_tarjetas(self) -> None:
        fila = ctk.CTkFrame(self, fg_color="transparent")
        fila.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        fila.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.tarjetas_metricas = {}
        items = [
            ("nodos", "Terminales Conectadas", "Equipos en red local", "#0062FF"),
            ("tcp", "Solicitudes de Red", "Tráfico en puerto 7002", "#0062FF"),
            ("hilos", "Servicios en Ejecución", "Hilos concurrentes", "#10B981"),
            ("io_firestore", "Sincronización Nube", "Operaciones Firestore", "#0062FF"),
        ]
        for idx, (clave, titulo, sub, color) in enumerate(items):
            px = (0, 8) if idx == 0 else ((8, 0) if idx == 3 else 8)
            card = TarjetaKPIMinimalista(fila, titulo, "0", sub, color_acento=color)
            card.grid(row=0, column=idx, sticky="nsew", padx=px)
            self.tarjetas_metricas[clave] = card

    def _construir_acciones_diagnostico(self) -> None:
        panel = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        panel.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 14))

        fila_btns = ctk.CTkFrame(panel, fg_color="transparent")
        fila_btns.pack(fill="x", padx=18, pady=10)

        ctk.CTkLabel(
            fila_btns,
            text="Diagnóstico de Red",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#1E293B",
        ).pack(side="left", padx=(0, 16))

        ctk.CTkButton(
            fila_btns,
            text="Probar Conexión",
            height=32,
            corner_radius=6,
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._probar_socket_simple,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            fila_btns,
            text="Simular 6 Clientes Simultáneos",
            height=32,
            corner_radius=6,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._ejecutar_rafaga_tcp(crear_tickets=False),
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            fila_btns,
            text="Evaluar SLA Ahora",
            height=32,
            corner_radius=6,
            fg_color="#F1F5F9",
            hover_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._disparar_evento_sla,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            fila_btns,
            text="Actualizar",
            width=95,
            height=32,
            corner_radius=6,
            fg_color="#F8FAFC",
            hover_color="#E2E8F0",
            border_width=1,
            border_color="#CBD5E1",
            text_color="#1E293B",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.actualizar_vista_monitor,
        ).pack(side="right")

    def _construir_tablas_y_consola(self) -> None:
        izq_tabs = ctk.CTkTabview(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
            segmented_button_fg_color="#F1F5F9",
            segmented_button_selected_color="#0062FF",
            segmented_button_selected_hover_color="#0051D5",
            segmented_button_unselected_color="#F1F5F9",
            segmented_button_unselected_hover_color="#E2E8F0",
            text_color="#FFFFFF",
        )
        izq_tabs.grid(row=3, column=0, sticky="nsew", padx=(0, 8))

        tab_nodos = izq_tabs.add("Terminales Conectadas")
        tab_hilos = izq_tabs.add("Servicios Activos")

        tab_nodos.grid_rowconfigure(0, weight=1)
        tab_nodos.grid_columnconfigure(0, weight=1)

        cols_nodos = ("nodo", "ip_puerto", "accion", "peticiones", "hora")
        self.tabla_nodos = ttk.Treeview(
            tab_nodos,
            columns=cols_nodos,
            show="headings",
            style="ServiceDesk.Treeview",
        )
        for cid, txt, w in [
            ("nodo", "TERMINAL", 180),
            ("ip_puerto", "DIRECCIÓN IP", 130),
            ("accion", "OPERACIÓN", 125),
            ("peticiones", "SOLICITUDES", 90),
            ("hora", "HORA", 80),
        ]:
            self.tabla_nodos.heading(cid, text=txt)
            self.tabla_nodos.column(cid, width=w, anchor="center" if cid in ("peticiones", "hora") else "w")
        self.tabla_nodos.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        tab_hilos.grid_rowconfigure(0, weight=1)
        tab_hilos.grid_columnconfigure(0, weight=1)

        cols_hilos = ("nombre", "ident", "daemon", "estado")
        self.tabla_hilos = ttk.Treeview(
            tab_hilos,
            columns=cols_hilos,
            show="headings",
            style="ServiceDesk.Treeview",
        )
        self.tabla_hilos.heading("nombre", text="SERVICIO / HILO")
        self.tabla_hilos.heading("ident", text="ID")
        self.tabla_hilos.heading("daemon", text="SEGUNDO PLANO")
        self.tabla_hilos.heading("estado", text="ESTADO")

        self.tabla_hilos.column("nombre", width=220, anchor="w")
        self.tabla_hilos.column("ident", width=95, anchor="center")
        self.tabla_hilos.column("daemon", width=110, anchor="center")
        self.tabla_hilos.column("estado", width=105, anchor="center")
        self.tabla_hilos.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        der = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        der.grid(row=3, column=1, sticky="nsew", padx=(8, 0))
        der.grid_rowconfigure(1, weight=1)
        der.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            der,
            text="Registro de Actividad de Red",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#1E293B",
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 6))

        self.txt_consola = ctk.CTkTextbox(
            der,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_width=1,
            border_color="#E6EAF0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        self.txt_consola.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 14))

    def _probar_socket_simple(self) -> None:
        def _tarea():
            try:
                resp = self.cliente_tcp.enviar_texto_simple("hola socketserver")
                self.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Conexión Verificada",
                        f"Respuesta del servidor:\n{resp}",
                    ),
                )
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Error de Conexión", str(exc)))
            self.after(50, self.actualizar_vista_monitor)

        threading.Thread(target=_tarea, name="DemoSocketSimple", daemon=True).start()

    def _ejecutar_rafaga_tcp(self, crear_tickets: bool = False) -> None:
        cantidad = 4 if crear_tickets else 6

        def _tarea():
            resultados = self.cliente_tcp.simular_rafaga_clientes_tcp(
                cantidad_clientes=cantidad,
                crear_tickets_reales=crear_tickets,
                solicitante_id=self.usuario_actual.id,
                solicitante_nombre=self.usuario_actual.nombre_completo,
            )

            def _notificar():
                self.actualizar_vista_monitor()
                lineas = [
                    f"Cliente {r.get('cliente_num', 0):02d}: Atendido en {r.get('latencia_tcp_ms')} ms"
                    for r in resultados
                ]
                messagebox.showinfo(
                    "Prueba Completada",
                    "Atención concurrente de 6 terminales clientes:\n\n" + "\n".join(lineas),
                )

            self.after(0, _notificar)

        threading.Thread(target=_tarea, name="LauncherRafagaTCP", daemon=True).start()

    def _disparar_evento_sla(self) -> None:
        self.coordinador.forzar_recalculo_sla_inmediato()
        self.after(120, self.actualizar_vista_monitor)

    def actualizar_vista_monitor(self) -> None:
        estado = self.coordinador.obtener_instantanea_estado()

        self.tarjetas_metricas["nodos"].actualizar(str(estado.get("total_nodos_clientes", 0)))
        self.tarjetas_metricas["hilos"].actualizar(str(estado.get("total_hilos_vivos", 0)))
        self.tarjetas_metricas["tcp"].actualizar(str(estado.get("peticiones_tcp_atendidas", 0)))
        self.tarjetas_metricas["io_firestore"].actualizar(str(self.gestor_firestore.contador_operaciones_io))

        for item in self.tabla_nodos.get_children():
            self.tabla_nodos.delete(item)

        for n in estado.get("lista_nodos_clientes", []):
            self.tabla_nodos.insert(
                "",
                "end",
                values=(
                    n.get("nodo_id"),
                    n.get("ip_ultimo_puerto"),
                    n.get("ultima_accion"),
                    n.get("peticiones"),
                    n.get("ultima_hora"),
                ),
            )

        for item in self.tabla_hilos.get_children():
            self.tabla_hilos.delete(item)

        for h in estado.get("hilos_activos", []):
            self.tabla_hilos.insert(
                "",
                "end",
                values=(
                    h["nombre"],
                    h["ident"],
                    "Sí" if h["daemon"] else "No",
                    "Activo" if h["vivo"] else "Finalizado",
                ),
            )

        logs = estado.get("logs_concurrencia", [])
        self.txt_consola.delete("1.0", "end")
        self.txt_consola.insert("1.0", "\n".join(reversed(logs[-60:])))
