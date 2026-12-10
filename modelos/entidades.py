"""
Capa de Modelos (Entidades del Dominio) - ServiceDesk Express
Representa las estructuras de datos principales que viajan entre capas,
el servidor TCP multihilo y Firebase Cloud Firestore.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class Usuario:
    id: str
    username: str
    nombre_completo: str
    email: str
    rol: str  # "Administrador", "Técnico de soporte", "Usuario solicitante"
    password_hash: str
    salt: str
    password_visible: str = ""
    activo: bool = True
    fecha_creacion: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Usuario":
        return cls(
            id=str(data.get("id", "")),
            username=data.get("username", ""),
            nombre_completo=data.get("nombre_completo", ""),
            email=data.get("email", ""),
            rol=data.get("rol", "Usuario solicitante"),
            password_hash=data.get("password_hash", ""),
            salt=data.get("salt", ""),
            password_visible=str(data.get("password_visible", "")),
            activo=bool(data.get("activo", True)),
            fecha_creacion=data.get("fecha_creacion", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )


@dataclass
class ActivoTecnologico:
    id: str
    codigo_inventario: str  # Ej: ACT-001
    nombre: str
    tipo: str  # Servidor, Red, Estación de Trabajo, Base de Datos, Impresora, Software
    ubicacion: str
    criticidad: str  # "Alta", "Media", "Baja"
    activo: bool = True
    fecha_registro: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ActivoTecnologico":
        return cls(
            id=str(data.get("id", "")),
            codigo_inventario=data.get("codigo_inventario", ""),
            nombre=data.get("nombre", ""),
            tipo=data.get("tipo", "Estación de Trabajo"),
            ubicacion=data.get("ubicacion", "Sede Principal"),
            criticidad=data.get("criticidad", "Media"),
            activo=bool(data.get("activo", True)),
            fecha_registro=data.get("fecha_registro", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )


@dataclass
class ReglaSLA:
    prioridad: str  # "Crítica", "Alta", "Media", "Baja"
    horas_limite: float
    umbral_por_vencer: float = 0.80  # 80% del tiempo consumido pasa a "Por vencer"
    color_hex: str = "#22c55e"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReglaSLA":
        return cls(
            prioridad=data.get("prioridad", "Media"),
            horas_limite=float(data.get("horas_limite", 8.0)),
            umbral_por_vencer=float(data.get("umbral_por_vencer", 0.80)),
            color_hex=data.get("color_hex", "#3b82f6"),
        )


@dataclass
class Ticket:
    id: str
    codigo: str  # Formato único TCK-0001
    titulo: str
    descripcion: str
    categoria: str  # Hardware, Software, Redes, Accesos y Cuentas, Servidores
    impacto: str  # "Alto", "Medio", "Bajo"
    urgencia: str  # "Alta", "Media", "Baja"
    prioridad: str  # "Crítica", "Alta", "Media", "Baja"
    estado: str  # "Abierto", "Asignado", "En Proceso", "Resuelto", "Cerrado"
    activo_id: str
    activo_nombre: str
    activo_criticidad: str
    solicitante_id: str
    solicitante_nombre: str
    tecnico_id: Optional[str] = None
    tecnico_nombre: Optional[str] = "Sin asignar"
    notas_solucion: str = ""
    fecha_creacion: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    fecha_actualizacion: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    fecha_cierre: Optional[str] = None
    # Campos calculados por el Motor de SLA (CU-07)
    estado_sla: str = "A tiempo"  # "A tiempo", "Por vencer", "Vencido", "Cumplido", "Incumplido"
    horas_transcurridas: float = 0.0
    horas_limite_sla: float = 8.0
    porcentaje_sla: float = 0.0
    color_sla: str = "#22c55e"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Ticket":
        return cls(
            id=str(data.get("id", "")),
            codigo=data.get("codigo", "TCK-0000"),
            titulo=data.get("titulo", ""),
            descripcion=data.get("descripcion", ""),
            categoria=data.get("categoria", "Software"),
            impacto=data.get("impacto", "Medio"),
            urgencia=data.get("urgencia", "Media"),
            prioridad=data.get("prioridad", "Media"),
            estado=data.get("estado", "Abierto"),
            activo_id=str(data.get("activo_id", "")),
            activo_nombre=data.get("activo_nombre", ""),
            activo_criticidad=data.get("activo_criticidad", "Media"),
            solicitante_id=str(data.get("solicitante_id", "")),
            solicitante_nombre=data.get("solicitante_nombre", ""),
            tecnico_id=data.get("tecnico_id"),
            tecnico_nombre=data.get("tecnico_nombre", "Sin asignar") or "Sin asignar",
            notas_solucion=data.get("notas_solucion", ""),
            fecha_creacion=data.get("fecha_creacion", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            fecha_actualizacion=data.get("fecha_actualizacion", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            fecha_cierre=data.get("fecha_cierre"),
            estado_sla=data.get("estado_sla", "A tiempo"),
            horas_transcurridas=float(data.get("horas_transcurridas", 0.0)),
            horas_limite_sla=float(data.get("horas_limite_sla", 8.0)),
            porcentaje_sla=float(data.get("porcentaje_sla", 0.0)),
            color_sla=data.get("color_sla", "#22c55e"),
        )


@dataclass
class HistorialTicket:
    id: str
    ticket_id: str
    ticket_codigo: str
    estado_anterior: str
    estado_nuevo: str
    usuario_responsable: str
    comentario: str
    fecha: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HistorialTicket":
        return cls(
            id=str(data.get("id", "")),
            ticket_id=str(data.get("ticket_id", "")),
            ticket_codigo=data.get("ticket_codigo", ""),
            estado_anterior=data.get("estado_anterior", ""),
            estado_nuevo=data.get("estado_nuevo", ""),
            usuario_responsable=data.get("usuario_responsable", ""),
            comentario=data.get("comentario", ""),
            fecha=data.get("fecha", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )


@dataclass
class EntradaBitacora:
    id: str
    usuario: str
    rol: str
    modulo: str
    accion: str
    detalle: str
    hilo_origen: str = "MainThread"
    fecha: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EntradaBitacora":
        return cls(
            id=str(data.get("id", "")),
            usuario=data.get("usuario", "Sistema"),
            rol=data.get("rol", "Sistema"),
            modulo=data.get("modulo", "General"),
            accion=data.get("accion", ""),
            detalle=data.get("detalle", ""),
            hilo_origen=data.get("hilo_origen", "MainThread"),
            fecha=data.get("fecha", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )


@dataclass
class ReporteTextoPlano:
    """
    Representa un informe técnico almacenado EXCLUSIVAMENTE como TEXTO PLANO
    dentro de Firebase Cloud Firestore (cero archivos binarios en la base de datos).
    Cuando el usuario solicita descargarlo, este contenido_texto_plano se
    parsea y transforma en un archivo PDF con diseño ejecutivo usando ReportLab.
    """
    id: str
    codigo_reporte: str  # Ej: REP-0001
    titulo: str
    fecha_inicio: str
    fecha_fin: str
    filtro_estado: str
    filtro_tecnico: str
    autor_nombre: str
    total_tickets: int
    contenido_texto_plano: str  # El reporte completo en texto plano estructurado
    fecha_generacion: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReporteTextoPlano":
        return cls(
            id=str(data.get("id", "")),
            codigo_reporte=data.get("codigo_reporte", "REP-0000"),
            titulo=data.get("titulo", "Informe Técnico de Incidentes"),
            fecha_inicio=data.get("fecha_inicio", ""),
            fecha_fin=data.get("fecha_fin", ""),
            filtro_estado=data.get("filtro_estado", "Todos"),
            filtro_tecnico=data.get("filtro_tecnico", "Todos"),
            autor_nombre=data.get("autor_nombre", "Administrador"),
            total_tickets=int(data.get("total_tickets", 0)),
            contenido_texto_plano=data.get("contenido_texto_plano", ""),
            fecha_generacion=data.get("fecha_generacion", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )


@dataclass
class MensajeChatTicket:
    """
    Mensaje individual dentro de una conversación de soporte entre el Chatbot,
    el Usuario Solicitante y el Técnico de Soporte asociada a un Ticket.
    """
    id: str
    ticket_id: str
    ticket_codigo: str
    autor_nombre: str
    autor_rol: str  # "Bot", "Usuario solicitante", "Técnico de soporte"
    mensaje: str
    fecha: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MensajeChatTicket":
        return cls(
            id=str(data.get("id", "")),
            ticket_id=str(data.get("ticket_id", "")),
            ticket_codigo=data.get("ticket_codigo", ""),
            autor_nombre=data.get("autor_nombre", "Usuario"),
            autor_rol=data.get("autor_rol", "Usuario solicitante"),
            mensaje=data.get("mensaje", ""),
            fecha=data.get("fecha", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
