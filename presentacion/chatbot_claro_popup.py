"""
Widget Flotante Estilizado "AI Agent" + Chat en Vivo por Ticket Activo con el Técnico
- Persistencia real en Firebase Cloud Firestore (`mensajes_chat`):
  1. Al ocultar o mostrar la ventana ('✕' o botón flotante), NO se destruye ni se recarga.
  2. Al escalar del AI Agent a un ticket con el técnico, NO se borran las burbujas en pantalla;
     la conversación continúa de forma fluida sobre el mismo hilo visual y queda vinculada
     al `ticket_id` en Firebase.
  3. El envío de mensajes en el chat de un ticket solo está habilitado cuando el ticket
     se encuentra ACTIVO ('Abierto', 'Asignado' o 'En Proceso'). Cuando el ticket pasa a
     'Resuelto' o 'Cerrado', el historial permanece guardado en Firebase en modo lectura.
"""

import tkinter as tk
from typing import Dict, Any, List, Optional, Callable
import customtkinter as ctk
from modelos.entidades import Usuario, Ticket, ActivoTecnologico, MensajeChatTicket
from red_multihilo.cliente_tcp import ClienteTCPTickets


ARBOL_CHATBOT_CLARO: List[Dict[str, Any]] = [
    {
        "numero": "1",
        "titulo": "Internet y Redes",
        "subtitulo": "Sin conexión, Wi-Fi lento o VPN",
        "categoria": "Redes",
        "urgencia": "Alta",
        "tipo_activo_preferido": "Red",
        "subopciones": [
            {
                "numero": "1",
                "asunto": "No tengo conexión a Internet en mi equipo",
                "respuesta_bot": (
                    "¡Claro! Verifica que el cable de red esté firme o reconéctate a la red Wi-Fi corporativa. "
                    "Luego abre una terminal y ejecuta \"ipconfig /renew\"."
                ),
            },
            {
                "numero": "2",
                "asunto": "La red Wi-Fi o conexión LAN está muy lenta",
                "respuesta_bot": (
                    "Te recomiendo cambiar a la banda Wi-Fi de 5 GHz más cercana, cerrar descargas en segundo plano "
                    "y reiniciar el adaptador de red en Windows."
                ),
            },
            {
                "numero": "3",
                "asunto": "No puedo conectarme a la VPN institucional",
                "respuesta_bot": (
                    "Cierra por completo FortiClient VPN, haz clic derecho sobre su icono y ábrelo como "
                    "\"Administrador\". Verifica también que tu clave institucional esté activa."
                ),
            },
        ],
    },
    {
        "numero": "2",
        "titulo": "Impresoras y Equipos",
        "subtitulo": "Cola de impresión, monitor o periféricos",
        "categoria": "Hardware",
        "urgencia": "Media",
        "tipo_activo_preferido": "Impresora",
        "subopciones": [
            {
                "numero": "1",
                "asunto": "La impresora no imprime o deja trabajos en cola",
                "respuesta_bot": (
                    "Revisa que la impresora tenga papel y no muestre luz roja. En Windows abre \"Impresoras y escáneres\", "
                    "vacía la cola de impresión y reinicia la impresora por 15 segundos."
                ),
            },
            {
                "numero": "2",
                "asunto": "Mi computador no enciende o no da imagen",
                "respuesta_bot": (
                    "Comprueba que el cable de energía y el cable HDMI/DisplayPort del monitor estén bien ajustados. "
                    "Mantén presionado el botón de encendido del PC por 10 segundos y vuelve a iniciarlo."
                ),
            },
            {
                "numero": "3",
                "asunto": "Falla en teclado, mouse o puertos USB",
                "respuesta_bot": (
                    "Desconecta el periférico USB y conéctalo en otro puerto trasero del equipo. "
                    "Si es inalámbrico, revisa el interruptor de encendido y las baterías."
                ),
            },
        ],
    },
    {
        "numero": "3",
        "titulo": "Software y Aplicaciones",
        "subtitulo": "Programas bloqueados, Office o lentitud",
        "categoria": "Software",
        "urgencia": "Media",
        "tipo_activo_preferido": "Estación de Trabajo",
        "subopciones": [
            {
                "numero": "1",
                "asunto": "Un programa se cierra solo o dice 'No responde'",
                "respuesta_bot": (
                    "Presiona Ctrl + Shift + Esc para abrir el Administrador de tareas, finaliza el proceso bloqueado "
                    "y vuelve a abrir la aplicación ejecutándola como Administrador."
                ),
            },
            {
                "numero": "2",
                "asunto": "Error al abrir documentos en Office, Excel o PDF",
                "respuesta_bot": (
                    "Inicia la aplicación manteniendo presionada la tecla Ctrl (Modo Seguro) y verifica en las "
                    "propiedades del archivo que no esté marcado como bloqueado."
                ),
            },
            {
                "numero": "3",
                "asunto": "El sistema operativo está demasiado lento",
                "respuesta_bot": (
                    "Verifica en el Administrador de tareas si algún proceso supera el 85% de CPU o memoria RAM "
                    "y realiza un reinicio completo de Windows para liberar caché."
                ),
            },
        ],
    },
    {
        "numero": "4",
        "titulo": "Accesos y Contraseñas",
        "subtitulo": "Cuenta bloqueada, correo o permisos",
        "categoria": "Accesos y Cuentas",
        "urgencia": "Media",
        "tipo_activo_preferido": "Servidor",
        "subopciones": [
            {
                "numero": "1",
                "asunto": "Mi cuenta aparece bloqueada o mi clave expiró",
                "respuesta_bot": (
                    "Verifica que Bloq Mayús esté desactivado. Si superaste los intentos fallidos, espera 10 minutos "
                    "para el desbloqueo automático o solicita restablecimiento con el técnico."
                ),
            },
            {
                "numero": "2",
                "asunto": "No puedo enviar ni recibir correos institucionales",
                "respuesta_bot": (
                    "Ingresa desde el navegador web para confirmar el estado de tu cuenta y verifica que no tengas "
                    "adjuntos mayores a 25 MB retenidos en la bandeja de salida."
                ),
            },
            {
                "numero": "3",
                "asunto": "Necesito permisos en una carpeta o sistema",
                "respuesta_bot": (
                    "Cierra tu sesión de Windows y vuelve a ingresar para actualizar tus permisos de red. "
                    "Si es un acceso nuevo, pásalo al técnico para que lo habilite."
                ),
            },
        ],
    },
    {
        "numero": "5",
        "titulo": "Servidores y Campus Virtual",
        "subtitulo": "Caída de plataforma o base de datos",
        "categoria": "Servidores",
        "urgencia": "Alta",
        "tipo_activo_preferido": "Servidor",
        "subopciones": [
            {
                "numero": "1",
                "asunto": "El Campus Virtual o sistema web no carga",
                "respuesta_bot": (
                    "Presiona Ctrl + F5 en el navegador para recargar sin caché o prueba en una ventana de incógnito. "
                    "Si el error persiste en tu área, conéctate con el técnico."
                ),
            },
            {
                "numero": "2",
                "asunto": "Error de conexión con la Base de Datos central",
                "respuesta_bot": (
                    "Confirma que tu estación esté conectada a la red LAN del bloque autorizado, cierra el sistema "
                    "por 10 segundos y vuelve a autenticar tu sesión."
                ),
            },
        ],
    },
]


