"""
Widget Flotante Estilizado "AI Agent" + Chat en Vivo por Ticket Activo (Flet)
- Diseño con Google Material Icons, animaciones fluidas de entrada/salida y aparición
  progresiva de opciones.
- Scroll nativo de Flutter (`ft.ListView(auto_scroll=True)`) sin cortes ni bloqueos.
- Persistencia completa en Firebase Cloud Firestore (`mensajes_chat`):
  - Al ocultar/abrir la tarjeta no se destruye ni se recarga la conversación.
  - Si el trabajador escribe un mensaje directo, lo envía al técnico sobre su ticket activo
    (o crea uno automáticamente si no tiene ticket activo).
  - El chat de un ticket solo permite enviar mensajes mientras esté activo
    ('Abierto', 'Asignado', 'En Proceso'). Si pasa a 'Resuelto' o 'Cerrado', conserva
    todo el historial en modo lectura.
"""

import asyncio
from typing import Dict, Any, List, Optional, Callable
import flet as ft
from modelos.entidades import Usuario, Ticket, ActivoTecnologico, MensajeChatTicket
from red_multihilo.cliente_tcp import ClienteTCPTickets
from presentacion_flet.tema_flet import PALETA_FLET, sombra_suave, obtener_iniciales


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


def construir_burbuja_chat_flet(
    mensaje: str,
    autor_nombre: str,
    autor_rol: str,
    es_propio: bool,
    hora: str = "",
) -> ft.Row:
    """
    Construye una burbuja de chat estilizada reutilizable tanto en la Vista Empleado
    como en la Vista Técnico.
    """
    if es_propio:
        iniciales = obtener_iniciales(autor_nombre)
        es_tecnico = autor_rol == "Técnico de soporte"
        bg_burbuja = PALETA_FLET["ocean"] if es_tecnico else PALETA_FLET["surface"]
        color_txt = "#FFFFFF" if es_tecnico else PALETA_FLET["text_dark"]
        color_hora = "#CBE6FA" if es_tecnico else PALETA_FLET["text_light"]
        borde = None if es_tecnico else ft.Border.all(1, PALETA_FLET["border"])

        burbuja = ft.Container(
            bgcolor=bg_burbuja,
            border=borde,
            border_radius=ft.BorderRadius.only(top_left=18, top_right=18, bottom_left=18, bottom_right=4),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            shadow=sombra_suave(10, 3, 0.08),
            width=260,
            content=ft.Column(
                spacing=3,
                tight=True,
                controls=[
                    ft.Text(mensaje, size=13, color=color_txt),
                    *(
                        [
                            ft.Row(
                                alignment=ft.MainAxisAlignment.END,
                                controls=[ft.Text(hora, size=10, color=color_hora)],
                            )
                        ]
                        if hora
                        else []
                    ),
                ],
            ),
        )
        avatar = ft.Container(
            width=32,
            height=32,
            border_radius=ft.BorderRadius.all(16),
            bgcolor=PALETA_FLET["mint"] if es_tecnico else PALETA_FLET["coral"],
            alignment=ft.Alignment.CENTER,
            content=ft.Text(iniciales, size=11, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
        )
        return ft.Row(
            alignment=ft.MainAxisAlignment.END,
            vertical_alignment=ft.CrossAxisAlignment.START,
            spacing=8,
            controls=[burbuja, avatar],
        )

    # Mensaje recibido (AI Agent, Técnico o Solicitante)
    es_bot = autor_rol == "Bot"
    es_tec = autor_rol == "Técnico de soporte"

    if es_bot:
        icono_izq = ft.Container(
            width=32,
            height=32,
            border_radius=ft.BorderRadius.all(16),
            bgcolor=PALETA_FLET["ai_blue"],
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.SMART_TOY_ROUNDED, size=18, color="#FFFFFF"),
        )
        bg = PALETA_FLET["ai_blue"]
        txt_col = "#FFFFFF"
        badge_texto = "✦ Answered by AI"
        badge_col = PALETA_FLET["ai_indigo"]
    elif es_tec:
        icono_izq = ft.Container(
            width=32,
            height=32,
            border_radius=ft.BorderRadius.all(16),
            bgcolor=PALETA_FLET["ocean"],
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.SUPPORT_AGENT_ROUNDED, size=18, color="#FFFFFF"),
        )
        bg = PALETA_FLET["ocean"]
        txt_col = "#FFFFFF"
        badge_texto = f"✦ {autor_nombre}" + (f" · {hora}" if hora else "")
        badge_col = PALETA_FLET["ocean"]
    else:
        icono_izq = ft.Container(
            width=32,
            height=32,
            border_radius=ft.BorderRadius.all(16),
            bgcolor=PALETA_FLET["coral"],
            alignment=ft.Alignment.CENTER,
            content=ft.Text(obtener_iniciales(autor_nombre), size=11, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
        )
        bg = PALETA_FLET["surface"]
        txt_col = PALETA_FLET["text_dark"]
        badge_texto = f"{autor_nombre}" + (f" · {hora}" if hora else "")
        badge_col = PALETA_FLET["coral"]

    burbuja = ft.Container(
        bgcolor=bg,
        border=ft.Border.all(1, PALETA_FLET["border"]) if bg == PALETA_FLET["surface"] else None,
        border_radius=ft.BorderRadius.only(top_left=4, top_right=18, bottom_left=18, bottom_right=18),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        shadow=sombra_suave(10, 3, 0.08),
        width=262,
        content=ft.Text(mensaje, size=13, color=txt_col),
    )

    badge = ft.Container(
        bgcolor=PALETA_FLET["surface"],
        border=ft.Border.all(1, PALETA_FLET["border"]),
        border_radius=ft.BorderRadius.all(12),
        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
        content=ft.Text(badge_texto, size=10, weight=ft.FontWeight.BOLD, color=badge_col),
    )

    return ft.Row(
        alignment=ft.MainAxisAlignment.START,
        vertical_alignment=ft.CrossAxisAlignment.START,
        spacing=8,
        controls=[
            icono_izq,
            ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[burbuja, badge],
            ),
        ],
    )


