# ServiceDesk Express — Plataforma Distribuida de Gestión de Incidentes TI, Control de SLA y Asistencia en Tiempo Real

**Autores:** Juan Andrés Díaz Urbano · Juan David Piracón Guauque  
**Programa:** Ingeniería de Sistemas — Universidad Internacional del Trópico Americano (**Unitrópico**)  
**Áreas de Integración:**  
1. **Computación Gráfica e Interfaces de Usuario:** Interfaz gráfica reactiva en **Flet (motor Flutter)** con bandeja compartida (*Shared Inbox*), Modo Claro y Modo Oscuro persistido por sesión de usuario, visualización de indicadores KPI y exportación de reportes institucionales en **PDF con ReportLab**.  
2. **Programación en Red y Concurrencia Multihilo:** Arquitectura Cliente–Servidor TCP en el puerto `7002` con `socketserver.ThreadingTCPServer` y `socket.socket()`, sincronización en tiempo real con **Firebase Cloud Firestore** y primitivas de concurrencia (`Lock`, `RLock`, `Semaphore`, `Event`, `Condition`, `Barrier`, `Queue` y `ThreadPoolExecutor`).

---

## 1. Estructura del Proyecto

```text
servicedesk-express/
├── main.py                          # Punto de entrada principal (soporta modo --dual)
├── vista_tecnico.py                 # Lanzador de la Consola del Técnico de Soporte
├── vista_empleado.py                # Lanzador del Portal del Empleado Solicitante
├── computador2_solicitante.py       # Cliente TCP remoto para estaciones de empleado
├── servidor_tickets.py              # Servidor TCP multihilo dedicado (puerto 7002)
├── modelos/
│   └── entidades.py                 # Entidades de dominio (Usuario, Activo, Ticket, ReglaSLA, MensajeChat, Reporte)
├── repositorios/
│   ├── conexion_firestore.py        # Gestor híbrido Firebase Cloud Firestore + caché local JSON
│   └── repositorios.py              # Repositorios CRUD
├── servicios/
│   ├── servicios_negocio.py         # Lógica de autenticación, activos, tickets y chat en vivo
│   ├── sla_service.py               # Cálculo de prioridad y evaluación continua de tiempos SLA
│   └── informe_service.py           # Reportes en texto plano (Firestore) y conversión a PDF (ReportLab)
├── red_multihilo/
│   ├── servidor_tcp.py              # Servidor socketserver.ThreadingTCPServer (puerto 7002)
│   ├── cliente_tcp.py               # Cliente socket.socket() síncrono/asíncrono
│   └── motor_concurrencia.py        # Coordinador de hilos daemon, colas y primitivas de sincronización
└── presentacion_flet/
    ├── tema_flet.py                 # Sistema de diseño y persistencia de Modo Claro/Oscuro por usuario
    ├── app_tecnico_flet.py          # Consola del Técnico de Soporte (Inbox, Resumen, Reportes PDF)
    ├── app_empleado_flet.py         # Portal del Empleado Solicitante
    └── chatbot_flet.py              # Asistente virtual AI Agent + Chat Técnico en Vivo
```

---

## 2. Instalación y Ejecución

### Paso 1: Instalar dependencias
```powershell
pip install -r requirements.txt
```

### Paso 2: Ejecutar el sistema
* **Modo Dual (Técnico + Empleado simultáneos):**
  ```powershell
  python main.py --dual
  ```
* **Estaciones separadas:**
  * Consola del Técnico (y Servidor TCP en puerto `7002`):
    ```powershell
    python vista_tecnico.py
    ```
  * Portal del Empleado Solicitante:
    ```powershell
    python vista_empleado.py
    ```

---

## 3. Credenciales de Acceso

| Rol | Nombre | Usuario | Contraseña |
| :--- | :--- | :--- | :--- |
| **Administrador (Super Usuario)** | Super Administrador TI | `admin` | `admin123` |
| **Técnico de soporte** | Juan David Piracón Guauque | `juandavidpiraconguauque` *(o `tecnico`)* | `tecnico123` |
| **Usuario solicitante (Empleado 1)** | Laura Sofía Mendoza | `empleado1` | `user123` |
| **Usuario solicitante (Empleado 2)** | Carlos Andrés Ramírez | `empleado2` | `user123` |
