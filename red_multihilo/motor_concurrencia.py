"""
Módulo de Concurrencia y Multihilo - ServiceDesk Express
Implementa de forma práctica y demostrable todos los temas del corte de
Programación en Red y Multihilo:
1. El objeto Thread: ciclo de vida, hilos daemon (daemon=True) y memoria compartida.
2. Tareas I/O-bound vs. CPU-bound y el GIL.
3. Comunicación entre hilos: colas (queue.Queue) y patrón Productor-Consumidor.
4. Sincronización I: Condiciones de carrera, Lock (Mutex) y prevención de deadlocks.
5. Sincronización II: Semaphore, Event, Condition, Barrier y ThreadPoolExecutor.
"""

import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from modelos.entidades import Ticket, EntradaBitacora
from repositorios.repositorios import (
    BitacoraRepository,
    ActivoRepository,
    UsuarioRepository,
)
from servicios.sla_service import SLAService
from servicios.servicios_negocio import TicketService


class CoordinadorMultihilo:
    """
    Orquestador central de hilos, colas y primitivas de sincronización.
    """

    def __init__(
        self,
        sla_service: SLAService,
        ticket_service: TicketService,
        activo_repo: ActivoRepository,
        usuario_repo: UsuarioRepository,
        bitacora_repo: BitacoraRepository,
    ):
        self.sla_service = sla_service
        self.ticket_service = ticket_service
        self.activo_repo = activo_repo
        self.usuario_repo = usuario_repo
        self.bitacora_repo = bitacora_repo

        # =====================================================================
        # 1. COLAS (queue.Queue) - PATRÓN PRODUCTOR-CONSUMIDOR
        # =====================================================================
        self.cola_bitacora: "queue.Queue[EntradaBitacora]" = queue.Queue(maxsize=250)
        self.cola_eventos_gui: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=500)

        # =====================================================================
        # 2. SINCRONIZACIÓN I: LOCK (MUTEX) Y MEMORIA COMPARTIDA
        # =====================================================================
        self.mutex_memoria = threading.Lock()
        self.memoria_compartida: Dict[str, Any] = {
            "ciclos_sla_ejecutados": 0,
            "eventos_bitacora_procesados": 0,
            "alertas_criticas_disparadas": 0,
            "barreras_completadas": 0,
            "peticiones_tcp_atendidas": 0,
            "ultimo_recalculo_sla": "Pendiente",
            "ultima_alerta_critica": "Ninguna",
            "nodos_clientes": {},
            "logs_concurrencia": [],
        }

        # =====================================================================
        # 3. SINCRONIZACIÓN II: EVENT, CONDITION, SEMAPHORE Y THREADPOOLEXECUTOR
        # =====================================================================
        self.evento_detener = threading.Event()
        self.evento_forzar_sla = threading.Event()
        self.condicion_ticket_critico = threading.Condition()
        self._cola_criticos_pendientes: List[Ticket] = []
        self.semaforo_trabajadores = threading.Semaphore(4)
        self.pool_ejecutor = ThreadPoolExecutor(max_workers=6, thread_name_prefix="PoolWorker-IO")

        # =====================================================================
        # 4. HILOS DAEMON (threading.Thread con daemon=True)
        # =====================================================================
        self.hilo_daemon_sla = threading.Thread(
            target=self._bucle_daemon_sla,
            name="Daemon-MonitorSLA",
            daemon=True,
        )
        self.hilo_consumidor_bitacora = threading.Thread(
            target=self._bucle_consumidor_bitacora,
            name="Daemon-ConsumidorBitacora",
            daemon=True,
        )
        self.hilo_vigilante_criticos = threading.Thread(
            target=self._bucle_condicion_tickets_criticos,
            name="Daemon-VigilanteCriticos",
            daemon=True,
        )

    def iniciar_hilos_daemon(self) -> None:
        """Inicia los hilos daemon en segundo plano si aún no están vivos."""
        if not self.hilo_daemon_sla.is_alive():
            self.hilo_daemon_sla.start()
        if not self.hilo_consumidor_bitacora.is_alive():
            self.hilo_consumidor_bitacora.start()
        if not self.hilo_vigilante_criticos.is_alive():
            self.hilo_vigilante_criticos.start()
        self.registrar_log_concurrencia(
            "INIT_DAEMONS",
            "Iniciados 3 hilos daemon: Daemon-MonitorSLA, Daemon-ConsumidorBitacora y Daemon-VigilanteCriticos.",
        )

    def detener_hilos(self) -> None:
        """Señaliza mediante threading.Event la parada ordenada de los hilos."""
        self.evento_detener.set()
        self.evento_forzar_sla.set()
        with self.condicion_ticket_critico:
            self.condicion_ticket_critico.notify_all()
        try:
            self.pool_ejecutor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass

    # =========================================================================
    # PRODUCTOR - CONSUMIDOR CON queue.Queue
    # =========================================================================

    def producir_evento_bitacora(self, entrada: EntradaBitacora) -> None:
        """
        PRODUCTOR: Cualquier hilo de servicio o de socket deposita una entrada
        de auditoría en la cola sin bloquear la interfaz ni el cliente TCP.
        """
        try:
            self.cola_bitacora.put_nowait(entrada)
        except queue.Full:
            pass

    def _bucle_consumidor_bitacora(self) -> None:
        """
        CONSUMIDOR (Hilo Daemon): Extrae entradas de `cola_bitacora` y las
        escribe en Firebase Cloud Firestore (operación I/O-bound).
        """
        while not self.evento_detener.is_set():
            try:
                entrada = self.cola_bitacora.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                self.bitacora_repo.registrar(entrada)
                with self.mutex_memoria:
                    self.memoria_compartida["eventos_bitacora_procesados"] += 1
                self.publicar_evento_gui(
                    "BITACORA_ACTUALIZADA",
                    f"[{entrada.hilo_origen}] {entrada.accion}: {entrada.detalle}",
                )
            finally:
                self.cola_bitacora.task_done()

    # =========================================================================
    # HILO DAEMON DE SLA + threading.Event
    # =========================================================================

    def forzar_recalculo_sla_inmediato(self) -> None:
        """Activa el threading.Event para despertar al hilo Daemon de SLA al instante."""
        self.evento_forzar_sla.set()

    def _bucle_daemon_sla(self) -> None:
        """
        Hilo Daemon que recalcula periódicamente el estado de SLA ('A tiempo',
        'Por vencer', 'Vencido') de todos los tickets abiertos.
        Usa `evento_forzar_sla.wait(timeout=15)` para dormir sin consumir CPU
        o despertar inmediatamente cuando llega una señal.
        """
        while not self.evento_detener.is_set():
            despertado_por_evento = self.evento_forzar_sla.wait(timeout=15.0)
            if self.evento_detener.is_set():
                break
            if despertado_por_evento:
                self.evento_forzar_sla.clear()

            with self.semaforo_trabajadores:
                estados_previos = {t.id: t.estado_sla for t in self.sla_service.ticket_repo.listar_todos()}
                tickets = self.sla_service.recalcular_todos_los_tickets(persistir=True)
                hubo_cambios_sla = any(t.estado_sla != estados_previos.get(t.id) for t in tickets)
                vencidos = sum(1 for t in tickets if t.estado_sla == "Vencido" and t.estado not in ("Resuelto", "Cerrado"))
                por_vencer = sum(1 for t in tickets if t.estado_sla == "Por vencer" and t.estado not in ("Resuelto", "Cerrado"))
                ahora_str = datetime.now().strftime("%H:%M:%S")

                with self.mutex_memoria:
                    self.memoria_compartida["ciclos_sla_ejecutados"] += 1
                    self.memoria_compartida["ultimo_recalculo_sla"] = ahora_str

                origen = "Event.set() manual" if despertado_por_evento else "Timer periódico"
                self.registrar_log_concurrencia(
                    "SLA_DAEMON",
                    f"Recálculo SLA ({origen}): {len(tickets)} tickets evaluados | Vencidos activos: {vencidos} | Por vencer: {por_vencer}",
                )
                if despertado_por_evento or hubo_cambios_sla:
                    self.publicar_evento_gui(
                        "SLA_RECALCULADO",
                        {"total": len(tickets), "vencidos": vencidos, "por_vencer": por_vencer, "hora": ahora_str},
                    )

    # =========================================================================
    # SINCRONIZACIÓN CON threading.Condition PARA TICKETS CRÍTICOS
    # =========================================================================

    def notificar_nuevo_ticket_critico(self, ticket: Ticket) -> None:
        """
        Adquiere `threading.Condition`, agrega el ticket crítico y despierta
        con `notify_all()` al hilo vigilante de alertas urgentes.
        """
        with self.condicion_ticket_critico:
            self._cola_criticos_pendientes.append(ticket)
            self.condicion_ticket_critico.notify_all()

    def _bucle_condicion_tickets_criticos(self) -> None:
        """
        Hilo que permanece en espera pasiva (`condicion.wait()`) hasta que
        otro hilo notifica la llegada de un ticket de prioridad Crítica.
        """
        while not self.evento_detener.is_set():
            with self.condicion_ticket_critico:
                while not self._cola_criticos_pendientes and not self.evento_detener.is_set():
                    self.condicion_ticket_critico.wait(timeout=2.0)
                if self.evento_detener.is_set():
                    break
                ticket_critico = self._cola_criticos_pendientes.pop(0)

            alerta_msg = (
                f"¡ALERTA CRÍTICA SLA (2h)! {ticket_critico.codigo}: {ticket_critico.titulo} "
                f"({ticket_critico.activo_nombre})"
            )
            with self.mutex_memoria:
                self.memoria_compartida["alertas_criticas_disparadas"] += 1
                self.memoria_compartida["ultima_alerta_critica"] = f"{ticket_critico.codigo} ({datetime.now().strftime('%H:%M:%S')})"

            self.registrar_log_concurrencia("CONDITION_NOTIFY", alerta_msg)
            self.publicar_evento_gui("ALERTA_TICKET_CRITICO", alerta_msg)

    # =========================================================================
    # THREADPOOLEXECUTOR + BARRIER (CARGA PARALELA I/O-BOUND DEL DASHBOARD)
    # =========================================================================

    def cargar_datos_dashboard_con_barrera(self) -> Dict[str, Any]:
        """
        Demuestra el uso combinado de `ThreadPoolExecutor`, `Semaphore` y `threading.Barrier(3)`.
        Tres hilos trabajadores consultan en paralelo distintas colecciones de Firestore
        (tareas I/O-bound) y se esperan mutuamente en la Barrera antes de consolidar
        las métricas del Dashboard (CU-09).
        """
        self.ticket_service.ticket_repo.db.sincronizar_desde_nube(
            colecciones=["tickets", "activos", "usuarios", "sla_matriz", "contadores"],
            notificar=False,
        )
        barrera = threading.Barrier(3, timeout=10.0)
        resultados_parciales: Dict[str, Any] = {}
        lock_local = threading.Lock()
        inicio = time.perf_counter()

        def tarea_1_tickets():
            with self.semaforo_trabajadores:
                tickets_eval = self.sla_service.recalcular_todos_los_tickets(persistir=False)
                metricas = self.ticket_service.calcular_metricas_dashboard(tickets_evaluados=tickets_eval)
            barrera.wait()  # Punto de encuentro sincronizado
            with lock_local:
                resultados_parciales["metricas"] = metricas
            return "Hilo-1 (Tickets y SLA)"

        def tarea_2_activos():
            with self.semaforo_trabajadores:
                activos = self.activo_repo.listar_todos(solo_activos=False)
            barrera.wait()  # Punto de encuentro sincronizado
            with lock_local:
                resultados_parciales["total_activos"] = len(activos)
                resultados_parciales["activos_criticos"] = sum(1 for a in activos if a.criticidad == "Alta" and a.activo)
            return "Hilo-2 (Inventario Activos)"

        def tarea_3_usuarios_y_bitacora():
            with self.semaforo_trabajadores:
                usuarios = self.usuario_repo.listar_todos()
                bitacora = self.bitacora_repo.listar_recientes(limite=15)
            barrera.wait()  # Punto de encuentro sincronizado
            with lock_local:
                resultados_parciales["total_usuarios"] = len(usuarios)
                resultados_parciales["bitacora_reciente"] = [b.to_dict() for b in bitacora]
            return "Hilo-3 (Usuarios y Bitácora)"

        futuros = [
            self.pool_ejecutor.submit(tarea_1_tickets),
            self.pool_ejecutor.submit(tarea_2_activos),
            self.pool_ejecutor.submit(tarea_3_usuarios_y_bitacora),
        ]
        nombres_completados = [f.result() for f in as_completed(futuros)]
        duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)

        with self.mutex_memoria:
            self.memoria_compartida["barreras_completadas"] += 1

        self.registrar_log_concurrencia(
            "BARRIER_POOL",
            f"Barrier(3) superada en {duracion_ms} ms por {nombres_completados}.",
        )
        resultados_parciales["tiempo_carga_paralela_ms"] = duracion_ms
        return resultados_parciales

    # =========================================================================
    # UTILIDADES DE MONITOREO Y COMUNICACIÓN CON GUI
    # =========================================================================

    def registrar_peticion_tcp(
        self,
        direccion_cliente: str,
        comando: str,
        nodo_id: str = "",
        usuario_cliente: str = "Remoto",
    ) -> None:
        hilo = threading.current_thread().name
        ahora_str = datetime.now().strftime("%H:%M:%S")
        ip_base = direccion_cliente.split(":")[0]
        clave_nodo = nodo_id or ip_base

        with self.mutex_memoria:
            self.memoria_compartida["peticiones_tcp_atendidas"] += 1
            nodos = self.memoria_compartida["nodos_clientes"]
            actual = nodos.get(clave_nodo, {"peticiones": 0})
            nodos[clave_nodo] = {
                "nodo_id": clave_nodo,
                "ip_ultimo_puerto": direccion_cliente,
                "usuario": usuario_cliente or actual.get("usuario", "Remoto"),
                "ultima_accion": comando,
                "ultimo_hilo": hilo,
                "ultima_hora": ahora_str,
                "peticiones": int(actual.get("peticiones", 0)) + 1,
            }

        self.registrar_log_concurrencia(
            "SOCKET_TCP_7002",
            f"Nodo [{clave_nodo} @ {direccion_cliente}] atendido en hilo [{hilo}] -> Comando: {comando}",
        )

    def registrar_log_concurrencia(self, etiqueta: str, mensaje: str) -> None:
        hora = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        hilo = threading.current_thread().name
        linea = f"[{hora}] [{hilo}] [{etiqueta}] {mensaje}"
        with self.mutex_memoria:
            logs = self.memoria_compartida["logs_concurrencia"]
            logs.append(linea)
            if len(logs) > 150:
                del logs[0 : len(logs) - 150]
        self.publicar_evento_gui("LOG_CONCURRENCIA", linea)

    def publicar_evento_gui(self, tipo: str, payload: Any) -> None:
        try:
            self.cola_eventos_gui.put_nowait({"tipo": tipo, "payload": payload})
        except queue.Full:
            pass

    def obtener_instantanea_estado(self) -> Dict[str, Any]:
        """Devuelve una copia segura (protegida por Lock) del estado multihilo actual."""
        hilos_vivos = [
            {"nombre": t.name, "ident": t.ident, "daemon": t.daemon, "vivo": t.is_alive()}
            for t in threading.enumerate()
        ]
        with self.mutex_memoria:
            copia = dict(self.memoria_compartida)
            copia["logs_concurrencia"] = list(self.memoria_compartida["logs_concurrencia"])
            nodos_list = list(self.memoria_compartida.get("nodos_clientes", {}).values())

        copia["hilos_activos"] = hilos_vivos
        copia["total_hilos_vivos"] = len(hilos_vivos)
        copia["lista_nodos_clientes"] = nodos_list
        copia["total_nodos_clientes"] = len(nodos_list)
        copia["tamano_cola_bitacora"] = self.cola_bitacora.qsize()
        copia["tamano_cola_gui"] = self.cola_eventos_gui.qsize()
        copia["semaforo_disponibles"] = self.semaforo_trabajadores._value
        return copia
