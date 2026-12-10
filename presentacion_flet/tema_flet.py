"""
Sistema de Diseño Flet — ServiceDesk Express (Estilo Minimalista Shopify / Tipi Inbox)
- Colores planos, limpios y de alto contraste, con acento Azul (#2563EB / #1D4ED8).
- Soporte de Modo Claro y Modo Oscuro guardado por sesión de usuario.
"""

import json
import os
from typing import Callable, Dict, Optional
import flet as ft

_RUTA_PREFS_TEMA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "repositorios",
    ".preferencias_tema_usuarios.json",
)

PALETA_CLARA: Dict[str, str] = {
    "modo": "claro",
    # Estructura tipo Shopify / Tipi
    "topbar_bg": "#1A1A1A",
    "topbar_input": "#303030",
    "topbar_text": "#F1F1F1",
    "sidebar_bg": "#EBEBEB",
    "sidebar_active_bg": "#FFFFFF",
    "sidebar_text": "#303030",
    "sidebar_muted": "#616161",

    # Superficies y bordes planos
    "canvas": "#F6F6F7",
    "surface": "#FFFFFF",
    "surface_soft": "#F9FAFB",
    "card_item_bg": "#FFFFFF",
    "input_bg": "#FFFFFF",
    "row_hover": "#F1F5F9",
    "msg_staff_bg": "#F1F2F4",
    "border": "#E1E3E5",

    # Acentos azules planos y login
    "login_bg": "#1E3A8A",
    "login_card": "#25469E",
    "login_btn": "#172E6E",
    "ocean": "#2563EB",
    "ocean_dark": "#1D4ED8",
    "ocean_soft": "#EFF6FF",
    "mint": "#0284C7",
    "mint_hover": "#0369A1",
    "mint_light": "#E0F2FE",
    "mint_soft": "#F0F9FF",

    # Alias de compatibilidad
    "navy": "#111827",
    "royal": "#2563EB",
    "purple": "#2563EB",
    "magenta": "#0284C7",
    "cream": "#F9FAFB",
    "silver": "#E1E3E5",
    "frame_aqua": "#F6F6F7",
    "mint_bg": "#F6F6F7",
    "rail_bg": "#EBEBEB",
    "banner_bg": "#1E3A8A",
    "glass_canvas": "#F6F6F7",
    "glass_card": "#FFFFFF",
    "glass_card_soft": "#F9FAFB",
    "glass_dark": "#1A1A1A",
    "glass_border": "#E1E3E5",
    "glass_border_silver": "#E1E3E5",

    # Tipografía
    "text_dark": "#1F2937",
    "text_muted": "#6B7280",
    "text_light": "#9CA3AF",
    "on_primary": "#FFFFFF",

    # Estados
    "pink_badge": "#2563EB",
    "danger": "#DC2626",
    "danger_soft": "#FEF2F2",
    "amber": "#D97706",
    "amber_soft": "#FFFBEB",
    "success": "#059669",
    "success_soft": "#ECFDF5",
    "ai_blue": "#2563EB",
    "ai_indigo": "#1D4ED8",
    "coral": "#0284C7",
}

PALETA_OSCURA: Dict[str, str] = {
    "modo": "oscuro",
    # Estructura tipo Shopify / Tipi en Modo Oscuro
    "topbar_bg": "#090D16",
    "topbar_input": "#1E293B",
    "topbar_text": "#F8FAFC",
    "sidebar_bg": "#111827",
    "sidebar_active_bg": "#1E293B",
    "sidebar_text": "#F3F4F6",
    "sidebar_muted": "#9CA3AF",

    # Superficies y bordes planos
    "canvas": "#0B0F19",
    "surface": "#161F30",
    "surface_soft": "#1E293B",
    "card_item_bg": "#161F30",
    "input_bg": "#0F172A",
    "row_hover": "#1E293B",
    "msg_staff_bg": "#1E293B",
    "border": "#263248",

    # Acentos azules planos y login
    "login_bg": "#0B132B",
    "login_card": "#162244",
    "login_btn": "#2563EB",
    "ocean": "#3B82F6",
    "ocean_dark": "#2563EB",
    "ocean_soft": "#1E3A8A",
    "mint": "#0284C7",
    "mint_hover": "#0369A1",
    "mint_light": "#BAE6FD",
    "mint_soft": "#172554",

    # Alias de compatibilidad
    "navy": "#F8FAFC",
    "royal": "#3B82F6",
    "purple": "#3B82F6",
    "magenta": "#0284C7",
    "cream": "#1E293B",
    "silver": "#263248",
    "frame_aqua": "#0B0F19",
    "mint_bg": "#0B0F19",
    "rail_bg": "#111827",
    "banner_bg": "#161F30",
    "glass_canvas": "#0B0F19",
    "glass_card": "#161F30",
    "glass_card_soft": "#1E293B",
    "glass_dark": "#090D16",
    "glass_border": "#263248",
    "glass_border_silver": "#263248",

    # Tipografía
    "text_dark": "#F3F4F6",
    "text_muted": "#9CA3AF",
    "text_light": "#6B7280",
    "on_primary": "#FFFFFF",

    # Estados
    "pink_badge": "#3B82F6",
    "danger": "#EF4444",
    "danger_soft": "#450A0A",
    "amber": "#F59E0B",
    "amber_soft": "#451A03",
    "success": "#10B981",
    "success_soft": "#064E3B",
    "ai_blue": "#2563EB",
    "ai_indigo": "#3B82F6",
    "coral": "#0284C7",
}

