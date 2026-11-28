"""
Capa de Datos (Patrón Repository) - ServiceDesk Express
Aísla el acceso a Firebase Cloud Firestore tras interfaces de colección limpias.
"""

from typing import List, Optional
from modelos.entidades import (
    Usuario,
    ActivoTecnologico,
    Ticket,
    HistorialTicket,
    ReglaSLA,
    EntradaBitacora,
    ReporteTextoPlano,
)
from repositorios.conexion_firestore import GestorFirestore


class UsuarioRepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "usuarios"

    def listar_todos(self) -> List[Usuario]:
        docs = self.db.listar_coleccion(self.coleccion)
        usuarios = [Usuario.from_dict(d) for d in docs]
        return sorted(usuarios, key=lambda u: int(u.id) if u.id.isdigit() else 999)

    def buscar_por_username(self, username: str) -> Optional[Usuario]:
        username_clean = username.strip().lower()
        alias_tecnico = {
            "tecnico",
            "tecnico1",
            "juandavidpiraconguauque",
            "juan david piracón guauque",
            "juan david piracon guauque",
        }
        if username_clean in alias_tecnico:
            username_clean = "tecnico"
        for u in self.listar_todos():
            if u.username.lower() == username_clean or (username_clean == "tecnico" and u.id == "2"):
                return u
        return None

    def buscar_por_id(self, user_id: str) -> Optional[Usuario]:
        doc = self.db.obtener_documento(self.coleccion, str(user_id))
        return Usuario.from_dict(doc) if doc else None

    def guardar(self, usuario: Usuario) -> Usuario:
        if not usuario.id:
            num, _ = self.db.siguiente_consecutivo("usuarios", "USR")
            usuario.id = str(num)
        self.db.guardar_documento(self.coleccion, usuario.id, usuario.to_dict())
        return usuario


class ActivoRepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "activos"

    def listar_todos(self, solo_activos: bool = False) -> List[ActivoTecnologico]:
        docs = self.db.listar_coleccion(self.coleccion)
        activos = [ActivoTecnologico.from_dict(d) for d in docs]
        if solo_activos:
            activos = [a for a in activos if a.activo]
        return sorted(activos, key=lambda a: a.codigo_inventario)

    def buscar_por_id(self, activo_id: str) -> Optional[ActivoTecnologico]:
        doc = self.db.obtener_documento(self.coleccion, str(activo_id))
        return ActivoTecnologico.from_dict(doc) if doc else None

    def guardar(self, activo: ActivoTecnologico) -> ActivoTecnologico:
        if not activo.id:
            num, codigo = self.db.siguiente_consecutivo("activos", "ACT")
            activo.id = str(num)
            if not activo.codigo_inventario:
                activo.codigo_inventario = codigo
        self.db.guardar_documento(self.coleccion, activo.id, activo.to_dict())
        return activo


class SLARepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "sla_matriz"

    def listar_matriz(self) -> List[ReglaSLA]:
        docs = self.db.listar_coleccion(self.coleccion)
        orden = {"Crítica": 1, "Alta": 2, "Media": 3, "Baja": 4}
        reglas = [ReglaSLA.from_dict(d) for d in docs]
        return sorted(reglas, key=lambda r: orden.get(r.prioridad, 99))

    def obtener_regla(self, prioridad: str) -> Optional[ReglaSLA]:
        doc = self.db.obtener_documento(self.coleccion, prioridad)
        return ReglaSLA.from_dict(doc) if doc else None

    def guardar_regla(self, regla: ReglaSLA) -> ReglaSLA:
        datos = regla.to_dict()
        datos["id"] = regla.prioridad
        self.db.guardar_documento(self.coleccion, regla.prioridad, datos)
        return regla


class TicketRepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "tickets"

    def listar_todos(self) -> List[Ticket]:
        docs = self.db.listar_coleccion(self.coleccion)
        tickets = [Ticket.from_dict(d) for d in docs]
        return sorted(tickets, key=lambda t: t.codigo, reverse=True)

    def buscar_por_id(self, ticket_id: str) -> Optional[Ticket]:
        doc = self.db.obtener_documento(self.coleccion, str(ticket_id))
        return Ticket.from_dict(doc) if doc else None

    def buscar_por_codigo(self, codigo: str) -> Optional[Ticket]:
        codigo_up = codigo.strip().upper()
        for t in self.listar_todos():
            if t.codigo.upper() == codigo_up:
                return t
        return None

    def crear_nuevo(self, ticket: Ticket) -> Ticket:
        num, codigo = self.db.siguiente_consecutivo("tickets", "TCK")
        ticket.id = str(num)
        ticket.codigo = codigo
        self.db.guardar_documento(self.coleccion, ticket.id, ticket.to_dict())
        return ticket

    def actualizar(self, ticket: Ticket) -> Ticket:
        self.db.guardar_documento(self.coleccion, ticket.id, ticket.to_dict())
        return ticket


class HistorialRepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "historial_tickets"

    def registrar_cambio(self, historial: HistorialTicket) -> HistorialTicket:
        num, _ = self.db.siguiente_consecutivo("historial", "HIS")
        historial.id = str(num)
        self.db.guardar_documento(self.coleccion, historial.id, historial.to_dict())
        return historial

    def listar_por_ticket(self, ticket_id: str) -> List[HistorialTicket]:
        docs = self.db.listar_coleccion(self.coleccion)
        items = [HistorialTicket.from_dict(d) for d in docs if str(d.get("ticket_id")) == str(ticket_id)]
        return sorted(items, key=lambda h: h.fecha, reverse=True)


class BitacoraRepository:
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "bitacora"

    def registrar(self, entrada: EntradaBitacora) -> EntradaBitacora:
        num, _ = self.db.siguiente_consecutivo("bitacora", "BIT")
        entrada.id = str(num)
        self.db.guardar_documento(self.coleccion, entrada.id, entrada.to_dict())
        return entrada

    def listar_recientes(self, limite: int = 100) -> List[EntradaBitacora]:
        docs = self.db.listar_coleccion(self.coleccion)
        entradas = [EntradaBitacora.from_dict(d) for d in docs]
        entradas.sort(key=lambda e: int(e.id) if e.id.isdigit() else 0, reverse=True)
        return entradas[:limite]


class ReporteTextoRepository:
    """
    Repositorio especializado para guardar y consultar los reportes de incidentes
    EXCLUSIVAMENTE como TEXTO PLANO en Firestore (sin almacenar archivos binarios).
    """
    def __init__(self, db: GestorFirestore):
        self.db = db
        self.coleccion = "reportes_texto"

    def guardar_reporte_texto(self, reporte: ReporteTextoPlano) -> ReporteTextoPlano:
        if not reporte.id:
            num, codigo = self.db.siguiente_consecutivo("reportes", "REP")
            reporte.id = str(num)
            reporte.codigo_reporte = codigo
        self.db.guardar_documento(self.coleccion, reporte.id, reporte.to_dict())
        return reporte

    def listar_todos(self) -> List[ReporteTextoPlano]:
        docs = self.db.listar_coleccion(self.coleccion)
        reportes = [ReporteTextoPlano.from_dict(d) for d in docs]
        return sorted(reportes, key=lambda r: r.codigo_reporte, reverse=True)

    def buscar_por_id(self, reporte_id: str) -> Optional[ReporteTextoPlano]:
        doc = self.db.obtener_documento(self.coleccion, str(reporte_id))
        return ReporteTextoPlano.from_dict(doc) if doc else None
