"""
Pantalla de Acceso Minimalista Modo Claro — ServiceDesk Express
Existe un único Técnico de Soporte que recibe automáticamente todas las solicitudes.
"""

from typing import Callable, Optional
import customtkinter as ctk
from modelos.entidades import Usuario
from servicios.servicios_negocio import AuthService
from presentacion.tema import PALETA


class LoginView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        auth_service: AuthService,
        estado_firestore: str,
        estado_tcp: str,
        ip_lan_servidor: str,
        on_login_success: Callable[[Usuario], None],
        on_abrir_cliente_remoto: Optional[Callable[[], None]] = None,
    ):
        super().__init__(master, fg_color=PALETA["bg_app"])
        self.auth_service = auth_service
        self.on_login_success = on_login_success
        self.on_abrir_cliente_remoto = on_abrir_cliente_remoto

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        topbar = ctk.CTkFrame(
            self,
            height=60,
            corner_radius=0,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        topbar.grid(row=0, column=0, sticky="ew")

        brand_box = ctk.CTkFrame(topbar, width=240, height=60, corner_radius=0, fg_color="#0062FF")
        brand_box.pack(side="left")
        brand_box.pack_propagate(False)

        ctk.CTkLabel(
            brand_box,
            text="ServiceDesk",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left", padx=(24, 8), pady=14)

        pill_v = ctk.CTkFrame(brand_box, corner_radius=6, fg_color="#3385FF")
        pill_v.pack(side="left", pady=18)
        ctk.CTkLabel(
            pill_v,
            text="v 1.0",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#FFFFFF",
        ).pack(padx=7, pady=1)

        ctk.CTkLabel(
            topbar,
            text=f"Servidor activo en red local: {ip_lan_servidor}:7002",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#64748B",
        ).pack(side="right", padx=28)

        card = ctk.CTkFrame(
            self,
            width=420,
            corner_radius=12,
            fg_color="#FFFFFF",
            border_width=1,
            border_color="#E6EAF0",
        )
        card.grid(row=1, column=0, padx=24, pady=24)

        ctk.CTkLabel(
            card,
            text="Acceso de Técnico de Soporte",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color="#1E293B",
        ).pack(padx=36, pady=(34, 4))

        ctk.CTkLabel(
            card,
            text="Gestión centralizada de solicitudes e incidentes TI",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#64748B",
            justify="center",
        ).pack(padx=36, pady=(0, 24))

        ctk.CTkLabel(
            card,
            text="USUARIO",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#64748B",
            anchor="w",
        ).pack(fill="x", padx=36, pady=(2, 4))

        self.entry_user = ctk.CTkEntry(
            card,
            height=40,
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_user.pack(fill="x", padx=36, pady=(0, 14))
        self.entry_user.insert(0, "tecnico")

        ctk.CTkLabel(
            card,
            text="CONTRASEÑA",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#64748B",
            anchor="w",
        ).pack(fill="x", padx=36, pady=(0, 4))

        self.entry_pass = ctk.CTkEntry(
            card,
            height=40,
            show="•",
            corner_radius=8,
            fg_color="#F8FAFC",
            border_color="#CBD5E1",
            text_color="#1E293B",
        )
        self.entry_pass.pack(fill="x", padx=36, pady=(0, 12))
        self.entry_pass.insert(0, "tecnico123")
        self.entry_pass.bind("<Return>", lambda _e: self._intentar_login())

        self.lbl_mensaje = ctk.CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#F43F5E",
            wraplength=350,
        )
        self.lbl_mensaje.pack(padx=36, pady=(0, 6))

        ctk.CTkButton(
            card,
            text="Ingresar al Dashboard",
            height=42,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#0062FF",
            hover_color="#0051D5",
            text_color="#FFFFFF",
            command=self._intentar_login,
        ).pack(fill="x", padx=36, pady=(4, 12))

        if self.on_abrir_cliente_remoto:
            ctk.CTkButton(
                card,
                text="Abrir Ventana de Solicitante (Trabajador)",
                height=36,
                corner_radius=8,
                fg_color="#FFFFFF",
                hover_color="#F1F5F9",
                border_width=1,
                border_color="#CBD5E1",
                text_color="#0062FF",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                command=self.on_abrir_cliente_remoto,
            ).pack(fill="x", padx=36, pady=(0, 32))

    def _intentar_login(self) -> None:
        uname = self.entry_user.get().strip()
        pwd = self.entry_pass.get().strip()
        ok, msg, usuario = self.auth_service.autenticar(uname, pwd)
        if not ok or not usuario:
            self.lbl_mensaje.configure(text=msg, text_color="#F43F5E")
            return

        if usuario.rol == "Usuario solicitante":
            self.lbl_mensaje.configure(
                text="Las cuentas de trabajador/solicitante ingresan en la Ventana de Solicitante.",
                text_color="#F59E0B",
            )
            return

        self.lbl_mensaje.configure(text=msg, text_color="#10B981")
        self.on_login_success(usuario)