PALETA_FLET: Dict[str, str] = dict(PALETA_CLARA)


def _normalizar_clave_usuario(usuario_key: Optional[str]) -> str:
    k = (usuario_key or "default").strip().lower()
    if k in ("admin", "1"):
        return "admin"
    if k in ("tecnico", "juandavidpiraconguauque", "2"):
        return "tecnico"
    if k in ("empleado1", "4"):
        return "empleado1"
    if k in ("empleado2", "5"):
        return "empleado2"
    return k or "default"


def obtener_tema_usuario(usuario_key: Optional[str]) -> str:
    clave = _normalizar_clave_usuario(usuario_key)
    try:
        if os.path.exists(_RUTA_PREFS_TEMA):
            with open(_RUTA_PREFS_TEMA, "r", encoding="utf-8") as f:
                datos = json.load(f)
                modo = datos.get(clave, "claro")
                if modo in ("claro", "oscuro"):
                    return modo
    except Exception:
        pass
    return "claro"


def guardar_tema_usuario(usuario_key: Optional[str], modo: str) -> None:
    clave = _normalizar_clave_usuario(usuario_key)
    modo_limpio = "oscuro" if modo == "oscuro" else "claro"
    datos: Dict[str, str] = {}
    try:
        if os.path.exists(_RUTA_PREFS_TEMA):
            with open(_RUTA_PREFS_TEMA, "r", encoding="utf-8") as f:
                leido = json.load(f)
                if isinstance(leido, dict):
                    datos.update(leido)
    except Exception:
        pass
    datos[clave] = modo_limpio
    try:
        os.makedirs(os.path.dirname(_RUTA_PREFS_TEMA), exist_ok=True)
        with open(_RUTA_PREFS_TEMA, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def aplicar_tema_paleta(modo: str, page: Optional[ft.Page] = None) -> str:
    modo_limpio = "oscuro" if modo == "oscuro" else "claro"
    fuente = PALETA_OSCURA if modo_limpio == "oscuro" else PALETA_CLARA
    PALETA_FLET.clear()
    PALETA_FLET.update(fuente)
    if page is not None:
        page.theme_mode = ft.ThemeMode.DARK if modo_limpio == "oscuro" else ft.ThemeMode.LIGHT
        page.bgcolor = PALETA_FLET["canvas"]
    return modo_limpio


def es_modo_oscuro() -> bool:
    return PALETA_FLET.get("modo") == "oscuro"


def sombra_suave(blur: int = 8, offset_y: int = 2, opacidad: float = 0.04) -> ft.BoxShadow:
    op = opacidad * (2.0 if es_modo_oscuro() else 1.0)
    return ft.BoxShadow(
        spread_radius=0,
        blur_radius=blur,
        color=ft.Colors.with_opacity(min(op, 0.25), "#000000"),
        offset=ft.Offset(0, offset_y),
    )


def crear_tarjeta_con_badge_superior(
    badge_texto: str,
    icono: ft.IconData,
    etiqueta_inferior: str = "",
    valor_secundario: str = "",
    color_badge: Optional[str] = None,
    color_icono: Optional[str] = None,
    on_click: Optional[Callable] = None,
    ancho: Optional[int] = None,
    alto: int = 110,
    titulo: Optional[str] = None,
    subtitulo: str = "",
    extra_ctrl: Optional[ft.Control] = None,
    height: Optional[int] = None,
) -> ft.Container:
    """Tarjeta métrica minimalista con borde fino de 1px."""
    etiqueta = titulo if titulo is not None else etiqueta_inferior
    sub = subtitulo or valor_secundario
    altura_final = height if height is not None else alto
    fg_icono = color_icono or PALETA_FLET["ocean"]

    lbl_badge = ft.Text(
        badge_texto,
        size=20,
        weight=ft.FontWeight.BOLD,
        color=PALETA_FLET["text_dark"],
        no_wrap=True,
    )
    lbl_sub = ft.Text(
        sub,
        size=11,
        color=PALETA_FLET["text_muted"],
        no_wrap=True,
    )

    valor_principal = extra_ctrl if extra_ctrl is not None else lbl_badge

    tarjeta = ft.Container(
        width=ancho,
        height=altura_final,
        bgcolor=PALETA_FLET["surface"],
        border=ft.Border.all(1, PALETA_FLET["border"]),
        border_radius=ft.BorderRadius.all(10),
        padding=ft.Padding.symmetric(horizontal=16, vertical=12),
        ink=on_click is not None,
        on_click=on_click,
        content=ft.Column(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            spacing=4,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            (etiqueta or badge_texto),
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=PALETA_FLET["text_muted"],
                        ),
                        ft.Icon(icono, size=18, color=fg_icono),
                    ],
                ),
                valor_principal,
                *([] if not sub else [lbl_sub]),
            ],
        ),
    )
    tarjeta.data = {"lbl_badge": lbl_badge, "lbl_sub": lbl_sub}
    return tarjeta