class IconoAgenteIACanvas(tk.Canvas):
    """
    Dibuja el ícono circular azul eléctrico (#1E6BFF) con la burbuja de chat blanca
    sonriente al centro y punto verde opcional de estado en línea.
    """

    def __init__(
        self,
        master,
        diametro: int = 34,
        bg_parent: str = "#F4F6FA",
        mostrar_punto_online: bool = False,
        color_circulo: str = "#1E6BFF",
    ):
        super().__init__(
            master,
            width=diametro + 4,
            height=diametro + 4,
            bg=bg_parent,
            highlightthickness=0,
            bd=0,
        )
        self.diametro = diametro
        self.mostrar_punto_online = mostrar_punto_online
        self.color_circulo = color_circulo
        self.color_punto = "#10B981"
        self.redibujar()

    def redibujar(
        self,
        color_circulo: Optional[str] = None,
        color_punto: Optional[str] = None,
    ) -> None:
        if color_circulo:
            self.color_circulo = color_circulo
        if color_punto:
            self.color_punto = color_punto
        self.delete("all")
        d = self.diametro
        self.create_oval(2, 2, d + 2, d + 2, fill=self.color_circulo, outline="")

        m = int(d * 0.27)
        x1, y1 = 2 + m, 2 + m
        x2, y2 = d + 2 - m, d + 2 - m - 1
        self.create_rectangle(x1, y1, x2, y2, fill="#FFFFFF", outline="#FFFFFF", width=2)
        self.create_polygon(
            x1 + 2, y2,
            x1 + 2, y2 + 4,
            x1 + 7, y2,
            fill="#FFFFFF",
            outline="#FFFFFF",
        )
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        self.create_arc(
            cx - 4, cy - 3, cx + 4, cy + 3,
            start=200, extent=140,
            style="arc",
            outline=self.color_circulo,
            width=1.8,
        )

        if self.mostrar_punto_online:
            px, py = d - 2, 6
            self.create_oval(px - 5, py - 5, px + 5, py + 5, fill="#FFFFFF", outline="")
            self.create_oval(px - 3.5, py - 3.5, px + 3.5, py + 3.5, fill=self.color_punto, outline="")