class ChatbotFlotanteFlet:
    """
    Controlador de la tarjeta flotante 'AI agent' y chat en vivo con el técnico
    para la Vista Empleado en Flet.
    """

    def __init__(
        self,
        page: ft.Page,
        usuario_actual: Usuario,
        cliente_tcp: ClienteTCPTickets,
        obtener_activos: Callable[[], List[ActivoTecnologico]],
        obtener_tickets_usuario: Callable[[], List[Ticket]],
        on_ticket_creado: Callable[[], None],
    ):
        self.page = page
        self.usuario_actual = usuario_actual
        self.cliente_tcp = cliente_tcp
        self.obtener_activos = obtener_activos
        self.obtener_tickets_usuario = obtener_tickets_usuario
        self.on_ticket_creado = on_ticket_creado

        self.bot_session_id = f"BOT_{self.usuario_actual.id}"
        self.estado_bot = "MENU_PRINCIPAL"
        self.categoria_sel: Optional[Dict[str, Any]] = None
        self.subopcion_sel: Optional[Dict[str, Any]] = None

        self.ticket_activo: Optional[Ticket] = None
        self._ticket_id_vista: Optional[str] = None
        self._ultimo_estado_ui: Optional[str] = None
        self._ids_renderizados: set[str] = set()
        self._ids_bot: set[str] = set()
        self._inicializado = False
        self._enviando = False
        self._visible = False
        self._sondeo_activo = False
        self._gen_anim = 0

        self._chips_ctrl: Optional[ft.Control] = None
        self._typing_ctrl: Optional[ft.Control] = None

        self._construir_ui()

    def _construir_ui(self) -> None:
        self.lbl_pill = ft.Text(
            "AI agent",
            size=13,
            weight=ft.FontWeight.BOLD,
            color=PALETA_FLET["text_dark"],
        )
        self.dot_estado = ft.Container(
            width=9,
            height=9,
            border_radius=ft.BorderRadius.all(5),
            bgcolor=PALETA_FLET["success"],
            border=ft.Border.all(1.5, "#FFFFFF"),
        )
        self.icono_pill_bg = ft.Container(
            width=30,
            height=30,
            border_radius=ft.BorderRadius.all(15),
            bgcolor=PALETA_FLET["ai_blue"],
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.SMART_TOY_ROUNDED, size=17, color="#FFFFFF"),
        )

        self.pill_central = ft.Container(
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(22),
            padding=ft.Padding.only(left=6, right=14, top=5, bottom=5),
            shadow=sombra_suave(12, 3, 0.08),
            content=ft.Row(
                spacing=8,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Stack(
                        width=32,
                        height=32,
                        controls=[
                            self.icono_pill_bg,
                            ft.Container(right=0, top=0, content=self.dot_estado),
                        ],
                    ),
                    self.lbl_pill,
                ],
            ),
        )

        self.ic_reset = ft.Icon(ft.Icons.REFRESH_ROUNDED, size=18, color=PALETA_FLET["text_dark"])
        self.btn_reset = ft.Container(
            width=36,
            height=36,
            border_radius=ft.BorderRadius.all(18),
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            alignment=ft.Alignment.CENTER,
            tooltip="Ver menú del AI agent",
            ink=True,
            on_click=lambda _e: self.page.run_task(self._volver_menu_bot_async),
            content=self.ic_reset,
        )
        self.ic_cerrar = ft.Icon(ft.Icons.CLOSE_ROUNDED, size=18, color=PALETA_FLET["text_dark"])
        self.btn_cerrar = ft.Container(
            width=36,
            height=36,
            border_radius=ft.BorderRadius.all(18),
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            alignment=ft.Alignment.CENTER,
            tooltip="Minimizar chat (conserva historial)",
            ink=True,
            on_click=lambda _e: self.ocultar(),
            content=self.ic_cerrar,
        )

        topbar = ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[self.btn_reset, self.pill_central, self.btn_cerrar],
            ),
        )

        self.lista_mensajes = ft.ListView(
            expand=True,
            spacing=10,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            auto_scroll=False,
        )

        self.txt_input = ft.TextField(
            expand=True,
            border=ft.InputBorder.NONE,
            hint_text="Escribe tu mensaje o selecciona una opción...",
            text_size=13,
            color=PALETA_FLET["text_dark"],
            on_submit=lambda _e: self.page.run_task(self._procesar_envio_async),
        )
        self.btn_enviar = ft.Container(
            height=36,
            padding=ft.Padding.symmetric(horizontal=14),
            border_radius=ft.BorderRadius.all(14),
            bgcolor=PALETA_FLET["ocean"],
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=lambda _e: self.page.run_task(self._procesar_envio_async),
            content=ft.Row(
                spacing=5,
                tight=True,
                controls=[
                    ft.Icon(ft.Icons.SEND_ROUNDED, size=15, color="#FFFFFF"),
                    ft.Text("Enviar", size=12, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                ],
            ),
        )

        self.barra_input = ft.Container(
            bgcolor=PALETA_FLET["surface"],
            border=ft.Border.all(1, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(18),
            padding=ft.Padding.only(left=14, right=8, top=4, bottom=4),
            margin=ft.Margin.only(left=12, right=12, bottom=12, top=4),
            shadow=sombra_suave(10, 2, 0.06),
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
                controls=[self.txt_input, self.btn_enviar],
            ),
        )

        self.tarjeta = ft.Container(
            width=410,
            height=560,
            bgcolor=PALETA_FLET["canvas"],
            border=ft.Border.all(1.5, PALETA_FLET["border"]),
            border_radius=ft.BorderRadius.all(24),
            shadow=sombra_suave(24, 10, 0.24),
            visible=False,
            opacity=0.0,
            scale=0.92,
            animate_opacity=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
            animate_scale=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[topbar, self.lista_mensajes, self.barra_input],
            ),
        )

    def aplicar_tema_en_vivo(self) -> None:
        self.tarjeta.bgcolor = PALETA_FLET["canvas"]
        self.tarjeta.border = ft.Border.all(1.5, PALETA_FLET["border"])
        self.pill_central.bgcolor = PALETA_FLET["surface"]
        self.pill_central.border = ft.Border.all(1, PALETA_FLET["border"])
        self.lbl_pill.color = PALETA_FLET["text_dark"]
        self.btn_reset.bgcolor = PALETA_FLET["surface"]
        self.btn_reset.border = ft.Border.all(1, PALETA_FLET["border"])
        self.ic_reset.color = PALETA_FLET["text_dark"]
        self.btn_cerrar.bgcolor = PALETA_FLET["surface"]
        self.btn_cerrar.border = ft.Border.all(1, PALETA_FLET["border"])
        self.ic_cerrar.color = PALETA_FLET["text_dark"]
        self.barra_input.bgcolor = PALETA_FLET["surface"]
        self.barra_input.border = ft.Border.all(1, PALETA_FLET["border"])
        self.txt_input.color = PALETA_FLET["text_dark"]
        if not self.btn_enviar.disabled:
            self.btn_enviar.bgcolor = PALETA_FLET["ocean"]

    def _actualizar_tarjeta(self) -> None:
        try:
            self.tarjeta.update()
        except Exception:
            self.page.update()

    async def _bajar_scroll(self) -> None:
        self._actualizar_tarjeta()
        if self._visible:
            try:
                await self.lista_mensajes.scroll_to(offset=-1, duration=140)
            except Exception:
                pass

    def mostrar(self, ticket_directo: Optional[Ticket] = None) -> None:
        self._visible = True
        self.tarjeta.visible = True
        self.tarjeta.opacity = 1.0
        self.tarjeta.scale = 1.0
        self._actualizar_tarjeta()

        if ticket_directo is not None:
            mismo = (
                self.estado_bot == "CHAT_TECNICO"
                and self._ticket_id_vista == str(ticket_directo.id)
            )
            if mismo:
                self.actualizar_estado_ticket_en_vivo(ticket_directo)
                self.page.run_task(self._cargar_mensajes_servidor_async)
            else:
                self.page.run_task(self._activar_chat_ticket_async, ticket_directo, False)
        elif not self._inicializado:
            self._inicializado = True
            self.page.run_task(self._restaurar_o_iniciar_async)
        elif self.estado_bot == "CHAT_TECNICO" and self.ticket_activo is not None:
            self.page.run_task(self._cargar_mensajes_servidor_async)

    def ocultar(self) -> None:
        self._visible = False
        self.tarjeta.opacity = 0.0
        self.tarjeta.scale = 0.92
        self.tarjeta.visible = False
        self._actualizar_tarjeta()

    def alternar(self) -> None:
        if self._visible:
            self.ocultar()
        else:
            self.mostrar(None)

    def _configurar_input(self, habilitado: bool, hint: str = "") -> None:
        self.txt_input.disabled = not habilitado
        if hint:
            self.txt_input.hint_text = hint
        if not habilitado:
            self.txt_input.value = ""
            self.btn_enviar.bgcolor = "#94A3B8"
            self.btn_enviar.disabled = True
        else:
            self.btn_enviar.bgcolor = PALETA_FLET["ocean"]
            self.btn_enviar.disabled = False

    def _quitar_chips(self) -> None:
        if self._chips_ctrl and self._chips_ctrl in self.lista_mensajes.controls:
            self.lista_mensajes.controls.remove(self._chips_ctrl)
        self._chips_ctrl = None

    def _mostrar_escribiendo(self) -> None:
        self._quitar_escribiendo()
        self._typing_ctrl = ft.Row(
            spacing=8,
            controls=[
                ft.Container(
                    width=32,
                    height=32,
                    border_radius=ft.BorderRadius.all(16),
                    bgcolor=PALETA_FLET["ai_blue"],
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(ft.Icons.SMART_TOY_ROUNDED, size=18, color="#FFFFFF"),
                ),
                ft.Container(
                    bgcolor=PALETA_FLET["ai_blue"],
                    border_radius=ft.BorderRadius.all(16),
                    padding=ft.Padding.symmetric(horizontal=16, vertical=9),
                    content=ft.Text("•  •  •", size=14, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                ),
            ],
        )
        self.lista_mensajes.controls.append(self._typing_ctrl)
        self._actualizar_tarjeta()

    def _quitar_escribiendo(self) -> None:
        if self._typing_ctrl and self._typing_ctrl in self.lista_mensajes.controls:
            self.lista_mensajes.controls.remove(self._typing_ctrl)
        self._typing_ctrl = None

    async def _spawnear_opciones_async(self, opciones: List[Dict[str, Any]]) -> None:
        self._quitar_chips()
        mi_gen = self._gen_anim
        col = ft.Column(spacing=6)
        cont = ft.Container(padding=ft.Padding.only(left=40, right=6, top=4, bottom=4), content=col)
        self._chips_ctrl = cont
        self.lista_mensajes.controls.append(cont)
        await self._bajar_scroll()

        for op in opciones:
            await asyncio.sleep(0.08)
            if mi_gen != self._gen_anim or self._chips_ctrl is not cont:
                return
            destacado = op.get("destacado", False)
            exito = op.get("exito", False)
            bg = PALETA_FLET["ocean"] if destacado else (PALETA_FLET["mint"] if exito else PALETA_FLET["surface"])
            fg = "#FFFFFF" if (destacado or exito) else PALETA_FLET["text_dark"]
            borde = None if (destacado or exito) else ft.Border.all(1, PALETA_FLET["border"])

            chip = ft.Container(
                bgcolor=bg,
                border=borde,
                border_radius=ft.BorderRadius.all(14),
                padding=ft.Padding.symmetric(horizontal=14, vertical=9),
                shadow=sombra_suave(8, 2, 0.06),
                ink=True,
                on_click=op["on_click"],
                content=ft.Row(
                    spacing=8,
                    controls=[
                        ft.Icon(op.get("icono", ft.Icons.ARROW_FORWARD_IOS_ROUNDED), size=15, color=fg),
                        ft.Text(op["texto"], size=12, weight=ft.FontWeight.W_600, color=fg, expand=True),
                    ],
                ),
            )
            col.controls.append(chip)
            await self._bajar_scroll()

    async def _guardar_msg_bot_async(self, autor: str, rol: str, texto: str) -> None:
        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "ENVIAR_MENSAJE_CHAT",
            {
                "ticket_id": self.bot_session_id,
                "autor_nombre": autor,
                "autor_rol": rol,
                "mensaje": texto,
            },
        )
        msg_d = resp.get("chat_msg")
        if isinstance(msg_d, dict) and msg_d.get("id"):
            mid = str(msg_d["id"])
            self._ids_bot.add(mid)
            self._ids_renderizados.add(mid)

    async def _restaurar_o_iniciar_async(self) -> None:
        tickets_usr = self.obtener_tickets_usuario()
        activos = [t for t in tickets_usr if t.estado in ("Abierto", "Asignado", "En Proceso")]
        if activos:
            t_rec = activos[0]
            resp = await asyncio.to_thread(
                self.cliente_tcp.enviar_comando_sincrono,
                "LISTAR_MENSAJES_CHAT",
                {"ticket_id": t_rec.id},
            )
            if resp.get("ok") and resp.get("mensajes"):
                await self._activar_chat_ticket_async(t_rec, False)
                return

        resp_bot = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "LISTAR_MENSAJES_CHAT",
            {"ticket_id": self.bot_session_id},
        )
        msgs_bot = [MensajeChatTicket.from_dict(d) for d in resp_bot.get("mensajes", [])]
        if msgs_bot:
            self._ticket_id_vista = self.bot_session_id
            for m in msgs_bot:
                self._ids_bot.add(m.id)
                self._ids_renderizados.add(m.id)
                es_mio = m.autor_rol == "Usuario solicitante"
                hora = m.fecha.split(" ")[-1][:5] if " " in m.fecha else ""
                self.lista_mensajes.controls.append(
                    construir_burbuja_chat_flet(m.mensaje, m.autor_nombre, m.autor_rol, es_mio, hora)
                )
            await self._bajar_scroll()
            await self._spawnear_menu_principal_chips_async()
        else:
            await self._mostrar_menu_principal_async(saludo_inicial=True)

    async def _volver_menu_bot_async(self) -> None:
        self._gen_anim += 1
        self._sondeo_activo = False
        self.ticket_activo = None
        self._ticket_id_vista = self.bot_session_id
        self._ids_bot.clear()
        self.lbl_pill.value = "AI agent"
        self.icono_pill_bg.bgcolor = PALETA_FLET["ai_blue"]
        self.dot_estado.bgcolor = PALETA_FLET["success"]
        self._configurar_input(True, "Escribe tu mensaje o selecciona una opción...")
        await self._mostrar_menu_principal_async(saludo_inicial=False)

    async def _spawnear_menu_principal_chips_async(self) -> None:
        iconos_cat = {
            "1": ft.Icons.WIFI_ROUNDED,
            "2": ft.Icons.PRINT_ROUNDED,
            "3": ft.Icons.APPS_ROUNDED,
            "4": ft.Icons.LOCK_PERSON_ROUNDED,
            "5": ft.Icons.DNS_ROUNDED,
        }
        opciones = [
            {
                "texto": f"{cat['numero']}.  {cat['titulo']}",
                "icono": iconos_cat.get(cat["numero"], ft.Icons.HELP_OUTLINE_ROUNDED),
                "on_click": lambda _e, c=cat: self.page.run_task(self._elegir_categoria_async, c),
            }
            for cat in ARBOL_CHATBOT_CLARO
        ]
        opciones.append(
            {
                "texto": "Chatear directamente con el Técnico",
                "icono": ft.Icons.SUPPORT_AGENT_ROUNDED,
                "destacado": True,
                "on_click": lambda _e: self.page.run_task(self._conectar_directo_tecnico_async),
            }
        )
        await self._spawnear_opciones_async(opciones)

    async def _mostrar_menu_principal_async(self, saludo_inicial: bool = True) -> None:
        self._gen_anim += 1
        mi_gen = self._gen_anim
        self._quitar_chips()
        self.estado_bot = "MENU_PRINCIPAL"
        self.categoria_sel = None
        self.subopcion_sel = None

        nombre = self.usuario_actual.nombre_completo.split("(")[0].strip().split(" ")[0]
        texto = (
            f"Hola {nombre}, soy tu asistente de soporte TI. ¿En qué puedo ayudarte hoy?"
            if saludo_inicial
            else "¿En qué otra categoría necesitas ayuda hoy?"
        )

        self._mostrar_escribiendo()
        await asyncio.sleep(0.42)
        if mi_gen != self._gen_anim:
            return
        self._quitar_escribiendo()
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(texto, "AI agent", "Bot", es_propio=False)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async("AI agent", "Bot", texto)
        await self._spawnear_menu_principal_chips_async()

    async def _elegir_categoria_async(self, cat: Dict[str, Any]) -> None:
        self._gen_anim += 1
        mi_gen = self._gen_anim
        self._quitar_chips()
        self.estado_bot = "SUBMENU"
        self.categoria_sel = cat

        msg_u = f"Necesito ayuda con {cat['titulo'].lower()}."
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_u, self.usuario_actual.nombre_completo, "Usuario solicitante", True)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_u)

        self._mostrar_escribiendo()
        await asyncio.sleep(0.42)
        if mi_gen != self._gen_anim:
            return
        self._quitar_escribiendo()

        msg_b = f"¡Por supuesto! Selecciona el caso que mejor describe lo que ocurre con {cat['titulo'].lower()}:"
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_b, "AI agent", "Bot", False)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async("AI agent", "Bot", msg_b)

        opciones = [
            {
                "texto": f"{s['numero']}.  {s['asunto']}",
                "icono": ft.Icons.BUILD_CIRCLE_OUTLINED,
                "on_click": lambda _e, sub=s: self.page.run_task(self._elegir_subopcion_async, sub),
            }
            for s in cat.get("subopciones", [])
        ]
        opciones.append(
            {
                "texto": "Ver otras categorías",
                "icono": ft.Icons.ARROW_BACK_ROUNDED,
                "on_click": lambda _e: self.page.run_task(self._mostrar_menu_principal_async, False),
            }
        )
        await self._spawnear_opciones_async(opciones)

    async def _elegir_subopcion_async(self, sub: Dict[str, Any]) -> None:
        self._gen_anim += 1
        mi_gen = self._gen_anim
        self._quitar_chips()
        self.estado_bot = "EVALUACION"
        self.subopcion_sel = sub

        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(sub["asunto"], self.usuario_actual.nombre_completo, "Usuario solicitante", True)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async(self.usuario_actual.nombre_completo, "Usuario solicitante", sub["asunto"])

        self._mostrar_escribiendo()
        await asyncio.sleep(0.46)
        if mi_gen != self._gen_anim:
            return
        self._quitar_escribiendo()

        msg_b = f"{sub['respuesta_bot']}\n\n¿Esto solucionó tu inconveniente?"
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_b, "AI agent", "Bot", False)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async("AI agent", "Bot", msg_b)

        await self._spawnear_opciones_async(
            [
                {
                    "texto": "Sí, ya quedó solucionado",
                    "icono": ft.Icons.CHECK_CIRCLE_ROUNDED,
                    "exito": True,
                    "on_click": lambda _e: self.page.run_task(self._confirmar_resuelto_async),
                },
                {
                    "texto": "No se resolvió — Chatear con el Técnico",
                    "icono": ft.Icons.SUPPORT_AGENT_ROUNDED,
                    "destacado": True,
                    "on_click": lambda _e: self.page.run_task(self._escalar_y_crear_ticket_async, None),
                },
                {
                    "texto": "Consultar otro tema",
                    "icono": ft.Icons.REFRESH_ROUNDED,
                    "on_click": lambda _e: self.page.run_task(self._mostrar_menu_principal_async, False),
                },
            ]
        )

    async def _confirmar_resuelto_async(self) -> None:
        self._gen_anim += 1
        self._quitar_chips()
        msg_u = "Sí, ya quedó solucionado. ¡Gracias!"
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_u, self.usuario_actual.nombre_completo, "Usuario solicitante", True)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_u)

        self._mostrar_escribiendo()
        await asyncio.sleep(0.38)
        self._quitar_escribiendo()
        msg_b = "¡Excelente! Me alegra haberlo resuelto al instante. Aquí estaré si necesitas algo más."
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_b, "AI agent", "Bot", False)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async("AI agent", "Bot", msg_b)

        await self._spawnear_opciones_async(
            [
                {
                    "texto": "Hacer otra consulta",
                    "icono": ft.Icons.REFRESH_ROUNDED,
                    "on_click": lambda _e: self.page.run_task(self._mostrar_menu_principal_async, False),
                }
            ]
        )

    def _obtener_ticket_activo_disponible(self) -> Optional[Ticket]:
        if self.ticket_activo and self.ticket_activo.estado in ("Abierto", "Asignado", "En Proceso"):
            return self.ticket_activo
        for t in self.obtener_tickets_usuario():
            if t.estado in ("Abierto", "Asignado", "En Proceso"):
                return t
        return None

    async def _conectar_directo_tecnico_async(self) -> None:
        t_act = self._obtener_ticket_activo_disponible()
        if t_act is not None:
            await self._activar_chat_ticket_async(t_act, conservar_burbujas=True)
        else:
            await self._escalar_y_crear_ticket_async(None)

    def _resolver_activo_id(self, tipo_pref: str) -> str:
        activos = self.obtener_activos()
        if not activos:
            return "1"
        for a in activos:
            if a.tipo.lower() == tipo_pref.lower():
                return a.id
        return activos[0].id

    async def _escalar_y_crear_ticket_async(self, mensaje_directo: Optional[str]) -> None:
        self._gen_anim += 1
        self._quitar_chips()

        cat = self.categoria_sel or ARBOL_CHATBOT_CLARO[0]
        sub = self.subopcion_sel or cat["subopciones"][0]

        if mensaje_directo:
            msg_u = mensaje_directo
            titulo = mensaje_directo[:110]
            desc = f"[Mensaje directo desde Chat TI]\n{mensaje_directo}"
        else:
            msg_u = "No se resolvió. Necesito hablar directamente con el técnico."
            titulo = sub.get("asunto", f"Soporte en {cat['categoria']}")
            desc = (
                f"[Escalado desde AI Agent]\nCategoría: {cat['titulo']}\n"
                f"Caso: {titulo}\nEl solicitante aplicó los pasos del bot y pidió chat en vivo."
            )

        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_u, self.usuario_actual.nombre_completo, "Usuario solicitante", True)
        )
        await self._bajar_scroll()
        await self._guardar_msg_bot_async(self.usuario_actual.nombre_completo, "Usuario solicitante", msg_u)
        self._mostrar_escribiendo()

        activo_id = self._resolver_activo_id(cat.get("tipo_activo_preferido", "Estación de Trabajo"))
        urg = cat.get("urgencia", "Media")
        imp = "Alto" if urg == "Alta" else "Medio"

        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "CREAR_TICKET",
            {
                "titulo": titulo,
                "descripcion": desc,
                "categoria": cat.get("categoria", "Software"),
                "activo_id": activo_id,
                "solicitante_id": self.usuario_actual.id,
                "solicitante_nombre": self.usuario_actual.nombre_completo,
                "impacto": imp,
                "urgencia": urg,
                "bot_session_id": self.bot_session_id,
            },
        )
        self._quitar_escribiendo()
        if not resp.get("ok") or not resp.get("ticket"):
            self.lista_mensajes.controls.append(
                construir_burbuja_chat_flet(
                    f"No se pudo conectar con el servidor: {resp.get('mensaje', 'Error de red')}",
                    "AI agent",
                    "Bot",
                    False,
                )
            )
            await self._bajar_scroll()
            return

        ticket_creado = Ticket.from_dict(resp["ticket"])
        self.on_ticket_creado()
        tec_nom = (ticket_creado.tecnico_nombre or "Juan David Piracón Guauque").split("(")[0].strip()

        msg_handoff = (
            f"Ticket {ticket_creado.codigo} creado y conectado en vivo con {tec_nom}. "
            f"Puedes escribirle directamente aquí abajo."
        )
        r_msg = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "ENVIAR_MENSAJE_CHAT",
            {
                "ticket_id": ticket_creado.id,
                "autor_nombre": "AI agent",
                "autor_rol": "Bot",
                "mensaje": msg_handoff,
            },
        )
        m_d = r_msg.get("chat_msg")
        if isinstance(m_d, dict) and m_d.get("id"):
            self._ids_renderizados.add(str(m_d["id"]))
        self.lista_mensajes.controls.append(
            construir_burbuja_chat_flet(msg_handoff, "AI agent", "Bot", False)
        )
        await self._bajar_scroll()

        await self._activar_chat_ticket_async(ticket_creado, conservar_burbujas=True)

    async def _activar_chat_ticket_async(self, ticket: Ticket, conservar_burbujas: bool = False) -> None:
        self._gen_anim += 1
        self._quitar_chips()
        mismo = self._ticket_id_vista == str(ticket.id) and self.estado_bot == "CHAT_TECNICO"

        self.estado_bot = "CHAT_TECNICO"
        self.ticket_activo = ticket
        self._ticket_id_vista = str(ticket.id)

        if not conservar_burbujas and not mismo:
            self._ids_renderizados.clear()
            self.lista_mensajes.controls.clear()
        else:
            self._ids_renderizados.update(self._ids_bot)

        self._ultimo_estado_ui = None
        self.actualizar_estado_ticket_en_vivo(ticket)
        await self._cargar_mensajes_servidor_async()

        if not self._sondeo_activo:
            self._sondeo_activo = True
            self.page.run_task(self._bucle_sondeo_chat_async)
        await self._bajar_scroll()

    def actualizar_estado_ticket_en_vivo(self, ticket_actualizado: Ticket) -> None:
        if (
            self.estado_bot != "CHAT_TECNICO"
            or not self.ticket_activo
            or str(self.ticket_activo.id) != str(ticket_actualizado.id)
        ):
            return
        self.ticket_activo = ticket_actualizado
        clave = f"{ticket_actualizado.id}:{ticket_actualizado.estado}"
        if self._ultimo_estado_ui == clave:
            return
        self._ultimo_estado_ui = clave

        es_activo = ticket_actualizado.estado in ("Abierto", "Asignado", "En Proceso")
        if es_activo:
            self.lbl_pill.value = f"Técnico · {ticket_actualizado.codigo}"
            self.icono_pill_bg.bgcolor = PALETA_FLET["ocean"]
            self.dot_estado.bgcolor = PALETA_FLET["success"]
            self._configurar_input(True, f"Escribe al técnico sobre {ticket_actualizado.codigo}...")
            self._quitar_chips()
        else:
            self.lbl_pill.value = f"{ticket_actualizado.codigo} · {ticket_actualizado.estado}"
            self.icono_pill_bg.bgcolor = "#64748B"
            self.dot_estado.bgcolor = "#94A3B8"
            self._configurar_input(False, f"Ticket {ticket_actualizado.estado.lower()} (Historial en Firebase)")
            self.page.run_task(
                self._spawnear_opciones_async,
                [
                    {
                        "texto": "Iniciar nueva consulta con AI agent",
                        "icono": ft.Icons.AUTO_AWESOME_ROUNDED,
                        "destacado": True,
                        "on_click": lambda _e: self.page.run_task(self._volver_menu_bot_async),
                    }
                ],
            )
        self._actualizar_tarjeta()

    async def _bucle_sondeo_chat_async(self) -> None:
        try:
            while self._sondeo_activo and self.estado_bot == "CHAT_TECNICO" and self.ticket_activo is not None:
                await asyncio.sleep(1.5)
                if not self._sondeo_activo or self.estado_bot != "CHAT_TECNICO" or self.ticket_activo is None:
                    break
                if self._visible:
                    await self._cargar_mensajes_servidor_async()
        finally:
            self._sondeo_activo = False

    async def _cargar_mensajes_servidor_async(self) -> None:
        if not self.ticket_activo or self._enviando:
            return
        tid = str(self.ticket_activo.id)
        resp = await asyncio.to_thread(
            self.cliente_tcp.enviar_comando_sincrono,
            "LISTAR_MENSAJES_CHAT",
            {"ticket_id": tid},
        )
        if not resp.get("ok") or not self.ticket_activo or str(self.ticket_activo.id) != tid:
            return

        hubo = False
        for d in resp.get("mensajes", []):
            m = MensajeChatTicket.from_dict(d)
            mid = str(m.id)
            if mid in self._ids_renderizados:
                continue
            self._ids_renderizados.add(mid)
            hora = m.fecha.split(" ")[-1][:5] if " " in m.fecha else ""
            es_mio = m.autor_rol == "Usuario solicitante"
            self.lista_mensajes.controls.append(
                construir_burbuja_chat_flet(m.mensaje, m.autor_nombre, m.autor_rol, es_mio, hora)
            )
            hubo = True

        if hubo:
            await self._bajar_scroll()

    async def _procesar_envio_async(self) -> None:
        texto = (self.txt_input.value or "").strip()
        if not texto:
            return
        self.txt_input.value = ""
        self._actualizar_tarjeta()

        if self.estado_bot == "CHAT_TECNICO" and self.ticket_activo is not None:
            if self.ticket_activo.estado in ("Resuelto", "Cerrado"):
                self.actualizar_estado_ticket_en_vivo(self.ticket_activo)
                return
            await self._enviar_en_ticket_async(self.ticket_activo, texto)
            return

        if self.estado_bot == "MENU_PRINCIPAL":
            for cat in ARBOL_CHATBOT_CLARO:
                if texto == cat["numero"]:
                    await self._elegir_categoria_async(cat)
                    return
        elif self.estado_bot == "SUBMENU" and self.categoria_sel:
            if texto == "0":
                await self._mostrar_menu_principal_async(False)
                return
            for s in self.categoria_sel.get("subopciones", []):
                if texto == s["numero"]:
                    await self._elegir_subopcion_async(s)
                    return
        elif self.estado_bot == "EVALUACION":
            if texto == "1":
                await self._confirmar_resuelto_async()
                return
            if texto == "2":
                await self._escalar_y_crear_ticket_async(None)
                return

        # Cualquier mensaje directo escrito por el trabajador se envía directamente al Técnico
        t_act = self._obtener_ticket_activo_disponible()
        if t_act is not None:
            await self._activar_chat_ticket_async(t_act, conservar_burbujas=True)
            await self._enviar_en_ticket_async(t_act, texto)
        else:
            await self._escalar_y_crear_ticket_async(texto)

    async def _enviar_en_ticket_async(self, ticket: Ticket, texto: str) -> None:
        tid = str(ticket.id)
        self._enviando = True
        try:
            resp = await asyncio.to_thread(
                self.cliente_tcp.enviar_comando_sincrono,
                "ENVIAR_MENSAJE_CHAT",
                {
                    "ticket_id": tid,
                    "autor_nombre": self.usuario_actual.nombre_completo,
                    "autor_rol": "Usuario solicitante",
                    "mensaje": texto,
                },
            )
            msg_d = resp.get("chat_msg")
            if resp.get("ok") and isinstance(msg_d, dict) and msg_d.get("id"):
                mid = str(msg_d["id"])
                if mid not in self._ids_renderizados:
                    self._ids_renderizados.add(mid)
                    hora = str(msg_d.get("fecha", "")).split(" ")[-1][:5]
                    self.lista_mensajes.controls.append(
                        construir_burbuja_chat_flet(
                            msg_d.get("mensaje", texto),
                            self.usuario_actual.nombre_completo,
                            "Usuario solicitante",
                            True,
                            hora,
                        )
                    )
                    await self._bajar_scroll()
        finally:
            self._enviando = False
        await self._cargar_mensajes_servidor_async()
