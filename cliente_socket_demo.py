"""
PARTE CLIENTE DE CONSOLA (Puerto 7002) - ServiceDesk Express
Permite demostrar por terminal la conexión cliente-servidor vista en clase:
    import socket
    with socket.socket() as s:
        s.connect(("127.0.0.1", 7002))
        s.sendall(b"hola socketserver")
        print(s.recv(1024).decode())
Además, envía un ticket real en JSON y lanza una ráfaga de 5 clientes concurrentes.
"""

import json
import socket
from red_multihilo.cliente_tcp import ClienteTCPTickets


def demo_cliente_consola() -> None:
    print("1) Prueba exacta del ejemplo de clase (socket.socket -> 127.0.0.1:7002):")
    with socket.socket() as s:
        s.connect(("127.0.0.1", 7002))
        s.sendall(b"hola socketserver")
        print("   Respuesta:", s.recv(1024).decode())

    print("\n2) Creación de un Ticket de Soporte enviando trama JSON por Socket TCP :7002:")
    cliente = ClienteTCPTickets(host="127.0.0.1", puerto=7002)
    respuesta_ticket = cliente.enviar_comando_sincrono(
        "CREAR_TICKET",
        {
            "titulo": "Falla de enlace reportada desde cliente_socket_demo.py",
            "descripcion": "Incidencia enviada mediante socket.socket() al puerto 7002.",
            "categoria": "Redes",
            "activo_id": "2",
            "solicitante_id": "4",
            "solicitante_nombre": "Laura Sofía Mendoza (Contabilidad)",
            "impacto": "Alto",
            "urgencia": "Alta",
        },
    )
    print("   Respuesta JSON del Servidor:", json.dumps(respuesta_ticket, indent=2, ensure_ascii=False))

    print("\n3) Ráfaga multihilo de 5 clientes socket simultáneos sincronizados con threading.Barrier(5):")
    resultados = cliente.simular_rafaga_clientes_tcp(cantidad_clientes=5, crear_tickets_reales=False)
    for r in resultados:
        print(f"   Cliente #{r.get('cliente_num')} -> {r.get('mensaje')} ({r.get('latencia_tcp_ms')} ms)")


if __name__ == "__main__":
    demo_cliente_consola()
