"""
Sistema de Diseño Minimalista Tipo Web Dashboard (Modo Claro Exclusivo)
Inspirado en interfaces SaaS limpias (Rideway UI):
- Fondo general gris-azulado muy claro (#F5F7FB)
- Superficies y tarjetas en blanco puro (#FFFFFF) con bordes suaves (#E6EAF0)
- Azul primario vibrante (#0062FF)
- Tipografía limpia Segoe UI, sin emojis y con amplio espacio en blanco.
"""

import tkinter as tk
from tkinter import ttk
import customtkinter as ctk

# Forzar exclusivamente Modo Claro en toda la aplicación
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")

PALETA = {
    "bg_app": "#F5F7FB",
    "bg_sidebar": "#FFFFFF",
    "bg_topbar": "#FFFFFF",
    "bg_brand": "#0062FF",
    "bg_tarjeta": "#FFFFFF",
    "bg_tarjeta_suave": "#F8FAFC",
    "bg_nav_activo": "#EBF3FF",
    "bg_input": "#F8FAFC",
    "borde_suave": "#E6EAF0",
    "borde_input": "#CBD5E1",
    "texto_oscuro": "#1E293B",
    "texto_medio": "#64748B",
    "texto_claro": "#94A3B8",
    "azul_primario": "#0062FF",
    "azul_hover": "#0051D5",
    "verde_exito": "#10B981",
    "verde_hover": "#059669",
    "ambar_alerta": "#F59E0B",
    "rosa_alerta": "#F43F5E",
    "rosa_hover": "#E11D48",
    # Compatibilidad con referencias previas
    "bg_principal": "#F5F7FB",
    "bg_tarjeta_alt": "#F8FAFC",
    "borde_tarjeta": "#E6EAF0",
    "texto_primario": "#1E293B",
    "texto_secundario": "#64748B",
    "acento_primario": "#0062FF",
    "acento_hover": "#0051D5",
}