def crear_boton_pildora(
    texto: str,
    icono: Optional[ft.IconData],
    bgcolor: str,
    on_click: Callable,
    color_texto: str = "#FFFFFF",
    ancho: Optional[int] = None,
    alto: int = 36,
    width: Optional[int] = None,
    height: Optional[int] = None,
    borde_color: Optional[str] = None,
) -> ft.Container:
    """Botón limpio y compacto estilo Shopify/Tipi."""
    w = width if width is not None else ancho
    h = height if height is not None else alto
    ctrls = []
    if icono is not None:
        ctrls.append(ft.Icon(icono, size=16, color=color_texto))
    ctrls.append(
        ft.Text(
            texto,
            size=12,
            weight=ft.FontWeight.W_600,
            color=color_texto,
            no_wrap=True,
        )
    )
    return ft.Container(
        width=w,
        height=h,
        bgcolor=bgcolor,
        border=ft.Border.all(1, borde_color) if borde_color else None,
        border_radius=ft.BorderRadius.all(8),
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        ink=True,
        on_click=on_click,
        content=ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
            tight=True,
            controls=ctrls,
        ),
    )


def crear_boton_neutro(
    texto: str,
    icono: Optional[ft.IconData],
    on_click: Callable,
    alto: int = 34,
) -> ft.Container:
    """Botón secundario con borde gris fino tipo '[ Reply ] [ Assign ▾ ] [ Status ▾ ]'."""
    return crear_boton_pildora(
        texto=texto,
        icono=icono,
        bgcolor=PALETA_FLET["surface"],
        color_texto=PALETA_FLET["text_dark"],
        borde_color=PALETA_FLET["border"],
        on_click=on_click,
        alto=alto,
    )


def crear_badge_estado(texto: str) -> ft.Container:
    oscuro = es_modo_oscuro()
    if oscuro:
        colores = {
            "Abierto": ("#1E3A8A", "#93C5FD"),
            "Asignado": ("#1E3A8A", "#93C5FD"),
            "En Proceso": ("#451A03", "#FCD34D"),
            "Resuelto": ("#064E3B", "#6EE7B7"),
            "Cerrado": ("#1E293B", "#94A3B8"),
            "A tiempo": ("#064E3B", "#6EE7B7"),
            "En Tiempo": ("#064E3B", "#6EE7B7"),
            "Por vencer": ("#451A03", "#FCD34D"),
            "Vencido": ("#450A0A", "#FCA5A5"),
            "Crítica": ("#450A0A", "#FCA5A5"),
            "Alta": ("#451A03", "#FCD34D"),
            "Media": ("#1E3A8A", "#93C5FD"),
            "Baja": ("#064E3B", "#6EE7B7"),
        }
        bg, fg = colores.get(texto, ("#1E293B", "#94A3B8"))
    else:
        colores = {
            "Abierto": ("#EFF6FF", "#1D4ED8"),
            "Asignado": ("#EFF6FF", "#1D4ED8"),
            "En Proceso": ("#FEF3C7", "#B45309"),
            "Resuelto": ("#ECFDF5", "#047857"),
            "Cerrado": ("#F1F5F9", "#475569"),
            "A tiempo": ("#ECFDF5", "#047857"),
            "En Tiempo": ("#ECFDF5", "#047857"),
            "Por vencer": ("#FEF3C7", "#B45309"),
            "Vencido": ("#FEF2F2", "#B91C1C"),
            "Crítica": ("#FEF2F2", "#B91C1C"),
            "Alta": ("#FEF3C7", "#B45309"),
            "Media": ("#EFF6FF", "#1D4ED8"),
            "Baja": ("#ECFDF5", "#047857"),
        }
        bg, fg = colores.get(texto, ("#F1F5F9", "#475569"))

    return ft.Container(
        bgcolor=bg,
        border_radius=ft.BorderRadius.all(6),
        padding=ft.Padding.symmetric(horizontal=8, vertical=2),
        content=ft.Text(texto, size=11, weight=ft.FontWeight.W_600, color=fg),
    )


def obtener_iniciales(nombre: str) -> str:
    partes = [p for p in (nombre or "").split() if p and not p.startswith("(")]
    if len(partes) >= 2:
        return (partes[0][0] + partes[1][0]).upper()
    return ((nombre or "SD")[:2]).upper()
