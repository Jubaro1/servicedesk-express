"""
Capa de Datos - Conexión Multihilo Write-Through a Firebase Cloud Firestore
Proyecto Firebase conectado: `servicedesk-3fefa`
- Inicia sin tickets ni reportes pre-cargados (0 tickets, 0 reportes).
- Soporta Crear, Editar y Eliminar documentos en tiempo real tanto en memoria
  como en Firebase Cloud Firestore mediante cola Productor-Consumidor (`daemon=True`).
"""

import json
import os
import queue
import hashlib
import secrets
import threading
import time
from datetime import datetime
from typing import Dict, List, Any, Optional, Callable

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    FIREBASE_SDK_DISPONIBLE = True
except ImportError:
    FIREBASE_SDK_DISPONIBLE = False


def generar_hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    hash_obj = hashlib.sha256((salt + password).encode("utf-8"))
    return hash_obj.hexdigest(), salt


class GestorFirestore:
    _instancia: Optional["GestorFirestore"] = None
    _lock_singleton = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock_singleton:
            if cls._instancia is None:
                cls._instancia = super().__new__(cls)
                cls._instancia._inicializado = False
            return cls._instancia

    def __init__(self, ruta_credenciales: Optional[str] = None):
        if getattr(self, "_inicializado", False):
            return

        self.mutex_db = threading.RLock()
        self._lock_sync = threading.Lock()
        self.semaforo_red = threading.Semaphore(4)
        self.cola_escritura_nube: "queue.Queue[tuple[str, str, str, Optional[Dict[str, Any]]]]" = queue.Queue()
        self._escrituras_pendientes = 0
        self._ultimo_cambio_local_ts = 0.0
        self.on_cambio_nube: Optional[Callable[[Dict[str, Any]], None]] = None
        self.contador_operaciones_io = 0
        self.latencia_ultima_ms = 0.0
        self.project_id = ""

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.ruta_credenciales = ruta_credenciales or os.path.join(base_dir, "serviceAccountKey.json")
        self.ruta_cache_local = os.path.join(base_dir, "repositorios", ".cache_firestore_local.json")

        self.modo_nube_activo = False
        self.cliente_firestore = None
        self._canal_nube_calentado = False
        self.estado_conexion = "Iniciando..."

        self._colecciones_memoria: Dict[str, Dict[str, Dict[str, Any]]] = {
            "usuarios": {},
            "activos": {},
            "categorias_ticket": {},
            "tickets": {},
            "historial_tickets": {},
            "mensajes_chat": {},
            "sla_matriz": {},
            "bitacora": {},
            "reportes_texto": {},
            "contadores": {},
        }

        self._sembrar_catalogo_minimo()
        self._cargar_cache_local()
        self._conectar_firebase()
        threading.Thread(
            target=self._bucle_consumidor_firestore,
            name="Daemon-FirestoreWriter",
            daemon=True,
        ).start()
        self._inicializado = True

    def _cargar_cache_local(self) -> None:
        if not os.path.exists(self.ruta_cache_local):
            return
        try:
            mtime = os.path.getmtime(self.ruta_cache_local)
            with open(self.ruta_cache_local, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return
            with self.mutex_db:
                for col, docs in data.items():
                    if col in self._colecciones_memoria and isinstance(docs, dict):
                        self._colecciones_memoria[col] = docs
                self._asegurar_usuarios_base_y_claves()
                self._mtime_cache_local = mtime
        except Exception:
            pass

    def _recargar_cache_local_si_cambio(self) -> None:
        try:
            if os.path.exists(self.ruta_cache_local):
                mtime = os.path.getmtime(self.ruta_cache_local)
                if mtime > getattr(self, "_mtime_cache_local", 0.0):
                    self._cargar_cache_local()
        except Exception:
            pass

    def _guardar_cache_local(self) -> None:
        try:
            with self.mutex_db:
                copia = {k: dict(v) for k, v in self._colecciones_memoria.items()}
            ruta_tmp = self.ruta_cache_local + f".{os.getpid()}.tmp"
            with open(ruta_tmp, "w", encoding="utf-8") as f:
                json.dump(copia, f, ensure_ascii=False)
            os.replace(ruta_tmp, self.ruta_cache_local)
            with self.mutex_db:
                self._mtime_cache_local = os.path.getmtime(self.ruta_cache_local)
        except Exception:
            pass

    def _conectar_firebase(self) -> None:
        if FIREBASE_SDK_DISPONIBLE and os.path.exists(self.ruta_credenciales):
            try:
                if not firebase_admin._apps:
                    cred = credentials.Certificate(self.ruta_credenciales)
                    app = firebase_admin.initialize_app(cred)
                else:
                    app = firebase_admin.get_app()
                self.project_id = app.project_id or "Firebase-Cloud"
                self.cliente_firestore = firestore.client()
                self.modo_nube_activo = True
                self.estado_conexion = f"Conectado a Firebase Cloud Firestore ({self.project_id})"

                if not getattr(self, "_hilo_sync_iniciado", False):
                    self._hilo_sync_iniciado = True
                    threading.Thread(
                        target=self._bucle_sincronizacion_continua,
                        name="Daemon-FirestoreSync",
                        daemon=True,
                    ).start()
                return
            except Exception as exc:
                self.modo_nube_activo = False
                self.estado_conexion = f"Firestore Local ({exc})"
                return

        self.estado_conexion = "Firestore Local (Esperando serviceAccountKey.json)"

    def reconectar_con_llave(self, nueva_ruta: str) -> tuple[bool, str]:
        with self.mutex_db:
            self.ruta_credenciales = nueva_ruta
            self._conectar_firebase()
            return self.modo_nube_activo, self.estado_conexion

    def _bucle_sincronizacion_continua(self) -> None:
        """
        Hilo daemon que sincroniza al instante tras iniciar y luego mantiene la
        memoria local sincronizada con Firebase Cloud Firestore cada 3.5 segundos.
        """
        colecciones_frecuentes = [
            "tickets",
            "mensajes_chat",
            "activos",
            "reportes_texto",
            "usuarios",
            "categorias_ticket",
            "sla_matriz",
            "contadores",
            "historial_tickets",
        ]
        # Sincronización inicial inmediata en segundo plano al arrancar
        try:
            if self.modo_nube_activo and self.cliente_firestore:
                self.sincronizar_desde_nube(notificar=True)
        except Exception:
            pass

        while True:
            time.sleep(3.5)
            try:
                if self.modo_nube_activo and self.cliente_firestore:
                    self.sincronizar_desde_nube(
                        colecciones=colecciones_frecuentes,
                        notificar=True,
                    )
            except Exception:
                pass

    def _sincronizar_bidireccional_nube(self) -> None:
        self.sincronizar_desde_nube(notificar=True)

    def sincronizar_desde_nube(
        self,
        colecciones: Optional[List[str]] = None,
        notificar: bool = True,
    ) -> bool:
        """
        Descarga en paralelo las colecciones de Firebase Cloud Firestore y actualiza
        el estado en memoria de manera atómica, respetando las escrituras locales en vuelo.
        Devuelve True si se detectaron cambios respecto a la memoria local.
        """
        if not self.modo_nube_activo or not self.cliente_firestore:
            return False

        if self._escrituras_pendientes > 0 or not self.cola_escritura_nube.empty():
            return False

        if not self._lock_sync.acquire(blocking=False):
            return False

        try:
            with self.mutex_db:
                ts_inicio = self._ultimo_cambio_local_ts
                nombres_col = list(colecciones or self._colecciones_memoria.keys())

            resultados_dict: Dict[str, Optional[Dict[str, Dict[str, Any]]]] = {}
            lock_res = threading.Lock()

            def _trabajador_descarga(nombre_col: str) -> None:
                try:
                    snaps = list(
                        self.cliente_firestore.collection(nombre_col).stream(
                            retry=None,
                            timeout=6.0,
                        )
                    )
                    docs_limpios: Dict[str, Dict[str, Any]] = {}
                    for d in snaps:
                        doc_id = str(d.id)
                        item = d.to_dict() or {}
                        item["id"] = doc_id
                        if nombre_col == "usuarios" and doc_id == "2":
                            if not item.get("nombre_completo"):
                                item["nombre_completo"] = "Juan David Piracón Guauque"
                        docs_limpios[doc_id] = item
                    with lock_res:
                        resultados_dict[nombre_col] = docs_limpios
                except Exception:
                    with lock_res:
                        resultados_dict[nombre_col] = None

            # Calentar la sesión gRPC/OAuth2 en un solo hilo la primera vez para evitar carrera en _firestore_api
            if not self._canal_nube_calentado and nombres_col:
                primera_col = nombres_col[0]
                _trabajador_descarga(primera_col)
                if resultados_dict.get(primera_col) is None:
                    return False
                self._canal_nube_calentado = True
                cols_restantes = nombres_col[1:]
            else:
                cols_restantes = nombres_col

            hilos_descarga = [
                threading.Thread(
                    target=_trabajador_descarga,
                    args=(ncol,),
                    name=f"DaemonSync-{ncol}",
                    daemon=True,
                )
                for ncol in cols_restantes
            ]
            for h in hilos_descarga:
                h.start()

            limite_espera = time.monotonic() + 5.0
            for h in hilos_descarga:
                restante = max(0.05, limite_espera - time.monotonic())
                h.join(timeout=restante)

            with lock_res:
                resultados = [(ncol, resultados_dict.get(ncol)) for ncol in nombres_col]

            hubo_cambios = False
            resumen: Dict[str, Any] = {}

            with self.mutex_db:
                # Si ocurrió una escritura local mientras descargábamos, descartamos esta lectura
                if (
                    self._escrituras_pendientes > 0
                    or not self.cola_escritura_nube.empty()
                    or self._ultimo_cambio_local_ts != ts_inicio
                ):
                    return False

                for nombre_col, nuevos_docs in resultados:
                    if nuevos_docs is None:
                        continue

                    actual_col = self._colecciones_memoria.setdefault(nombre_col, {})

                    # Colecciones transaccionales: reflejan exactamente lo que exista en Firebase (incluso si se vació)
                    if nombre_col in ("tickets", "mensajes_chat", "reportes_texto", "historial_tickets", "bitacora"):
                        if actual_col != nuevos_docs:
                            self._colecciones_memoria[nombre_col] = nuevos_docs
                            if nombre_col != "bitacora":
                                hubo_cambios = True
                        self.contador_operaciones_io += 1

                    # Catálogos principales: si existen documentos en Firebase, reflejan exactamente el catálogo remoto
                    elif nombre_col in ("activos", "usuarios", "sla_matriz"):
                        if nuevos_docs and actual_col != nuevos_docs:
                            self._colecciones_memoria[nombre_col] = nuevos_docs
                            if nombre_col == "usuarios":
                                self._asegurar_usuarios_base_y_claves()
                            hubo_cambios = True
                        self.contador_operaciones_io += 1

                    # Categorías de tickets: conserva las semillas base y actualiza/agrega las de Firebase
                    elif nombre_col == "categorias_ticket":
                        if nuevos_docs:
                            for k, v in nuevos_docs.items():
                                if actual_col.get(k) != v:
                                    actual_col[k] = v
                                    hubo_cambios = True
                        self.contador_operaciones_io += 1

                    # Contadores de secuencias
                    elif nombre_col == "contadores":
                        if nuevos_docs:
                            actual_col.update(nuevos_docs)
                        self.contador_operaciones_io += 1

                # Si en Firebase se eliminaron todos los tickets o reportes, sincronizar el contador en 0
                if not self._colecciones_memoria.get("tickets"):
                    self._colecciones_memoria.setdefault("contadores", {})["tickets"] = {
                        "id": "tickets",
                        "valor": 0,
                    }
                if not self._colecciones_memoria.get("reportes_texto"):
                    self._colecciones_memoria.setdefault("contadores", {})["reportes"] = {
                        "id": "reportes",
                        "valor": 0,
                    }
                if not self._colecciones_memoria.get("mensajes_chat"):
                    self._colecciones_memoria.setdefault("contadores", {})["mensajes_chat"] = {
                        "id": "mensajes_chat",
                        "valor": 0,
                    }

                resumen = {
                    "tickets": len(self._colecciones_memoria.get("tickets", {})),
                    "activos": len(self._colecciones_memoria.get("activos", {})),
                    "reportes": len(self._colecciones_memoria.get("reportes_texto", {})),
                    "mensajes_chat": len(self._colecciones_memoria.get("mensajes_chat", {})),
                }

            if hubo_cambios:
                self._guardar_cache_local()
                if notificar and self.on_cambio_nube:
                    try:
                        self.on_cambio_nube(resumen)
                    except Exception:
                        pass

            return hubo_cambios
        finally:
            self._lock_sync.release()

    def _bucle_consumidor_firestore(self) -> None:
        while True:
            operacion, coleccion, doc_id, datos = self.cola_escritura_nube.get()
            try:
                if self.modo_nube_activo and self.cliente_firestore:
                    with self.semaforo_red:
                        ref = self.cliente_firestore.collection(coleccion).document(str(doc_id))
                        if operacion == "SET" and datos is not None:
                            ref.set(datos, retry=None, timeout=8.0)
                        elif operacion == "DELETE":
                            ref.delete(retry=None, timeout=8.0)
            except Exception:
                pass
            finally:
                with self.mutex_db:
                    self._escrituras_pendientes = max(0, self._escrituras_pendientes - 1)
                self.cola_escritura_nube.task_done()

    def _encolar_operacion_nube(
        self, operacion: str, coleccion: str, doc_id: str, datos: Optional[Dict[str, Any]] = None
    ) -> None:
        if not self.modo_nube_activo or not self.cliente_firestore:
            return
        with self.mutex_db:
            self._escrituras_pendientes += 1
            self._ultimo_cambio_local_ts = time.monotonic()
        self.cola_escritura_nube.put((operacion, coleccion, str(doc_id), dict(datos) if datos else None))

    # =========================================================================
    # OPERACIONES CRUD DOCUMENTALES THREAD-SAFE (CREAR, LEER, EDITAR, ELIMINAR)
    # =========================================================================

    def guardar_documento(self, coleccion: str, doc_id: str, datos: Dict[str, Any]) -> Dict[str, Any]:
        inicio = time.perf_counter()
        with self.mutex_db:
            if coleccion not in self._colecciones_memoria:
                self._colecciones_memoria[coleccion] = {}
            copia = dict(datos)
            copia["id"] = str(doc_id)
            self._colecciones_memoria[coleccion][str(doc_id)] = copia
            self.contador_operaciones_io += 1
            self._ultimo_cambio_local_ts = time.monotonic()

        self._guardar_cache_local()
        self._encolar_operacion_nube("SET", coleccion, str(doc_id), copia)
        self.latencia_ultima_ms = round((time.perf_counter() - inicio) * 1000, 2)
        return copia

    def eliminar_documento(self, coleccion: str, doc_id: str) -> bool:
        with self.mutex_db:
            col = self._colecciones_memoria.get(coleccion, {})
            if str(doc_id) in col:
                del col[str(doc_id)]
                self.contador_operaciones_io += 1
            self._ultimo_cambio_local_ts = time.monotonic()
        self._guardar_cache_local()
        self._encolar_operacion_nube("DELETE", coleccion, str(doc_id), None)
        return True

    def vaciar_coleccion(self, coleccion: str) -> int:
        with self.mutex_db:
            ids = list(self._colecciones_memoria.get(coleccion, {}).keys())
            self._colecciones_memoria[coleccion] = {}
            self._ultimo_cambio_local_ts = time.monotonic()
        self._guardar_cache_local()
        for doc_id in ids:
            self._encolar_operacion_nube("DELETE", coleccion, str(doc_id), None)
        return len(ids)

    def obtener_documento(self, coleccion: str, doc_id: str) -> Optional[Dict[str, Any]]:
        inicio = time.perf_counter()
        self._recargar_cache_local_si_cambio()
        with self.mutex_db:
            self.contador_operaciones_io += 1
            encontrado = self._colecciones_memoria.get(coleccion, {}).get(str(doc_id))
            self.latencia_ultima_ms = round((time.perf_counter() - inicio) * 1000, 2)
            return dict(encontrado) if encontrado else None

    def listar_coleccion(self, coleccion: str) -> List[Dict[str, Any]]:
        inicio = time.perf_counter()
        self._recargar_cache_local_si_cambio()
        with self.mutex_db:
            self.contador_operaciones_io += 1
            docs_mem = list(self._colecciones_memoria.get(coleccion, {}).values())
            self.latencia_ultima_ms = round((time.perf_counter() - inicio) * 1000, 2)
            return [dict(x) for x in docs_mem]

    def siguiente_consecutivo(self, nombre_secuencia: str, prefijo: str) -> tuple[int, str]:
        with self.mutex_db:
            contadores = self._colecciones_memoria.setdefault("contadores", {})
            actual_contador = int(contadores.get(nombre_secuencia, {}).get("valor", 0))
            docs_col = self._colecciones_memoria.get(nombre_secuencia, {})
            max_id = max((int(k) for k in docs_col.keys() if str(k).isdigit()), default=0)
            actual = max(actual_contador, max_id) + 1
            doc_contador = {"id": nombre_secuencia, "valor": actual}
            contadores[nombre_secuencia] = doc_contador

        self._encolar_operacion_nube("SET", "contadores", nombre_secuencia, doc_contador)
        codigo = f"{prefijo}-{actual:04d}"
        return actual, codigo

    def reiniciar_contador(self, nombre_secuencia: str, valor: int = 0) -> None:
        with self.mutex_db:
            doc_contador = {"id": nombre_secuencia, "valor": valor}
            self._colecciones_memoria.setdefault("contadores", {})[nombre_secuencia] = doc_contador
        self._encolar_operacion_nube("SET", "contadores", nombre_secuencia, doc_contador)

    # =========================================================================
    # CATÁLOGO BASE (CERO TICKETS Y CERO REPORTES GUARDADOS POR DEFECTO)
    # =========================================================================

    def _asegurar_usuarios_base_y_claves(self) -> None:
        """Asegura que exista la cuenta Super Administrador (id='1') y claves visibles en cuentas base."""
        usuarios = self._colecciones_memoria.setdefault("usuarios", {})
        if "1" not in usuarios:
            pwd_hash, salt = generar_hash_password("admin123")
            usuarios["1"] = {
                "id": "1",
                "username": "admin",
                "nombre_completo": "Super Administrador TI",
                "email": "admin@unitropico.edu.co",
                "rol": "Administrador",
                "password_hash": pwd_hash,
                "salt": salt,
                "password_visible": "admin123",
                "activo": True,
                "fecha_creacion": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        claves_base = {"1": "admin123", "2": "tecnico123", "4": "user123", "5": "user123"}
        for uid, clave_def in claves_base.items():
            if uid in usuarios and not usuarios[uid].get("password_visible"):
                usuarios[uid]["password_visible"] = clave_def

    def _sembrar_catalogo_minimo(self) -> None:
        with self.mutex_db:
            if self._colecciones_memoria["usuarios"]:
                return

            # Cuentas base: Super Administrador, Técnico y Empleados solicitantes
            usuarios_seed = [
                ("1", "admin", "Super Administrador TI", "admin@unitropico.edu.co", "Administrador", "admin123"),
                ("2", "tecnico", "Juan David Piracón Guauque", "jpiracon@unitropico.edu.co", "Técnico de soporte", "tecnico123"),
                ("4", "empleado1", "Laura Sofía Mendoza (Contabilidad)", "lmendoza@unitropico.edu.co", "Usuario solicitante", "user123"),
                ("5", "empleado2", "Carlos Andrés Ramírez (Talento Humano)", "cramirez@unitropico.edu.co", "Usuario solicitante", "user123"),
            ]
            for uid, uname, nombre, correo, rol, clave in usuarios_seed:
                pwd_hash, salt = generar_hash_password(clave)
                self._colecciones_memoria["usuarios"][uid] = {
                    "id": uid,
                    "username": uname,
                    "nombre_completo": nombre,
                    "email": correo,
                    "rol": rol,
                    "password_hash": pwd_hash,
                    "salt": salt,
                    "password_visible": clave,
                    "activo": True,
                    "fecha_creacion": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }

            reglas_sla = [
                {"id": "Crítica", "prioridad": "Crítica", "horas_limite": 2.0, "umbral_por_vencer": 0.80, "color_hex": "#F43F5E"},
                {"id": "Alta", "prioridad": "Alta", "horas_limite": 4.0, "umbral_por_vencer": 0.80, "color_hex": "#F59E0B"},
                {"id": "Media", "prioridad": "Media", "horas_limite": 8.0, "umbral_por_vencer": 0.80, "color_hex": "#0062FF"},
                {"id": "Baja", "prioridad": "Baja", "horas_limite": 24.0, "umbral_por_vencer": 0.80, "color_hex": "#10B981"},
            ]
            for regla in reglas_sla:
                self._colecciones_memoria["sla_matriz"][regla["prioridad"]] = regla

            categorias_seed = [
                ("1", "Hardware", "Fallas físicas de equipos, periféricos e impresoras", True),
                ("2", "Software", "Errores en aplicaciones, sistemas operativos y licencias", True),
                ("3", "Redes", "Conectividad LAN/Wi-Fi, switches, firewall y VPN", True),
                ("4", "Accesos y Cuentas", "Restablecimiento de credenciales, permisos y correo", True),
                ("5", "Servidores", "Infraestructura central, bases de datos y campus virtual", True),
            ]
            for cid, cnom, cdesc, cact in categorias_seed:
                self._colecciones_memoria["categorias_ticket"][cid] = {
                    "id": cid,
                    "nombre": cnom,
                    "descripcion": cdesc,
                    "activo": cact,
                }

            activos_seed = [
                ("1", "ACT-0001", "Servidor Principal Campus Virtual", "Servidor", "DataCenter Bloque A", "Alta"),
                ("2", "ACT-0002", "Firewall Perimetral FortiGate", "Red", "Cuarto de Telecomunicaciones", "Alta"),
                ("3", "ACT-0003", "Switch Core Laboratorio 204", "Red", "Bloque B - Piso 2", "Media"),
                ("4", "ACT-0004", "Estación de Trabajo PC-018", "Estación de Trabajo", "Oficina Financiera", "Media"),
                ("5", "ACT-0005", "Impresora Multifuncional Kyocera", "Impresora", "Secretaría Académica", "Baja"),
            ]
            for aid, cod, nom, tipo, ubi, crit in activos_seed:
                self._colecciones_memoria["activos"][aid] = {
                    "id": aid,
                    "codigo_inventario": cod,
                    "nombre": nom,
                    "tipo": tipo,
                    "ubicacion": ubi,
                    "criticidad": crit,
                    "activo": True,
                    "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }

            # 0 tickets, 0 reportes y 0 historial al iniciar
            self._colecciones_memoria["tickets"] = {}
            self._colecciones_memoria["historial_tickets"] = {}
            self._colecciones_memoria["mensajes_chat"] = {}
            self._colecciones_memoria["reportes_texto"] = {}
            self._colecciones_memoria["bitacora"] = {}

            self._colecciones_memoria["contadores"]["tickets"] = {"id": "tickets", "valor": 0}
            self._colecciones_memoria["contadores"]["mensajes_chat"] = {"id": "mensajes_chat", "valor": 0}
            self._colecciones_memoria["contadores"]["activos"] = {"id": "activos", "valor": 5}
            self._colecciones_memoria["contadores"]["usuarios"] = {"id": "usuarios", "valor": 5}
            self._colecciones_memoria["contadores"]["bitacora"] = {"id": "bitacora", "valor": 0}
            self._colecciones_memoria["contadores"]["reportes"] = {"id": "reportes", "valor": 0}
