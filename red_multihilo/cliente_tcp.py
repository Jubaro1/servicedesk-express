"""
Parte Cliente - Programación en Red y Multihilo (Puerto 7002)
Utiliza `socket.socket()` para conectarse al servidor `ThreadingTCPServer` en ("127.0.0.1", 7002)
siguiendo exactamente la estructura vista en clase:
    import socket
    with socket.socket() as s:
        s.connect(("127.0.0.1", 7002))
        s.sendall(...)
        respuesta = s.recv(...)
Incluye ejecución asíncrona en hilos y simulador de ráfagas concurrentes con
`ThreadPoolExecutor` y `threading.Barrier`.
"""

import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List, Callable, Optional
from red_multihilo.motor_concurrencia import CoordinadorMultihilo


class ClienteTCPTickets:
    def __init__(
        self,
        host: str = "127.0.0.1",
        puerto: int = 7002,
        coordinador: Optional[CoordinadorMultihilo] = None,
        nodo_id: Optional[str] = None,
    ):
        self.host = host
        self.puerto = puerto
        self.coordinador = coordinador
        self.hostname = socket.gethostname()
        self.nodo_id = nodo_id or f"Nodo-{self.hostname}"
        self.usuario_activo = "Anónimo"
        self.pool_clientes = ThreadPoolExecutor(max_workers=12, thread_name_prefix="ClienteSocket")

    def enviar_texto_simple(self, texto: str = "hola socketserver") -> str:
        """
        Ejecuta exactamente el ejemplo básico de clase:
            with socket.socket() as s:
                s.connect(("127.0.0.1", 7002))
                s.sendall(b"hola socketserver")
                return s.recv(1024).decode()
        """
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(5.0)
            s.connect((self.host, self.puerto))
            s.sendall(texto.encode("utf-8"))
            respuesta = s.recv(4096).decode("utf-8", errors="replace")
            print(respuesta)
            return respuesta

    def enviar_comando_sincrono(
        self,
        accion: str,
        datos: Optional[Dict[str, Any]] = None,
        nodo_id_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Abre un socket TCP hacia el Host (puerto 7002), envía la trama JSON del ticket
        identificando el ordenador cliente (`nodo_id`) y recibe la respuesta de `ThreadingTCPServer`.
        """
        paquete = {
            "accion": accion,
            "nodo_id": nodo_id_override or self.nodo_id,
            "usuario_cliente": self.usuario_activo,
            "datos": datos or {},
        }
        trama = json.dumps(paquete, ensure_ascii=False).encode("utf-8")
        inicio = time.perf_counter()

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(8.0)
                s.connect((self.host, self.puerto))
                s.sendall(trama)

                fragmentos = []
                while True:
                    bloque = s.recv(16384)
                    if not bloque:
                        break
                    fragmentos.append(bloque)

            raw_resp = b"".join(fragmentos).decode("utf-8", errors="replace")
            latencia_ms = round((time.perf_counter() - inicio) * 1000, 2)
            resp = json.loads(raw_resp)
            resp["latencia_tcp_ms"] = latencia_ms
            return resp
        except Exception as exc:
            return {
                "ok": False,
                "mensaje": f"Error de conexión socket TCP ({self.host}:{self.puerto}): {exc}",
                "latencia_tcp_ms": 0.0,
            }

    def enviar_comando_asincrono(
        self,
        accion: str,
        datos: Optional[Dict[str, Any]],
        callback_exito: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Despacha la petición TCP en un hilo del `ThreadPoolExecutor` para no
        bloquear jamás el hilo principal de la interfaz gráfica CustomTkinter.
        """
        def _tarea():
            resultado = self.enviar_comando_sincrono(accion, datos)
            if callback_exito:
                callback_exito(resultado)
            return resultado

        self.pool_clientes.submit(_tarea)

    def simular_rafaga_clientes_tcp(
        self,
        cantidad_clientes: int = 5,
        crear_tickets_reales: bool = False,
        solicitante_id: str = "4",
        solicitante_nombre: str = "Laura Sofía Mendoza (Contabilidad)",
    ) -> List[Dict[str, Any]]:
        """
        Demostración para la sustentación de Programación en Red y Multihilo:
        Lanza N hilos cliente en paralelo que se sincronizan con una `threading.Barrier`
        para atacar al mismo tiempo el puerto 7002 (`ThreadingTCPServer`), demostrando:
        - Creación automática de 1 hilo por cliente en el servidor.
        - Ausencia de condiciones de carrera gracias a `threading.Lock` en los códigos TCK-XXXX.
        - Control de concurrencia con `Semaphore` y `ThreadPoolExecutor`.
        """
        barrera_salida = threading.Barrier(cantidad_clientes, timeout=10.0)
        resultados: List[Dict[str, Any]] = []
        lock_res = threading.Lock()

        def _cliente_concurrente(indice: int) -> Dict[str, Any]:
            # Todos los hilos esperan en la barrera para disparar la conexión TCP al unísono
            try:
                barrera_salida.wait()
            except threading.BrokenBarrierError:
                pass

            if crear_tickets_reales:
                categorias = ["Redes", "Servidores", "Software", "Hardware", "Accesos y Cuentas"]
                impactos = ["Alto", "Medio", "Bajo"]
                urgencias = ["Alta", "Media", "Baja"]
                resp = self.enviar_comando_sincrono(
                    "CREAR_TICKET",
                    {
                        "titulo": f"[Ráfaga TCP #{indice}] Incidencia concurrente por socket en puerto {self.puerto}",
                        "descripcion": (
                            f"Ticket enviado simultáneamente desde hilo cliente #{indice} "
                            f"usando socket.socket() hacia ThreadingTCPServer."
                        ),
                        "categoria": categorias[indice % len(categorias)],
                        "activo_id": str((indice % 6) + 1),
                        "solicitante_id": solicitante_id,
                        "solicitante_nombre": solicitante_nombre,
                        "impacto": impactos[indice % len(impactos)],
                        "urgencia": urgencias[indice % len(urgencias)],
                    },
                    nodo_id_override=f"Ordenador-Cliente-{indice:02d}",
                )
            else:
                resp = self.enviar_comando_sincrono(
                    "PING",
                    {"mensaje": f"hola socketserver desde Ordenador-Cliente-{indice:02d}"},
                    nodo_id_override=f"Ordenador-Cliente-{indice:02d}",
                )
                resp["cliente_num"] = indice

            with lock_res:
                resultados.append(resp)
            return resp

        with ThreadPoolExecutor(max_workers=cantidad_clientes, thread_name_prefix="RafagaTCP") as executor:
            futuros = [executor.submit(_cliente_concurrente, i + 1) for i in range(cantidad_clientes)]
            for f in as_completed(futuros):
                _ = f.result()

        return resultados
