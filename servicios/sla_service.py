"""
Capa de Lógica de Negocio - Servicio de Cálculo Automático de SLA y Prioridades (CU-07)
Implementa las reglas de negocio RN-01 a RN-05 y flujos FA-01, FA-02 del documento.
"""

from datetime import datetime
from typing import List, Dict, Optional
from modelos.entidades import Ticket, ReglaSLA
from repositorios.repositorios import SLARepository, TicketRepository


class SLAService:
    """
    Motor de cálculo de prioridades y evaluación en tiempo real de SLA.
    """
    NIVELES_PRIORIDAD = ["Baja", "Media", "Alta", "Crítica"]

    MATRIZ_IMPACTO_URGENCIA = {
        ("Alto", "Alta"): "Crítica",
        ("Alto", "Media"): "Alta",
        ("Alto", "Baja"): "Media",
        ("Medio", "Alta"): "Alta",
        ("Medio", "Media"): "Media",
        ("Medio", "Baja"): "Baja",
        ("Bajo", "Alta"): "Media",
        ("Bajo", "Media"): "Baja",
        ("Bajo", "Baja"): "Baja",
    }

    COLORES_ESTADO_SLA = {
        "A tiempo": "#22c55e",      # Verde esmeralda
        "Por vencer": "#f59e0b",    # Ámbar / Naranja alerta
        "Vencido": "#ef4444",       # Rojo crítico (RN-02)
        "Cumplido": "#10b981",      # Verde cerrado a tiempo
        "Incumplido": "#dc2626",    # Rojo cerrado fuera de SLA
    }

    def __init__(self, sla_repo: SLARepository, ticket_repo: TicketRepository):
        self.sla_repo = sla_repo
        self.ticket_repo = ticket_repo

    def calcular_prioridad_inicial(self, impacto: str, urgencia: str, criticidad_activo: str) -> str:
        """
        Paso 3 de CU-07 y Flujo Alternativo FA-02:
        Determina la prioridad a partir del impacto y la urgencia, y si el activo
        afectado tiene criticidad 'Alta', sube un nivel sin superar 'Crítica'.
        """
        prioridad_base = self.MATRIZ_IMPACTO_URGENCIA.get((impacto, urgencia), "Media")
        if criticidad_activo == "Alta":
            idx = self.NIVELES_PRIORIDAD.index(prioridad_base)
            idx_nuevo = min(idx + 1, len(self.NIVELES_PRIORIDAD) - 1)
            return self.NIVELES_PRIORIDAD[idx_nuevo]
        return prioridad_base

    def evaluar_ticket(self, ticket: Ticket, fecha_evaluacion: Optional[datetime] = None) -> Ticket:
        """
        Evalúa el tiempo transcurrido frente a la matriz de configuración de SLA
        y actualiza el estado de SLA ('A tiempo', 'Por vencer' o 'Vencido') y su color.
        """
        ahora = fecha_evaluacion or datetime.now()
        try:
            fecha_creacion = datetime.strptime(ticket.fecha_creacion, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            fecha_creacion = ahora

        # FE-02: Fecha de creación inválida (posterior a la actual)
        if fecha_creacion > ahora:
            fecha_creacion = ahora

        # Si el ticket ya fue resuelto o cerrado, medimos hasta su cierre/actualización
        fin_medicion = ahora
        if ticket.estado in ("Resuelto", "Cerrado") and ticket.fecha_cierre:
            try:
                fin_medicion = datetime.strptime(ticket.fecha_cierre, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                fin_medicion = ahora

        regla: Optional[ReglaSLA] = self.sla_repo.obtener_regla(ticket.prioridad)
        horas_limite = regla.horas_limite if regla and regla.horas_limite > 0 else 8.0
        umbral_alerta = regla.umbral_por_vencer if regla else 0.80

        segundos_transcurridos = max(0.0, (fin_medicion - fecha_creacion).total_seconds())
        horas_transcurridas = round(segundos_transcurridos / 3600.0, 2)
        porcentaje = round((horas_transcurridas / horas_limite) * 100.0, 1)

        if ticket.estado in ("Resuelto", "Cerrado"):
            if horas_transcurridas <= horas_limite:
                estado_sla = "A tiempo"
            else:
                estado_sla = "Vencido"
        else:
            if horas_transcurridas > horas_limite:
                estado_sla = "Vencido"
            elif (horas_transcurridas / horas_limite) >= umbral_alerta:
                estado_sla = "Por vencer"
            else:
                estado_sla = "A tiempo"

        ticket.horas_transcurridas = horas_transcurridas
        ticket.horas_limite_sla = horas_limite
        ticket.porcentaje_sla = porcentaje
        ticket.estado_sla = estado_sla
        ticket.color_sla = self.COLORES_ESTADO_SLA.get(estado_sla, "#22c55e")
        return ticket

    def recalcular_todos_los_tickets(self, persistir: bool = False) -> List[Ticket]:
        """
        FA-01 de CU-07: Recalcula el estado de SLA de todos los tickets registrados.
        Invocado tanto al consultar la tabla como por el hilo Daemon en segundo plano.
        """
        tickets = self.ticket_repo.listar_todos()
        actualizados = []
        for t in tickets:
            estado_previo = t.estado_sla
            self.evaluar_ticket(t)
            if persistir and t.estado_sla != estado_previo:
                self.ticket_repo.actualizar(t)
            actualizados.append(t)
        return actualizados

    def obtener_matriz_sla(self) -> List[ReglaSLA]:
        return self.sla_repo.listar_matriz()

    def actualizar_regla_matriz(self, prioridad: str, horas_limite: float, umbral: float = 0.80) -> ReglaSLA:
        actual = self.sla_repo.obtener_regla(prioridad)
        color = actual.color_hex if actual else "#3b82f6"
        regla = ReglaSLA(
            prioridad=prioridad,
            horas_limite=max(0.5, float(horas_limite)),
            umbral_por_vencer=min(0.95, max(0.50, float(umbral))),
            color_hex=color,
        )
        return self.sla_repo.guardar_regla(regla)