class AvatarUsuarioCoralCanvas(tk.Canvas):
    """
    Dibuja el avatar circular coral/salmón para los mensajes del usuario solicitante.
    """

    def __init__(self, master, iniciales: str = "LM", diametro: int = 34, bg_parent: str = "#F4F6FA"):
        super().__init__(
            master,
            width=diametro + 4,
            height=diametro + 4,
            bg=bg_parent,
            highlightthickness=0,
            bd=0,
        )
        d = diametro
        self.create_oval(1, 1, d + 3, d + 3, fill="#FFFFFF", outline="#E2E8F0", width=1)
        self.create_oval(3, 3, d + 1, d + 1, fill="#FB7185", outline="")
        self.create_text(
            (d // 2) + 2,
            (d // 2) + 2,
            text=iniciales[:2].upper(),
            fill="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
        )


class VentanaChatbotClaroPopup(ctk.CTkFrame):
    """
    Tarjeta flotante estilizada integrada en la Vista Empleado.
    - No se destruye ni se recarga al cerrar/abrir.
    - Guarda todo el historial en Firebase Cloud Firestore (`mensajes_chat`).
    - Habilita el envío de mensajes en el chat únicamente cuando el ticket está activo
      ('Abierto', 'Asignado', 'En Proceso'). Si el ticket está 'Resuelto' o 'Cerrado',
      muestra todo su historial guardado en Firebase en modo lectura.
    """

    def __init__(
        self,
        master,
        usuario_actual: Usuario,
        cliente_tcp: ClienteTCPTickets,
        obtener_activos: Callable[[], List[ActivoTecnologico]],
        obtener_tickets_usuario: Callable[[], List[Ticket]],
        on_ticket_creado_o_actualizado: Callable[[], None],
        ticket_inicial_chat: Optional[Ticket] = None,
        on_minimize: Optional[Callable[[], None]] = None,
    ):
        super().__init__(
            master,
            width=415,
            height=575,
            corner_radius=24,
            fg_color="#F4F6FA",
            border_width=1,
            border_color="#DCE2EC",
        )
        self.pack_propagate(False)
        self.grid_propagate(False)

        self.usuario_actual = usuario_actual
        self.cliente_tcp = cliente_tcp
        self.obtener_activos = obtener_activos
        self.obtener_tickets_usuario = obtener_tickets_usuario
        self.on_ticket_creado_o_actualizado = on_ticket_creado_o_actualizado
        self.on_minimize = on_minimize

        self.bot_session_id = f"BOT_{self.usuario_actual.id}"
        self.iniciales_usuario = self._obtener_iniciales(usuario_actual.nombre_completo)
        self.visible = False

        # Estado del flujo: "MENU_PRINCIPAL", "SUBMENU", "EVALUACION", "CHAT_TECNICO"
        self.estado_bot: str = "MENU_PRINCIPAL"
        self.categoria_seleccionada: Optional[Dict[str, Any]] = None
        self.subopcion_seleccionada: Optional[Dict[str, Any]] = None

        self._jobs_animacion: List[str] = []
        self._contenedor_chips_actual: Optional[ctk.CTkFrame] = None
        self._fila_typing_actual: Optional[ctk.CTkFrame] = None

        self.ticket_chat_activo: Optional[Ticket] = ticket_inicial_chat
        self._ticket_id_vista_actual: Optional[str] = None
        self._ultimo_estado_ticket_ui: Optional[str] = None
        self._ids_mensajes_renderizados: set[str] = set()
        self._ids_mensajes_sesion_bot: set[str] = set()
        self._poll_chat_job: Optional[str] = None
        self._enviando_mensaje: bool = False

        self._construir_interfaz()

        if ticket_inicial_chat is not None:
            self.activar_modo_chat_tecnico(ticket_inicial_chat, conservar_burbujas_actuales=False)
        else:
            self._restaurar_historial_o_iniciar()

    def _obtener_iniciales(self, nombre: str) -> str:
        partes = [p for p in nombre.split() if p and not p.startswith("(")]
        if len(partes) >= 2:
            return (partes[0][0] + partes[1][0]).upper()
        return (nombre[:2] or "US").upper()

    def mostrar_popup(self) -> None:
        self.place(relx=1.0, rely=1.0, x=-28, y=-70, anchor="se")
        self.visible = True
        try:
            self.lift()
        except Exception:
            pass
        self.after(40, self._desplazar_al_final)
        if self.estado_bot == "CHAT_TECNICO" and self.ticket_chat_activo:
            self._cargar_mensajes_chat_desde_servidor()

    def ocultar_popup(self) -> None:
        """Oculta la tarjeta sin destruirla para que al volver a abrirla no se recargue nada."""
        self.place_forget()
        self.visible = False
        if self.on_minimize:
            self.on_minimize()

    def _cancelar_animaciones_pendientes(self) -> None:
        for job_id in self._jobs_animacion:
            try:
                self.after_cancel(job_id)
            except Exception:
                pass
        self._jobs_animacion.clear()

        if self._fila_typing_actual is not None and self._fila_typing_actual.winfo_exists():
            self._fila_typing_actual.destroy()
        self._fila_typing_actual = None

    def _programar_animacion(self, ms: int, callback: Callable[[], None]) -> None:
        job_id = self.after(ms, callback)
        self._jobs_animacion.append(job_id)

    def _eliminar_chips_anteriores(self) -> None:
        if self._contenedor_chips_actual is not None and self._contenedor_chips_actual.winfo_exists():
            self._contenedor_chips_actual.destroy()
        self._contenedor_chips_actual = None

    def _guardar_mensaje_bot_remoto(self, autor_nombre: str, autor_rol: str, texto: str) -> None:
        """
        Persiste en Firebase cada burbuja del AI agent y registra su ID para que,
        al escalar al técnico, no se dupliquen ni se borren las burbujas en pantalla.
        """
        def _al_guardar(resp: Dict[str, Any]):
            msg_dict = resp.get("chat_msg")
            if isinstance(msg_dict, dict) and msg_dict.get("id"):
                mid = str(msg_dict["id"])
                self._ids_mensajes_sesion_bot.add(mid)
                self._ids_mensajes_renderizados.add(mid)

        self.cliente_tcp.enviar_comando_asincrono(
            "ENVIAR_MENSAJE_CHAT",
            {
                "ticket_id": self.bot_session_id,
                "autor_nombre": autor_nombre,
                "autor_rol": autor_rol,
                "mensaje": texto,
            },
            _al_guardar,
        )

    # =========================================================================
    # INTERFAZ ESTILIZADA ESTILO "AI AGENT"
    # =========================================================================

    def _construir_interfaz(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        topbar = ctk.CTkFrame(self, height=62, corner_radius=20, fg_color="transparent")
        topbar.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 2))
        topbar.grid_propagate(False)

        # Botón circular izquierdo: Abrir menú del AI agent (sin borrar el historial previo)
        self.btn_home_top = ctk.CTkButton(
            topbar,
            text="↺",
            width=36,
            height=36,
            corner_radius=18,
            fg_color="#FFFFFF",
            hover_color="#EEF2FF",
            border_width=1,
            border_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            command=self._volver_a_opciones_bot_conservando_historial,
        )
        self.btn_home_top.place(x=4, rely=0.5, anchor="w")

        self.pill_agente = ctk.CTkFrame(
            topbar,
            height=42,
            corner_radius=21,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E2E8F0",
        )
        self.pill_agente.place(relx=0.47, rely=0.5, anchor="center")

        self.icono_pill = IconoAgenteIACanvas(
            self.pill_agente,
            diametro=28,
            bg_parent="#FFFFFF",
            mostrar_punto_online=True,
        )
        self.icono_pill.pack(side="left", padx=(8, 6), pady=5)

        self.lbl_titulo_pill = ctk.CTkLabel(
            self.pill_agente,
            text="AI agent",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#1E293B",
        )
        self.lbl_titulo_pill.pack(side="left", padx=(0, 14), pady=6)

        # Botón '✕': Solo oculta el chat (no lo destruye ni recarga)
        self.btn_cerrar_top = ctk.CTkButton(
            topbar,
            text="✕",
            width=36,
            height=36,
            corner_radius=18,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            border_width=1,
            border_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self.ocultar_popup,
        )
        self.btn_cerrar_top.place(relx=1.0, x=-4, rely=0.5, anchor="e")

        # Botón '•••': Nueva consulta al AI agent
        self.btn_menu_dots = ctk.CTkButton(
            topbar,
            text="•••",
            width=36,
            height=36,
            corner_radius=18,
            fg_color="#FFFFFF",
            hover_color="#EEF2FF",
            border_width=1,
            border_color="#E2E8F0",
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._volver_a_opciones_bot_conservando_historial,
        )
        self.btn_menu_dots.place(relx=1.0, x=-46, rely=0.5, anchor="e")

        self.area_mensajes = ctk.CTkScrollableFrame(
            self,
            corner_radius=0,
            fg_color="#F4F6FA",
            scrollbar_button_color="#CBD5E1",
            scrollbar_button_hover_color="#94A3B8",
        )
        self.area_mensajes.grid(row=1, column=0, sticky="nsew", padx=8, pady=(2, 4))
        self.area_mensajes.grid_columnconfigure(0, weight=1)

        self.barra_input = ctk.CTkFrame(
            self,
            height=54,
            corner_radius=18,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E2E8F0",
        )
        self.barra_input.grid(row=2, column=0, sticky="ew", padx=14, pady=(2, 14))
        self.barra_input.grid_propagate(False)

        self.entry_mensaje = ctk.CTkEntry(
            self.barra_input,
            height=34,
            corner_radius=12,
            fg_color="#FFFFFF",
            border_width=0,
            text_color="#1E293B",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.entry_mensaje.pack(side="left", fill="x", expand=True, padx=(14, 6), pady=10)
        self.entry_mensaje.bind("<Return>", lambda _e: self._procesar_envio_usuario())

        self.btn_enviar = ctk.CTkButton(
            self.barra_input,
            text="Enviar",
            width=72,
            height=34,
            corner_radius=14,
            fg_color="#1E6BFF",
            hover_color="#1554D1",
            text_color="#FFFFFF",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._procesar_envio_usuario,
        )
        self.btn_enviar.pack(side="right", padx=(0, 10), pady=10)

    def _configurar_estado_entrada_chat(self, habilitado: bool, _placeholder: str = "") -> None:
        if habilitado:
            if self.entry_mensaje.cget("state") != "normal":
                self.entry_mensaje.configure(state="normal", text_color="#1E293B")
            self.btn_enviar.configure(
                state="normal",
                fg_color="#1E6BFF",
                hover_color="#1554D1",
                text="Enviar",
            )
        else:
            self.entry_mensaje.configure(state="normal")
            self.entry_mensaje.delete(0, "end")
            self.entry_mensaje.configure(state="disabled")
            self.btn_enviar.configure(
                state="disabled",
                fg_color="#94A3B8",
                text="Cerrado",
            )

    # =========================================================================
    # RESTAURACIÓN AUTOMÁTICA DE HISTORIAL DESDE FIREBASE
    # =========================================================================

    def _restaurar_historial_o_iniciar(self) -> None:
        """
        Restaura el chat del último ticket activo del trabajador (o su sesión de AI Agent)
        desde Firebase Cloud Firestore para que el chat nunca empiece vacío si ya había
        conversación guardada.
        """
        tickets_usr = self.obtener_tickets_usuario()
        tickets_activos = [t for t in tickets_usr if t.estado in ("Abierto", "Asignado", "En Proceso")]

        def _verificar_sesion_bot():
            def _al_recibir_bot(resp: Dict[str, Any]):
                def _gui_bot():
                    if not self.winfo_exists():
                        return
                    mensajes_bot = [MensajeChatTicket.from_dict(d) for d in resp.get("mensajes", [])]
                    if mensajes_bot:
                        self._ticket_id_vista_actual = self.bot_session_id
                        for m in mensajes_bot:
                            self._ids_mensajes_sesion_bot.add(m.id)
                            self._ids_mensajes_renderizados.add(m.id)
                            if m.autor_rol == "Usuario solicitante":
                                self._agregar_burbuja_usuario(m.mensaje)
                            else:
                                self._agregar_burbuja_agente(m.mensaje, etiqueta_badge="✦ Answered by AI")
                        opciones = [
                            {
                                "texto": f"  {cat['numero']}.  {cat['titulo']}",
                                "comando": lambda c=cat: self._seleccionar_categoria_menu(c),
                            }
                            for cat in ARBOL_CHATBOT_CLARO
                        ]
                        self._spawnear_opciones_progresivas(opciones, retraso_inicial_ms=100, intervalo_ms=85)
                    else:
                        self._iniciar_conversacion_bot()

                self.after(0, _gui_bot)

            self.cliente_tcp.enviar_comando_asincrono(
                "LISTAR_MENSAJES_CHAT",
                {"ticket_id": self.bot_session_id},
                _al_recibir_bot,
            )

        if tickets_activos:
            t_reciente = tickets_activos[0]

            def _al_recibir_tck(resp: Dict[str, Any]):
                def _gui_tck():
                    if not self.winfo_exists():
                        return
                    msgs_tck = resp.get("mensajes", [])
                    if msgs_tck:
                        self.activar_modo_chat_tecnico(t_reciente, conservar_burbujas_actuales=False)
                    else:
                        _verificar_sesion_bot()

                self.after(0, _gui_tck)

            self.cliente_tcp.enviar_comando_asincrono(
                "LISTAR_MENSAJES_CHAT",
                {"ticket_id": t_reciente.id},
                _al_recibir_tck,
            )
        else:
            _verificar_sesion_bot()

    # =========================================================================
    # BURBUJAS DE CONVERSACIÓN Y CHIPS PROGRESIVOS
    # =========================================================================

    def _mostrar_indicador_escribiendo(self) -> None:
        if self._fila_typing_actual is not None and self._fila_typing_actual.winfo_exists():
            self._fila_typing_actual.destroy()

        fila = ctk.CTkFrame(self.area_mensajes, fg_color="transparent")
        fila.pack(fill="x", padx=6, pady=6)

        icono = IconoAgenteIACanvas(fila, diametro=32, bg_parent="#F4F6FA")
        icono.pack(side="left", anchor="n", padx=(2, 8), pady=2)

        burbuja = ctk.CTkFrame(
            fila,
            corner_radius=16,
            fg_color="#2B4CFF",
        )
        burbuja.pack(side="left")

        ctk.CTkLabel(
            burbuja,
            text="•  •  •",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#FFFFFF",
        ).pack(padx=16, pady=8)

        self._fila_typing_actual = fila
        self._vincular_scroll_rueda(fila)
        self._solicitar_scroll_al_final()

    def _ocultar_indicador_escribiendo(self) -> None:
        if self._fila_typing_actual is not None and self._fila_typing_actual.winfo_exists():
            self._fila_typing_actual.destroy()
        self._fila_typing_actual = None

    def _vincular_scroll_rueda(self, widget) -> None:
        """Permite deslizar el chat con la rueda del ratón sobre cualquier burbuja o texto."""
        def _on_mousewheel(event):
            try:
                canvas = self.area_mensajes._parent_canvas
                pasos = int(-1 * (event.delta / 120)) if event.delta else 0
                if pasos != 0:
                    canvas.yview_scroll(pasos, "units")
            except Exception:
                pass

        try:
            widget.bind("<MouseWheel>", _on_mousewheel, add="+")
            for child in widget.winfo_children():
                self._vincular_scroll_rueda(child)
        except Exception:
            pass

    def _solicitar_scroll_al_final(self) -> None:
        self.after(15, self._desplazar_al_final)
        self.after(110, self._desplazar_al_final)

    def _agregar_burbuja_usuario(self, texto: str) -> None:
        fila = ctk.CTkFrame(self.area_mensajes, fg_color="transparent")
        fila.pack(fill="x", padx=6, pady=(8, 6))

        avatar = AvatarUsuarioCoralCanvas(
            fila,
            iniciales=self.iniciales_usuario,
            diametro=32,
            bg_parent="#F4F6FA",
        )
        avatar.pack(side="right", anchor="n", padx=(8, 2), pady=2)

        burbuja = ctk.CTkFrame(
            fila,
            corner_radius=18,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E8ECF2",
        )
        burbuja.pack(side="right", padx=(36, 0))

        ctk.CTkLabel(
            burbuja,
            text=texto,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#1E293B",
            wraplength=255,
            justify="left",
            anchor="w",
        ).pack(anchor="w", padx=16, pady=12)

        self._vincular_scroll_rueda(fila)
        self._solicitar_scroll_al_final()

    def _agregar_burbuja_agente(
        self,
        texto: str,
        etiqueta_badge: str = "✦ Answered by AI",
        color_burbuja: str = "#2B4CFF",
    ) -> None:
        self._ocultar_indicador_escribiendo()

        fila = ctk.CTkFrame(self.area_mensajes, fg_color="transparent")
        fila.pack(fill="x", padx=6, pady=(6, 6))

        icono = IconoAgenteIACanvas(
            fila,
            diametro=32,
            bg_parent="#F4F6FA",
            color_circulo="#1E6BFF" if color_burbuja == "#2B4CFF" else "#0F172A",
        )
        icono.pack(side="left", anchor="n", padx=(2, 8), pady=4)

        col_burbuja = ctk.CTkFrame(fila, fg_color="transparent")
        col_burbuja.pack(side="left", anchor="w")

        burbuja = ctk.CTkFrame(
            col_burbuja,
            corner_radius=18,
            fg_color=color_burbuja,
        )
        burbuja.pack(anchor="w")

        ctk.CTkLabel(
            burbuja,
            text=texto,
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#FFFFFF",
            wraplength=265,
            justify="left",
            anchor="w",
        ).pack(anchor="w", padx=16, pady=(12, 12))

        if etiqueta_badge:
            badge_pill = ctk.CTkFrame(
                col_burbuja,
                height=24,
                corner_radius=12,
                fg_color="#FFFFFF",
                border_width=1,
                border_color="#E2E8F0",
            )
            badge_pill.pack(anchor="center", pady=(4, 0))

            ctk.CTkLabel(
                badge_pill,
                text=etiqueta_badge,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
                text_color="#4F46E5" if "AI" in etiqueta_badge or "IA" in etiqueta_badge else "#0062FF",
            ).pack(padx=12, pady=2)

        self._vincular_scroll_rueda(fila)
        self._solicitar_scroll_al_final()

    def _spawnear_opciones_progresivas(
        self,
        opciones: List[Dict[str, Any]],
        retraso_inicial_ms: int = 140,
        intervalo_ms: int = 115,
    ) -> None:
        self._eliminar_chips_anteriores()

        contenedor = ctk.CTkFrame(self.area_mensajes, fg_color="transparent")
        contenedor.pack(fill="x", padx=(44, 12), pady=(2, 8))
        self._contenedor_chips_actual = contenedor

        def _crear_chip(item: Dict[str, Any]) -> None:
            if not contenedor.winfo_exists():
                return
            es_destacado = item.get("destacado", False)
            es_exito = item.get("exito", False)

            if es_destacado:
                fg = "#1E6BFF"
                hover = "#1554D1"
                txt_col = "#FFFFFF"
                borde = "#1E6BFF"
            elif es_exito:
                fg = "#10B981"
                hover = "#059669"
                txt_col = "#FFFFFF"
                borde = "#10B981"
            else:
                fg = "#FFFFFF"
                hover = "#EEF2FF"
                txt_col = "#1E293B"
                borde = "#DCE3F0"

            btn = ctk.CTkButton(
                contenedor,
                text=item["texto"],
                anchor="w",
                height=34,
                corner_radius=14,
                fg_color=fg,
                hover_color=hover,
                border_width=1,
                border_color=borde,
                text_color=txt_col,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                command=item["comando"],
            )
            btn.pack(fill="x", pady=3)
            self._vincular_scroll_rueda(btn)
            self._solicitar_scroll_al_final()

        for idx, op in enumerate(opciones):
            tiempo = retraso_inicial_ms + (idx * intervalo_ms)
            self._programar_animacion(tiempo, lambda item=op: _crear_chip(item))

    def _desplazar_al_final(self) -> None:
        try:
            if not self.winfo_exists():
                return
            self.area_mensajes.update_idletasks()
            canvas = self.area_mensajes._parent_canvas
            bbox = canvas.bbox("all")
            if bbox:
                canvas.configure(scrollregion=bbox)
            canvas.yview_moveto(1.0)
        except Exception:
            pass

    # =========================================================================
    # FASE 1: FLUJO DEL ASISTENTE IA CON APARICIÓN PROGRESIVA Y PERSISTENCIA
    # =========================================================================

    def _volver_a_opciones_bot_conservando_historial(self) -> None:
        """
        Abre una nueva consulta con el AI agent al final de la conversación actual
        sin borrar las burbujas previas.
        """
        self._cancelar_animaciones_pendientes()
        self._detener_sondeo_chat()
        self.ticket_chat_activo = None
        self._ticket_id_vista_actual = self.bot_session_id
        self._ids_mensajes_sesion_bot.clear()
        self.lbl_titulo_pill.configure(text="AI agent")
        self.icono_pill.redibujar(color_circulo="#1E6BFF", color_punto="#10B981")
        self._configurar_estado_entrada_chat(True, "Selecciona una opción o escribe aquí...")
        self._mostrar_menu_principal(saludo_inicial=False)

    def _iniciar_conversacion_bot(self) -> None:
        self._ticket_id_vista_actual = self.bot_session_id
        self.lbl_titulo_pill.configure(text="AI agent")
        self.icono_pill.redibujar(color_circulo="#1E6BFF", color_punto="#10B981")
        self._configurar_estado_entrada_chat(True, "Selecciona una opción o escribe aquí...")
        self._mostrar_menu_principal(saludo_inicial=True)

    def _mostrar_menu_principal(self, saludo_inicial: bool = True) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        self.estado_bot = "MENU_PRINCIPAL"
        self.categoria_seleccionada = None
        self.subopcion_seleccionada = None

        nombre_corto = self.usuario_actual.nombre_completo.split("(")[0].strip().split(" ")[0]
        if saludo_inicial:
            texto_saludo = f"Hola {nombre_corto}, soy tu asistente de soporte TI. ¿En qué puedo ayudarte hoy?"
        else:
            texto_saludo = "¿En qué otra categoría necesitas ayuda hoy?"

        self._mostrar_indicador_escribiendo()

        def _mostrar_saludo_y_opciones():
            self._agregar_burbuja_agente(texto_saludo, etiqueta_badge="✦ Answered by AI")
            self._guardar_mensaje_bot_remoto("AI agent", "Bot", texto_saludo)
            opciones = [
                {
                    "texto": f"  {cat['numero']}.  {cat['titulo']}",
                    "comando": lambda c=cat: self._seleccionar_categoria_menu(c),
                }
                for cat in ARBOL_CHATBOT_CLARO
            ]
            opciones.append(
                {
                    "texto": "  ✦  Chatear directamente con el Técnico",
                    "destacado": True,
                    "comando": self._conectar_directo_con_tecnico_desde_menu,
                }
            )
            self._spawnear_opciones_progresivas(opciones, retraso_inicial_ms=140, intervalo_ms=115)

        self._programar_animacion(380, _mostrar_saludo_y_opciones)

    def _obtener_ticket_activo_disponible(self) -> Optional[Ticket]:
        if self.ticket_chat_activo and self.ticket_chat_activo.estado in ("Abierto", "Asignado", "En Proceso"):
            return self.ticket_chat_activo
        for t in self.obtener_tickets_usuario():
            if t.estado in ("Abierto", "Asignado", "En Proceso"):
                return t
        return None

    def _conectar_directo_con_tecnico_desde_menu(self) -> None:
        t_activo = self._obtener_ticket_activo_disponible()
        if t_activo is not None:
            self._cancelar_animaciones_pendientes()
            self._eliminar_chips_anteriores()
            self.activar_modo_chat_tecnico(t_activo, conservar_burbujas_actuales=True)
        else:
            self._escalar_a_tecnico_creando_ticket()

    def _seleccionar_categoria_menu(self, cat: Dict[str, Any]) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        self.estado_bot = "SUBMENU"
        self.categoria_seleccionada = cat

        msg_usr = f"Necesito ayuda con {cat['titulo'].lower()}."
        self._agregar_burbuja_usuario(msg_usr)
        self._guardar_mensaje_bot_remoto(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_usr)
        self._mostrar_indicador_escribiendo()

        def _responder_submenu():
            msg_bot = f"¡Por supuesto! Selecciona el caso que mejor describe lo que ocurre con {cat['titulo'].lower()}:"
            self._agregar_burbuja_agente(msg_bot, etiqueta_badge="✦ Answered by AI")
            self._guardar_mensaje_bot_remoto("AI agent", "Bot", msg_bot)

            opciones_sub = [
                {
                    "texto": f"  {sub['numero']}.  {sub['asunto']}",
                    "comando": lambda s=sub: self._seleccionar_subopcion(s),
                }
                for sub in cat.get("subopciones", [])
            ]
            opciones_sub.append(
                {
                    "texto": "  ↩  Ver otras categorías",
                    "comando": lambda: self._mostrar_menu_principal(saludo_inicial=False),
                }
            )
            self._spawnear_opciones_progresivas(opciones_sub, retraso_inicial_ms=140, intervalo_ms=120)

        self._programar_animacion(420, _responder_submenu)

    def _seleccionar_subopcion(self, sub: Dict[str, Any]) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        self.estado_bot = "EVALUACION"
        self.subopcion_seleccionada = sub

        msg_usr = sub["asunto"]
        self._agregar_burbuja_usuario(msg_usr)
        self._guardar_mensaje_bot_remoto(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_usr)
        self._mostrar_indicador_escribiendo()

        def _responder_diagnostico():
            msg_bot = f"{sub['respuesta_bot']}\n\n¿Esto solucionó tu inconveniente?"
            self._agregar_burbuja_agente(msg_bot, etiqueta_badge="✦ Answered by AI")
            self._guardar_mensaje_bot_remoto("AI agent", "Bot", msg_bot)

            opciones_eval = [
                {
                    "texto": "  ✓  Sí, ya quedó solucionado",
                    "exito": True,
                    "comando": self._confirmar_resuelto_por_bot,
                },
                {
                    "texto": "  ✦  No se resolvió — Chatear con el Técnico",
                    "destacado": True,
                    "comando": self._escalar_a_tecnico_creando_ticket,
                },
                {
                    "texto": "  ↩  Consultar otro tema",
                    "comando": lambda: self._mostrar_menu_principal(saludo_inicial=False),
                },
            ]
            self._spawnear_opciones_progresivas(opciones_eval, retraso_inicial_ms=140, intervalo_ms=130)

        self._programar_animacion(450, _responder_diagnostico)

    def _confirmar_resuelto_por_bot(self) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        msg_usr = "Sí, ya quedó solucionado. ¡Gracias!"
        self._agregar_burbuja_usuario(msg_usr)
        self._guardar_mensaje_bot_remoto(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_usr)
        self._mostrar_indicador_escribiendo()

        def _despedida():
            msg_bot = (
                "¡Excelente! Me alegra haberlo resuelto contigo al instante. "
                "Si necesitas algo más, aquí estaré disponible."
            )
            self._agregar_burbuja_agente(msg_bot, etiqueta_badge="✦ Answered by AI")
            self._guardar_mensaje_bot_remoto("AI agent", "Bot", msg_bot)
            self._spawnear_opciones_progresivas(
                [
                    {
                        "texto": "  ↺  Hacer otra consulta",
                        "comando": lambda: self._mostrar_menu_principal(saludo_inicial=False),
                    }
                ],
                retraso_inicial_ms=150,
                intervalo_ms=115,
            )

        self._programar_animacion(380, _despedida)

    # =========================================================================
    # FASE 2: ESCALADO FLUIDO (SIN RECARGAR) Y CHAT POR TICKET ACTIVO
    # =========================================================================

    def _resolver_activo_para_categoria(self, tipo_preferido: str) -> str:
        activos = self.obtener_activos()
        if not activos:
            return "1"
        for a in activos:
            if a.tipo.lower() == tipo_preferido.lower():
                return a.id
        return activos[0].id

    def _escalar_a_tecnico_creando_ticket(self) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        cat = self.categoria_seleccionada or ARBOL_CHATBOT_CLARO[0]
        sub = self.subopcion_seleccionada or cat["subopciones"][0]

        msg_usr = "No se resolvió. Necesito hablar directamente con el técnico."
        self._agregar_burbuja_usuario(msg_usr)
        self._guardar_mensaje_bot_remoto(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_usr)
        self._mostrar_indicador_escribiendo()

        activo_id = self._resolver_activo_para_categoria(cat.get("tipo_activo_preferido", "Estación de Trabajo"))
        urgencia = cat.get("urgencia", "Media")
        impacto = "Alto" if urgencia == "Alta" else "Medio"
        titulo_ticket = sub.get("asunto", f"Soporte en {cat.get('categoria', 'Software')}")
        descripcion_ticket = (
            f"[Escalado desde AI Agent]\n"
            f"Categoría: {cat.get('titulo')}\n"
            f"Inconveniente: {titulo_ticket}\n"
            f"El trabajador realizó los pasos guiados del asistente IA sin resolver el fallo y solicitó chat directo."
        )

        datos_crear = {
            "titulo": titulo_ticket,
            "descripcion": descripcion_ticket,
            "categoria": cat.get("categoria", "Software"),
            "activo_id": activo_id,
            "solicitante_id": self.usuario_actual.id,
            "solicitante_nombre": self.usuario_actual.nombre_completo,
            "impacto": impacto,
            "urgencia": urgencia,
            "bot_session_id": self.bot_session_id,
        }

        def _al_crear(resp: Dict[str, Any]):
            def _gui():
                if not self.winfo_exists():
                    return
                if not resp.get("ok") or not resp.get("ticket"):
                    self._agregar_burbuja_agente(
                        f"No fue posible conectar con el servidor: {resp.get('mensaje', 'Error de red')}",
                        etiqueta_badge="✦ Error de conexión",
                    )
                    return

                ticket_creado = Ticket.from_dict(resp["ticket"])
                self.on_ticket_creado_o_actualizado()
                tec_nombre = (ticket_creado.tecnico_nombre or "Juan David Piracón Guauque").split("(")[0].strip()

                # Agregamos el mensaje de bienvenida al ticket también en Firebase sin borrar las burbujas actuales
                msg_handoff = (
                    f"He registrado tu solicitud con el código {ticket_creado.codigo} y te he conectado "
                    f"en vivo con {tec_nombre}. Puedes escribirle directamente aquí abajo."
                )
                self._agregar_burbuja_agente(
                    msg_handoff,
                    etiqueta_badge=f"✦ Ticket {ticket_creado.codigo} · Activo",
                )

                def _al_guardar_handoff(r_msg: Dict[str, Any]):
                    m_d = r_msg.get("chat_msg")
                    if isinstance(m_d, dict) and m_d.get("id"):
                        self._ids_mensajes_renderizados.add(str(m_d["id"]))
                    self.after(0, lambda: self.activar_modo_chat_tecnico(ticket_creado, conservar_burbujas_actuales=True))

                self.cliente_tcp.enviar_comando_asincrono(
                    "ENVIAR_MENSAJE_CHAT",
                    {
                        "ticket_id": ticket_creado.id,
                        "autor_nombre": "AI agent",
                        "autor_rol": "Bot",
                        "mensaje": msg_handoff,
                    },
                    _al_guardar_handoff,
                )

            self.after(0, _gui)

        self.cliente_tcp.enviar_comando_asincrono("CREAR_TICKET", datos_crear, _al_crear)

    def activar_modo_chat_tecnico(self, ticket: Ticket, conservar_burbujas_actuales: bool = False) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        mismo_ticket = (
            self._ticket_id_vista_actual == str(ticket.id)
            and self.estado_bot == "CHAT_TECNICO"
        )
        self.estado_bot = "CHAT_TECNICO"
        self.ticket_chat_activo = ticket

        if not conservar_burbujas_actuales and not mismo_ticket:
            self._ids_mensajes_renderizados.clear()
            for w in self.area_mensajes.winfo_children():
                w.destroy()
        else:
            # Si venimos de escalar el bot en vivo, marcamos los IDs de la sesión de bot como ya renderizados
            self._ids_mensajes_renderizados.update(self._ids_mensajes_sesion_bot)

        self._ticket_id_vista_actual = str(ticket.id)
        self._ultimo_estado_ticket_ui = None
        self.actualizar_estado_ticket_en_vivo(ticket)
        self._cargar_mensajes_chat_desde_servidor()
        self._iniciar_sondeo_chat()

    def actualizar_estado_ticket_en_vivo(self, ticket_actualizado: Ticket) -> None:
        """
        Actualiza en vivo el estado del ticket activo en el chat:
        - Si el ticket está 'Abierto', 'Asignado' o 'En Proceso': el chat está ACTIVO para enviar mensajes.
        - Si el ticket pasa a 'Resuelto' o 'Cerrado': el chat pasa a MODO LECTURA (conservando todo el historial en Firebase).
        """
        if (
            self.estado_bot != "CHAT_TECNICO"
            or not self.ticket_chat_activo
            or str(self.ticket_chat_activo.id) != str(ticket_actualizado.id)
        ):
            return

        self.ticket_chat_activo = ticket_actualizado
        clave_ui = f"{ticket_actualizado.id}:{ticket_actualizado.estado}"
        if self._ultimo_estado_ticket_ui == clave_ui:
            return
        self._ultimo_estado_ticket_ui = clave_ui

        es_activo = ticket_actualizado.estado in ("Abierto", "Asignado", "En Proceso")

        if es_activo:
            self.lbl_titulo_pill.configure(text=f"Técnico · {ticket_actualizado.codigo}")
            self.icono_pill.redibujar(color_circulo="#0F172A", color_punto="#10B981")
            self._configurar_estado_entrada_chat(True)
            self._eliminar_chips_anteriores()
        else:
            self.lbl_titulo_pill.configure(text=f"{ticket_actualizado.codigo} · {ticket_actualizado.estado}")
            self.icono_pill.redibujar(color_circulo="#64748B", color_punto="#94A3B8")
            self._configurar_estado_entrada_chat(False)
            if self._contenedor_chips_actual is None or not self._contenedor_chips_actual.winfo_exists():
                self._spawnear_opciones_progresivas(
                    [
                        {
                            "texto": "  ↺  Iniciar nueva consulta con AI agent",
                            "destacado": True,
                            "comando": self._volver_a_opciones_bot_conservando_historial,
                        }
                    ],
                    retraso_inicial_ms=80,
                    intervalo_ms=80,
                )

    def _iniciar_sondeo_chat(self) -> None:
        self._detener_sondeo_chat()
        self._poll_chat_job = self.after(1800, self._ciclo_sondeo_chat)

    def _detener_sondeo_chat(self) -> None:
        if self._poll_chat_job is not None:
            try:
                self.after_cancel(self._poll_chat_job)
            except Exception:
                pass
            self._poll_chat_job = None

    def _ciclo_sondeo_chat(self) -> None:
        if not self.winfo_exists() or self.estado_bot != "CHAT_TECNICO" or not self.ticket_chat_activo:
            return
        self._cargar_mensajes_chat_desde_servidor()
        self._poll_chat_job = self.after(1800, self._ciclo_sondeo_chat)

    def _cargar_mensajes_chat_desde_servidor(self) -> None:
        if not self.ticket_chat_activo or self._enviando_mensaje:
            return
        tid = str(self.ticket_chat_activo.id)
        t_cod = self.ticket_chat_activo.codigo
        t_estado = self.ticket_chat_activo.estado
        tec_nombre = (self.ticket_chat_activo.tecnico_nombre or "Juan David Piracón Guauque").split("(")[0].strip()

        def _al_recibir(resp: Dict[str, Any]):
            def _gui():
                if (
                    not self.winfo_exists()
                    or self._enviando_mensaje
                    or not self.ticket_chat_activo
                    or str(self.ticket_chat_activo.id) != tid
                ):
                    return
                if not resp.get("ok"):
                    return
                lista_raw = resp.get("mensajes", [])
                for d in lista_raw:
                    m = MensajeChatTicket.from_dict(d)
                    if m.id in self._ids_mensajes_renderizados:
                        continue
                    self._ids_mensajes_renderizados.add(m.id)
                    hora_corta = m.fecha.split(" ")[-1][:5] if " " in m.fecha else m.fecha[:5]
                    if m.autor_rol == "Usuario solicitante":
                        self._agregar_burbuja_usuario(m.mensaje)
                    elif m.autor_rol == "Bot":
                        self._agregar_burbuja_agente(
                            m.mensaje,
                            etiqueta_badge="✦ Answered by AI",
                            color_burbuja="#2B4CFF",
                        )
                    else:
                        self._agregar_burbuja_agente(
                            m.mensaje,
                            etiqueta_badge=f"✦ {m.autor_nombre} · {hora_corta}",
                            color_burbuja="#0F172A",
                        )

                if not self._ids_mensajes_renderizados and not self.area_mensajes.winfo_children():
                    if t_estado in ("Abierto", "Asignado", "En Proceso"):
                        self._agregar_burbuja_agente(
                            f"Chat activo para el ticket {t_cod} con {tec_nombre}. "
                            f"Escribe tu mensaje abajo.",
                            etiqueta_badge=f"✦ Ticket {t_cod} · En atención",
                        )
                    else:
                        self._agregar_burbuja_agente(
                            f"El ticket {t_cod} se encuentra {t_estado}. No se registraron mensajes de chat adicionales.",
                            etiqueta_badge=f"✦ Ticket {t_cod} · {t_estado}",
                        )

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

    # =========================================================================
    # PROCESAMIENTO DE ENTRADA MANUAL DEL USUARIO (MENÚ O MENSAJE DIRECTO)
    # =========================================================================

    def _enviar_mensaje_directo_en_ticket(self, ticket: Ticket, texto: str) -> None:
        if ticket.estado in ("Resuelto", "Cerrado"):
            self.actualizar_estado_ticket_en_vivo(ticket)
            return

        if self.estado_bot != "CHAT_TECNICO" or not self.ticket_chat_activo or str(self.ticket_chat_activo.id) != str(ticket.id):
            self._cancelar_animaciones_pendientes()
            self._eliminar_chips_anteriores()
            self.estado_bot = "CHAT_TECNICO"
            self.ticket_chat_activo = ticket
            self._ticket_id_vista_actual = str(ticket.id)
            self._ids_mensajes_renderizados.update(self._ids_mensajes_sesion_bot)
            self._ultimo_estado_ticket_ui = None
            self.actualizar_estado_ticket_en_vivo(ticket)
            self._iniciar_sondeo_chat()

        tid = str(ticket.id)
        self._enviando_mensaje = True

        def _al_enviar_msg(resp: Dict[str, Any]):
            def _gui_envio():
                self._enviando_mensaje = False
                if not self.winfo_exists():
                    return
                msg_dict = resp.get("chat_msg")
                if resp.get("ok") and isinstance(msg_dict, dict) and msg_dict.get("id"):
                    mid = str(msg_dict["id"])
                    if mid not in self._ids_mensajes_renderizados:
                        self._ids_mensajes_renderizados.add(mid)
                        self._agregar_burbuja_usuario(msg_dict.get("mensaje", texto))
                self._cargar_mensajes_chat_desde_servidor()

            try:
                if self.winfo_exists():
                    self.after(0, _gui_envio)
            except Exception:
                self._enviando_mensaje = False

        self.cliente_tcp.enviar_comando_asincrono(
            "ENVIAR_MENSAJE_CHAT",
            {
                "ticket_id": tid,
                "autor_nombre": self.usuario_actual.nombre_completo,
                "autor_rol": "Usuario solicitante",
                "mensaje": texto,
            },
            _al_enviar_msg,
        )

    def _enviar_mensaje_directo_creando_ticket(self, texto: str) -> None:
        self._cancelar_animaciones_pendientes()
        self._eliminar_chips_anteriores()

        cat = self.categoria_seleccionada or ARBOL_CHATBOT_CLARO[2]
        activo_id = self._resolver_activo_para_categoria(cat.get("tipo_activo_preferido", "Estación de Trabajo"))
        urgencia = cat.get("urgencia", "Media")
        impacto = "Alto" if urgencia == "Alta" else "Medio"
        titulo_ticket = texto[:110] if len(texto) >= 4 else f"Consulta directa por Chat ({cat.get('categoria', 'Software')})"
        descripcion_ticket = (
            f"[Mensaje directo desde Chat TI]\n"
            f"Mensaje del trabajador: {texto}"
        )

        self._agregar_burbuja_usuario(texto)
        self._guardar_mensaje_bot_remoto(self.usuario_actual.nombre_completo, "Usuario solicitante", texto)
        self._mostrar_indicador_escribiendo()

        datos_crear = {
            "titulo": titulo_ticket,
            "descripcion": descripcion_ticket,
            "categoria": cat.get("categoria", "Software"),
            "activo_id": activo_id,
            "solicitante_id": self.usuario_actual.id,
            "solicitante_nombre": self.usuario_actual.nombre_completo,
            "impacto": impacto,
            "urgencia": urgencia,
            "bot_session_id": self.bot_session_id,
        }

        def _al_crear(resp: Dict[str, Any]):
            def _gui():
                if not self.winfo_exists():
                    return
                if not resp.get("ok") or not resp.get("ticket"):
                    self._agregar_burbuja_agente(
                        f"No fue posible enviar el mensaje: {resp.get('mensaje', 'Error de red')}",
                        etiqueta_badge="✦ Error de conexión",
                    )
                    return

                ticket_creado = Ticket.from_dict(resp["ticket"])
                self.on_ticket_creado_o_actualizado()
                tec_nombre = (ticket_creado.tecnico_nombre or "Juan David Piracón Guauque").split("(")[0].strip()

                msg_handoff = (
                    f"Tu mensaje fue enviado a {tec_nombre} en el ticket activo {ticket_creado.codigo}. "
                    f"Te responderá por este mismo chat."
                )
                self._agregar_burbuja_agente(
                    msg_handoff,
                    etiqueta_badge=f"✦ Ticket {ticket_creado.codigo} · Activo",
                )

                def _al_guardar_handoff(r_msg: Dict[str, Any]):
                    m_d = r_msg.get("chat_msg")
                    if isinstance(m_d, dict) and m_d.get("id"):
                        self._ids_mensajes_renderizados.add(str(m_d["id"]))
                    self.after(0, lambda: self.activar_modo_chat_tecnico(ticket_creado, conservar_burbujas_actuales=True))

                self.cliente_tcp.enviar_comando_asincrono(
                    "ENVIAR_MENSAJE_CHAT",
                    {
                        "ticket_id": ticket_creado.id,
                        "autor_nombre": "AI agent",
                        "autor_rol": "Bot",
                        "mensaje": msg_handoff,
                    },
                    _al_guardar_handoff,
                )

            self.after(0, _gui)

        self.cliente_tcp.enviar_comando_asincrono("CREAR_TICKET", datos_crear, _al_crear)

    def _procesar_envio_usuario(self) -> None:
        texto = self.entry_mensaje.get().strip()
        if not texto:
            return
        self.entry_mensaje.delete(0, "end")

        # 1. Si ya está en modo Chat con Técnico sobre un ticket activo, envía directo
        if self.estado_bot == "CHAT_TECNICO" and self.ticket_chat_activo:
            self._enviar_mensaje_directo_en_ticket(self.ticket_chat_activo, texto)
            return

        # 2. Si está en algún menú del AI Agent pero escribe el número exacto de una opción
        if self.estado_bot == "MENU_PRINCIPAL":
            for cat in ARBOL_CHATBOT_CLARO:
                if texto == cat["numero"]:
                    self._seleccionar_categoria_menu(cat)
                    return

        elif self.estado_bot == "SUBMENU" and self.categoria_seleccionada:
            if texto == "0":
                self._mostrar_menu_principal(saludo_inicial=False)
                return
            for sub in self.categoria_seleccionada.get("subopciones", []):
                if texto == sub["numero"]:
                    self._seleccionar_subopcion(sub)
                    return

        elif self.estado_bot == "EVALUACION":
            if texto == "1":
                self._confirmar_resuelto_por_bot()
                return
            if texto == "2":
                self._escalar_a_tecnico_creando_ticket()
                return

        # 3. Cualquier mensaje directo escrito por el trabajador se envía directamente al Técnico
        t_activo = self._obtener_ticket_activo_disponible()
        if t_activo is not None:
            self._enviar_mensaje_directo_en_ticket(t_activo, texto)
        else:
            self._enviar_mensaje_directo_creando_ticket(texto)
