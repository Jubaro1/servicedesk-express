"""
LANZADOR EXCLUSIVO DEL COMPUTADOR 1 (Consola Central Admin / Técnico de Soporte)
Inicia el Servidor Multihilo `socketserver.ThreadingTCPServer(("0.0.0.0", 7002), ManejadorTickets)`
conectado a Firebase Cloud Firestore y abre la interfaz gráfica para Administrador y Técnico de Soporte.
"""

from main import main

if __name__ == "__main__":
    main()