class AvatarMinimalistaCanvas(tk.Canvas):
    """
    Dibuja un avatar circular limpio estilo web con las iniciales del usuario
    y el indicador circular azul/verde de estado en línea.
    """

    def __init__(self, master, iniciales: str = "JD", diametro: int = 76, bg_parent: str = "#FFFFFF"):
        super().__init__(
            master,
            width=diametro + 8,
            height=diametro + 8,
            bg=bg_parent,
            highlightthickness=0,
            bd=0,
        )
        self.iniciales = iniciales[:2].upper()
        self.diametro = diametro
        self._dibujar()

    def _dibujar(self) -> None:
        self.delete("all")
        d = self.diametro
        # Sombra exterior suave
        self.create_oval(3, 3, d + 5, d + 5, fill="#EBF3FF", outline="")
        # Círculo principal
        self.create_oval(6, 6, d + 2, d + 2, fill="#F1F5F9", outline="#E2E8F0", width=1.5)
        # Iniciales centradas
        self.create_text(
            (d // 2) + 4,
            (d // 2) + 4,
            text=self.iniciales,
            fill="#0062FF",
            font=("Segoe UI", 20, "bold"),
        )
        # Punto de estado online abajo a la derecha (como en la imagen de referencia)
        r_dot = 7
        cx, cy = d - 6, d - 6
        self.create_oval(cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot, fill="#FFFFFF", outline="")
        self.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#0062FF", outline="")


class TarjetaKPIMinimalista(ctk.CTkFrame):
    """
    Tarjeta métrica minimalista inspirada exactamente en las 4 tarjetas blancas
    del dashboard de referencia (Título centrado arriba, número grande al centro,
    indicador de estado abajo en color).
    """

    def __init__(
        self,
        master,
        titulo: str,
        valor_inicial: str,
        subtitulo: str,
        color_acento: str = "#0062FF",
    ):
        super().__init__(
            master,
            corner_radius=10,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        self.color_acento = color_acento

        self.lbl_titulo = ctk.CTkLabel(
            self,
            text=titulo,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#475569",
        )
        self.lbl_titulo.pack(pady=(18, 6), padx=14)

        self.lbl_valor = ctk.CTkLabel(
            self,
            text=valor_inicial,
            font=ctk.CTkFont(family="Segoe UI", size=32),
            text_color="#1E293B",
        )
        self.lbl_valor.pack(pady=(0, 6), padx=14)

        self.lbl_sub = ctk.CTkLabel(
            self,
            text=subtitulo,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=color_acento,
        )
        self.lbl_sub.pack(pady=(0, 18), padx=14)

    def actualizar(self, valor: str, subtitulo: str | None = None) -> None:
        self.lbl_valor.configure(text=valor)
        if subtitulo is not None:
            self.lbl_sub.configure(text=subtitulo)


# Alias de compatibilidad
TarjetaKPIGrafica = TarjetaKPIMinimalista


class EncabezadoSeccionMinimalista(ctk.CTkFrame):
    """
    Encabezado limpio estilo página web con cuadrado azul a la izquierda,
    título principal, subtítulo gris y etiqueta de estado a la derecha.
    """

    def __init__(
        self,
        master,
        titulo: str,
        subtitulo: str,
        etiqueta_derecha: str = "",
        **kwargs,
    ):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(1, weight=1)

        # Ícono cuadrado azul minimalista (como el cuadro azul de "Live Alerts" en la imagen)
        badge_azul = ctk.CTkFrame(
            self,
            width=44,
            height=44,
            corner_radius=10,
            fg_color="#0062FF",
        )
        badge_azul.grid(row=0, column=0, rowspan=2, padx=(4, 14), pady=4)
        badge_azul.grid_propagate(False)

        ctk.CTkLabel(
            badge_azul,
            text="SD",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#FFFFFF",
        ).place(relx=0.5, rely=0.5, anchor="center")

        self.lbl_titulo = ctk.CTkLabel(
            self,
            text=titulo,
            font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
            text_color="#1E293B",
            anchor="w",
        )
        self.lbl_titulo.grid(row=0, column=1, sticky="sw", pady=(4, 0))

        self.lbl_subtitulo = ctk.CTkLabel(
            self,
            text=subtitulo,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#64748B",
            anchor="w",
        )
        self.lbl_subtitulo.grid(row=1, column=1, sticky="nw", pady=(0, 4))

        self.pill_estado = ctk.CTkFrame(
            self,
            corner_radius=8,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        self.pill_estado.grid(row=0, column=2, rowspan=2, padx=4, pady=6, sticky="e")

        self.lbl_derecha = ctk.CTkLabel(
            self.pill_estado,
            text=etiqueta_derecha or "En línea",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#0062FF",
        )
        self.lbl_derecha.pack(padx=14, pady=7)

    def actualizar_textos(
        self,
        titulo: str | None = None,
        subtitulo: str | None = None,
        etiqueta_derecha: str | None = None,
    ) -> None:
        if titulo is not None:
            self.lbl_titulo.configure(text=titulo)
        if subtitulo is not None:
            self.lbl_subtitulo.configure(text=subtitulo)
        if etiqueta_derecha is not None:
            self.lbl_derecha.configure(text=etiqueta_derecha)


# Alias de compatibilidad
BannerGradienteCanvas = EncabezadoSeccionMinimalista


def aplicar_estilo_treeview(_modo_oscuro: bool = False) -> None:
    """
    Estiliza `ttk.Treeview` exclusivamente en modo claro minimalista tipo web.
    """
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "ServiceDesk.Treeview",
        background="#FFFFFF",
        foreground="#1E293B",
        fieldbackground="#FFFFFF",
        rowheight=36,
        borderwidth=0,
        font=("Segoe UI", 10),
    )
    style.configure(
        "ServiceDesk.Treeview.Heading",
        background="#F8FAFC",
        foreground="#64748B",
        relief="flat",
        font=("Segoe UI", 9, "bold"),
        padding=(12, 9),
    )
    style.map(
        "ServiceDesk.Treeview",
        background=[("selected", "#EBF3FF")],
        foreground=[("selected", "#0062FF")],
    )
