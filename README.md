# ServiceDesk Express v1.0 — Sistema de Gestión de Incidentes de TI, Control de SLA y Red Multihilo

**Autores:** Juan Andrés Díaz Urbano · Juan David Piracón Guauque  
**Programa:** Ingeniería de Sistemas — Universidad Internacional del Trópico Americano (Unitrópico)  
**Asignaturas:**  
1. **Computación Gráfica** (Interfaz gráfica moderna en **CustomTkinter**, visualización cromática de SLA, gráficos **Matplotlib** con `FigureCanvasTkAgg` y conversión de reportes en Texto Plano a PDF ejecutivo con **ReportLab**).  
2. **Programación en Red y Multihilo** (Arquitectura Cliente-Servidor TCP en el puerto `7002` con `socketserver.ThreadingTCPServer` y `socket.socket()`, persistencia en la nube con **Firebase Cloud Firestore** y aplicación completa de primitivas de concurrencia).

---

## 1. Cambios Arquitectónicos Principales Implementados

1. **Base de Datos en Firebase Cloud Firestore (Cero archivos binarios, solo texto):**
   - Todas las colecciones (`usuarios`, `activos`, `sla_matriz`, `tickets`, `historial_tickets`, `bitacora`, `reportes_texto`) almacenan exclusivamente documentos de texto/datos.
   - Si colocas tu llave `serviceAccountKey.json` en la raíz del proyecto (o la seleccionas desde la pestaña *Activos, Usuarios y SLA*), se sincroniza en vivo con Google Cloud Firestore. Si sustentas en un aula sin internet, opera automáticamente con el motor documental en memoria con datos iniciales pre-cargados.
2. **Reportes Guardados como Texto Plano → Conversión a PDF al Descargar (CU-10 Modificado):**
   - **Etapa 1 (Guardar como Texto Plano):** Al generar un informe, el sistema construye el reporte en **texto plano estructurado** y guarda únicamente esa cadena (`String`) en la colección `reportes_texto` de Firestore (sin subir archivos `.pdf` ni usar Firebase Storage).
   - **Etapa 2 (Convertir de Texto Plano a PDF):** En el módulo de Informes puedes visualizar el texto plano almacenado en Firestore y, al presionar **"2. Convertir de Texto Plano a PDF y Descargar"**, `InformeService` parsea ese texto plano y genera al instante el archivo PDF con diseño ejecutivo, tablas de colores SLA y gráficos usando **ReportLab**.
3. **Interfaz Gráfica en CustomTkinter (`presentacion/`):**
   - Modo Oscuro/Claro dinámico, tarjetas KPI estilizadas, semáforo visual de SLA (*A tiempo* en verde, *Por vencer* en ámbar, *Vencido* en rojo crítico), gráficos estadísticos integrados con `Matplotlib` y consola de monitoreo multihilo en tiempo real.
4. **Tickets de Soporte con Programación en Red (`socketserver` + `socket`) y Multihilo (`red_multihilo/`):**
   - **Servidor (`red_multihilo/servidor_tcp.py` y `servidor_tickets.py`):** Implementa `socketserver.ThreadingTCPServer(("0.0.0.0", 7002), ManejadorTickets)` que crea automáticamente un hilo por cada cliente conectado.
   - **Cliente (`red_multihilo/cliente_tcp.py` y `cliente_socket_demo.py`):** Usa `with socket.socket() as s: s.connect(("127.0.0.1", 7002))` para enviar y consultar tickets desde hilos secundarios sin congelar la GUI.

---

## 2. Mapa de Temas para la Sustentación de Programación en Red y Multihilo

| Tema del Parcial | Archivo / Clase donde está implementado |
| :--- | :--- |
| **`socketserver.ThreadingTCPServer` (Puerto 7002)** | [`red_multihilo/servidor_tcp.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/red_multihilo/servidor_tcp.py) y [`servidor_tickets.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/servidor_tickets.py) |
| **Cliente `socket.socket()` (`127.0.0.1:7002`)** | [`red_multihilo/cliente_tcp.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/red_multihilo/cliente_tcp.py) y [`cliente_socket_demo.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/cliente_socket_demo.py) |
| **`threading.Thread` e Hilos `daemon=True`** | [`red_multihilo/motor_concurrencia.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/red_multihilo/motor_concurrencia.py) (`Daemon-MonitorSLA`, `Daemon-ConsumidorBitacora`, `Daemon-VigilanteCriticos`) |
| **Colas `queue.Queue` y Productor–Consumidor** | `cola_bitacora` (servicios producen eventos de auditoría -> hilo consumidor persiste en Firestore) y `cola_eventos_gui` (hilos notifican a CustomTkinter vía `after()`) |
| **`Lock` / `RLock` (Mutex) y Condiciones de Carrera** | Protege el generador de códigos únicos `TCK-0001` en [`repositorios/conexion_firestore.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/repositorios/conexion_firestore.py) y la memoria compartida en [`red_multihilo/motor_concurrencia.py`](file:///c:/Users/Juan%20Diaz/Desktop/Proyecto/red_multihilo/motor_concurrencia.py) |
| **`Semaphore`, `Event`, `Condition`, `Barrier` y `ThreadPoolExecutor`** | `Semaphore(4)` limita peticiones de red concurrentes; `Event` despierta/detiene el daemon de SLA; `Condition` notifica tickets de prioridad Crítica; `ThreadPoolExecutor` + `Barrier(3)` cargan el Dashboard en paralelo y lanzan ráfagas de clientes TCP |

---

## 3. Instalación y Ejecución

### Paso 1: Instalar dependencias
```powershell
pip install -r requirements.txt
```

### Paso 2: Ejecutar la aplicación gráfica (levanta automáticamente el servidor en el puerto 7002)
```powershell
python main.py
```

### (Opcional) Ejecutar Parte Servidor y Parte Cliente en 2 terminales separadas
Si el profesor desea ver dos terminales comunicándose por el puerto `7002`:
* **Terminal 1 (Servidor):**
  ```powershell
  python servidor_tickets.py
  ```
* **Terminal 2 (Cliente GUI o Cliente Consola):**
  ```powershell
  python cliente_socket_demo.py
  # o abrir la interfaz gráfica:
  python main.py
  ```

### Credenciales iniciales de prueba
* **Administrador:** `admin` / `admin123`
* **Técnico de soporte:** `tecnico1` / `tecnico123`
* **Usuario solicitante:** `empleado1` / `user123`
