"""
Capa de Lógica de Negocio (Service Layer) - ServiceDesk Express
Implementa los casos de uso CU-01 a CU-09 con inyección de dependencias
y bitácora transversal.
"""

import threading
from datetime import datetime
from typing import List, Optional, Dict, Any, Callable
from modelos.entidades import (
    Usuario,
    ActivoTecnologico,
    Ticket,
    HistorialTicket,
    EntradaBitacora,
    MensajeChatTicket,
)
from repositorios.conexion_firestore import generar_hash_password
from repositorios.repositorios import (
    UsuarioRepository,
    ActivoRepository,
    TicketRepository,
    HistorialRepository,
    BitacoraRepository,
)
from servicios.sla_service import SLAService


class AuthService:
    """CU-01: Iniciar sesión y validar credenciales con hash + sal."""

    def __init__(
        self,
        usuario_repo: UsuarioRepository,
        bitacora_repo: BitacoraRepository,
        encolar_auditoria: Optional[Callable[[EntradaBitacora], None]] = None,
    ):
        self.usuario_repo = usuario_repo
        self.bitacora_repo = bitacora_repo
        self.encolar_auditoria = encolar_auditoria

    def autenticar(self, username: str, password: str) -> tuple[bool, str, Optional[Usuario]]:
        if not username or not password:
            return False, "Debe ingresar usuario y contraseña.", None

        usuario = self.usuario_repo.buscar_por_username(username)
        if not usuario:
            return False, "Credenciales inválidas. Verifique su usuario o contraseña.", None

        if not usuario.activo:
            return False, "La cuenta se encuentra inactiva. Contacte al Administrador.", None

        hash_calculado, _ = generar_hash_password(password, usuario.salt)
        if hash_calculado != usuario.password_hash:
            return False, "Credenciales inválidas. Verifique su usuario o contraseña.", None

        entrada = EntradaBitacora(
            id="",
            usuario=usuario.nombre_completo,
            rol=usuario.rol,
            modulo="Seguridad y Usuarios",
            accion="INICIO_SESION",
            detalle=f"Inicio de sesión exitoso ({usuario.username}) con rol {usuario.rol}.",
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)

        return True, f"Bienvenido, {usuario.nombre_completo}", usuario


class UsuarioService:
    """CU-02: Gestionar usuarios y roles en Firebase Cloud Firestore."""

    ROLES_VALIDOS = ["Administrador", "Técnico de soporte", "Usuario solicitante"]

    def __init__(
        self,
        usuario_repo: UsuarioRepository,
        bitacora_repo: BitacoraRepository,
        encolar_auditoria: Optional[Callable[[EntradaBitacora], None]] = None,
    ):
        self.usuario_repo = usuario_repo
        self.bitacora_repo = bitacora_repo
        self.encolar_auditoria = encolar_auditoria

    def listar_usuarios(self) -> List[Usuario]:
        return self.usuario_repo.listar_todos()

    def listar_tecnicos_activos(self) -> List[Usuario]:
        return [
            u for u in self.usuario_repo.listar_todos()
            if u.activo and u.rol in ("Técnico de soporte", "Administrador")
        ]

    def crear_usuario(
        self,
        username: str,
        nombre_completo: str,
        email: str,
        rol: str,
        password: str,
        usuario_autor: str = "Administrador",
    ) -> tuple[bool, str, Optional[Usuario]]:
        username = username.strip()
        nombre_completo = nombre_completo.strip()
        email = email.strip()

        if not username or not nombre_completo or not email or not password:
            return False, "Todos los campos del usuario son obligatorios.", None

        if rol not in self.ROLES_VALIDOS:
            return False, f"El rol '{rol}' no es válido.", None

        if self.usuario_repo.buscar_por_username(username):
            return False, f"El nombre de usuario '{username}' ya está registrado en Firestore.", None

        pwd_hash, salt = generar_hash_password(password)
        nuevo = Usuario(
            id="",
            username=username,
            nombre_completo=nombre_completo,
            email=email,
            rol=rol,
            password_hash=pwd_hash,
            salt=salt,
            password_visible=password,
            activo=True,
        )
        guardado = self.usuario_repo.guardar(nuevo)
        self._auditar(usuario_autor, "CREAR_USUARIO", f"Creado usuario {guardado.username} ({guardado.rol}).")
        return True, f"Usuario {guardado.username} registrado en Firestore.", guardado

    def cambiar_estado_usuario(self, user_id: str, activo: bool, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        u = self.usuario_repo.buscar_por_id(user_id)
        if not u:
            return False, "Usuario no encontrado."
        u.activo = activo
        self.usuario_repo.guardar(u)
        estado_txt = "Activado" if activo else "Desactivado"
        self._auditar(usuario_autor, "ESTADO_USUARIO", f"{estado_txt} usuario {u.username}.")
        return True, f"Usuario {u.username} actualizado ({estado_txt})."

    def actualizar_usuario(
        self,
        user_id: str,
        username: str,
        nombre_completo: str,
        email: str,
        rol: str,
        password_opcional: str = "",
        usuario_autor: str = "Administrador",
    ) -> tuple[bool, str]:
        u = self.usuario_repo.buscar_por_id(str(user_id))
        if not u:
            return False, "Usuario no encontrado."
        nuevo_user = username.strip()
        if not nuevo_user or not nombre_completo.strip() or not email.strip():
            return False, "Usuario, nombre y correo son obligatorios."
        existente = self.usuario_repo.buscar_por_username(nuevo_user)
        if existente and str(existente.id) != str(u.id):
            return False, f"El nombre de usuario '{nuevo_user}' ya pertenece a otra cuenta."
        u.username = nuevo_user
        u.nombre_completo = nombre_completo.strip()
        u.email = email.strip()
        if rol in self.ROLES_VALIDOS:
            u.rol = rol
        if password_opcional.strip():
            clave_nueva = password_opcional.strip()
            u.password_hash, u.salt = generar_hash_password(clave_nueva)
            u.password_visible = clave_nueva
        self.usuario_repo.guardar(u)
        self._auditar(usuario_autor, "EDITAR_USUARIO", f"Editado usuario {u.username} ({u.rol}).")
        return True, f"Usuario '{u.username}' actualizado correctamente."

    def eliminar_usuario(self, user_id: str, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        u = self.usuario_repo.buscar_por_id(str(user_id))
        if not u:
            return False, "Usuario no encontrado."
        if u.rol == "Administrador" and u.id == "1":
            return False, "No se puede eliminar la cuenta principal de Administrador."
        self.usuario_repo.db.eliminar_documento("usuarios", str(user_id))
        self._auditar(usuario_autor, "ELIMINAR_USUARIO", f"Eliminado usuario {u.username}.")
        return True, f"Usuario '{u.username}' eliminado."

    def _auditar(self, autor: str, accion: str, detalle: str) -> None:
        entrada = EntradaBitacora(
            id="",
            usuario=autor,
            rol="Administrador",
            modulo="Seguridad y Usuarios",
            accion=accion,
            detalle=detalle,
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)


class ActivoService:
    """CU-03: Registrar y mantener el inventario de activos tecnológicos."""

    TIPOS_VALIDOS = ["Servidor", "Red", "Estación de Trabajo", "Base de Datos", "Impresora", "Software"]
    CRITICIDADES_VALIDAS = ["Alta", "Media", "Baja"]

    def __init__(
        self,
        activo_repo: ActivoRepository,
        bitacora_repo: BitacoraRepository,
        encolar_auditoria: Optional[Callable[[EntradaBitacora], None]] = None,
    ):
        self.activo_repo = activo_repo
        self.bitacora_repo = bitacora_repo
        self.encolar_auditoria = encolar_auditoria

    def listar_activos(self, solo_activos: bool = False) -> List[ActivoTecnologico]:
        return self.activo_repo.listar_todos(solo_activos=solo_activos)

    def registrar_activo(
        self,
        nombre: str,
        tipo: str,
        ubicacion: str,
        criticidad: str,
        usuario_autor: str = "Administrador",
    ) -> tuple[bool, str, Optional[ActivoTecnologico]]:
        nombre = nombre.strip()
        ubicacion = ubicacion.strip()
        if not nombre or not ubicacion:
            return False, "El nombre y la ubicación del activo son obligatorios.", None

        if criticidad not in self.CRITICIDADES_VALIDAS:
            return False, "Criticidad no válida (use Alta, Media o Baja).", None

        nuevo = ActivoTecnologico(
            id="",
            codigo_inventario="",
            nombre=nombre,
            tipo=tipo if tipo in self.TIPOS_VALIDOS else "Estación de Trabajo",
            ubicacion=ubicacion,
            criticidad=criticidad,
            activo=True,
        )
        guardado = self.activo_repo.guardar(nuevo)
        entrada = EntradaBitacora(
            id="",
            usuario=usuario_autor,
            rol="Administrador",
            modulo="Inventario de Activos",
            accion="REGISTRAR_ACTIVO",
            detalle=f"Registrado activo {guardado.codigo_inventario} - {guardado.nombre} (Criticidad {guardado.criticidad}).",
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)
        return True, f"Activo {guardado.codigo_inventario} registrado en Firestore.", guardado

    def cambiar_estado_activo(self, activo_id: str, estado: bool) -> tuple[bool, str]:
        act = self.activo_repo.buscar_por_id(activo_id)
        if not act:
            return False, "Activo no encontrado."
        act.activo = estado
        self.activo_repo.guardar(act)
        return True, f"Activo {act.codigo_inventario} {'habilitado' if estado else 'deshabilitado'}."

    def actualizar_activo(
        self,
        activo_id: str,
        nombre: str,
        tipo: str,
        ubicacion: str,
        criticidad: str,
    ) -> tuple[bool, str]:
        act = self.activo_repo.buscar_por_id(str(activo_id))
        if not act:
            return False, "Activo no encontrado."
        if not nombre.strip() or not ubicacion.strip():
            return False, "Nombre y ubicación son obligatorios."
        act.nombre = nombre.strip()
        act.tipo = tipo if tipo in self.TIPOS_VALIDOS else act.tipo
        act.ubicacion = ubicacion.strip()
        act.criticidad = criticidad if criticidad in self.CRITICIDADES_VALIDAS else act.criticidad
        self.activo_repo.guardar(act)
        return True, f"Activo {act.codigo_inventario} actualizado."

    def eliminar_activo(self, activo_id: str) -> tuple[bool, str]:
        act = self.activo_repo.buscar_por_id(str(activo_id))
        if not act:
            return False, "Activo no encontrado."
        self.activo_repo.db.eliminar_documento("activos", str(activo_id))
        return True, f"Activo {act.codigo_inventario} eliminado."


class TicketService:
    """
    Servicio central para CU-04 (Registrar ticket), CU-05 (Asignar técnico),
    CU-06 (Actualizar estado y notas), CU-08 (Consultar y filtrar) y CU-09 (Métricas Dashboard).
    Protegido con Mutex para operaciones concurrentes provenientes del Servidor TCP Multihilo.
    """

    CATEGORIAS_VALIDAS = ["Hardware", "Software", "Redes", "Accesos y Cuentas", "Servidores"]
    ESTADOS_VALIDOS = ["Abierto", "Asignado", "En Proceso", "Resuelto", "Cerrado"]

    def __init__(
        self,
        ticket_repo: TicketRepository,
        activo_repo: ActivoRepository,
        usuario_repo: UsuarioRepository,
        historial_repo: HistorialRepository,
        bitacora_repo: BitacoraRepository,
        sla_service: SLAService,
        encolar_auditoria: Optional[Callable[[EntradaBitacora], None]] = None,
        notificar_ticket_critico: Optional[Callable[[Ticket], None]] = None,
    ):
        self.ticket_repo = ticket_repo
        self.activo_repo = activo_repo
        self.usuario_repo = usuario_repo
        self.historial_repo = historial_repo
        self.bitacora_repo = bitacora_repo
        self.sla_service = sla_service
        self.encolar_auditoria = encolar_auditoria
        self.notificar_ticket_critico = notificar_ticket_critico
        self._lock_tickets = threading.RLock()

    def listar_categorias_config(self, solo_activas: bool = False) -> List[Dict[str, Any]]:
        """Devuelve los tipos/categorías de ticket configurados por el Administrador en Firestore."""
        docs = self.ticket_repo.db.listar_coleccion("categorias_ticket")
        if not docs:
            docs = [
                {"id": str(i + 1), "nombre": nom, "descripcion": f"Categoría {nom}", "activo": True}
                for i, nom in enumerate(self.CATEGORIAS_VALIDAS)
            ]
        if solo_activas:
            docs = [d for d in docs if d.get("activo", True)]
        return sorted(docs, key=lambda d: int(str(d.get("id", "0"))) if str(d.get("id", "0")).isdigit() else 99)

    def listar_nombres_categorias_activas(self) -> List[str]:
        nombres = [d.get("nombre", "") for d in self.listar_categorias_config(solo_activas=True) if d.get("nombre")]
        return nombres or list(self.CATEGORIAS_VALIDAS)

    def guardar_tipo_ticket(
        self,
        nombre: str,
        descripcion: str,
        cat_id: Optional[str] = None,
        usuario_autor: str = "Administrador",
    ) -> tuple[bool, str]:
        nombre = (nombre or "").strip()
        descripcion = (descripcion or "").strip()
        if not nombre:
            return False, "El nombre del tipo de ticket es obligatorio."

        existentes = self.listar_categorias_config(solo_activas=False)
        if not cat_id:
            for c in existentes:
                if c.get("nombre", "").lower() == nombre.lower():
                    cat_id = str(c.get("id"))
                    break

        if not cat_id:
            num, _ = self.ticket_repo.db.siguiente_consecutivo("categorias_ticket", "CAT")
            cat_id = str(num)

        datos = {
            "id": str(cat_id),
            "nombre": nombre,
            "descripcion": descripcion or f"Solicitudes de {nombre}",
            "activo": True,
        }
        self.ticket_repo.db.guardar_documento("categorias_ticket", str(cat_id), datos)
        if nombre not in self.CATEGORIAS_VALIDAS:
            self.CATEGORIAS_VALIDAS.append(nombre)

        self._auditar(
            usuario=usuario_autor,
            rol="Administrador",
            accion="CONFIG_TIPO_TICKET",
            detalle=f"Tipo de ticket configurado: {nombre} ({descripcion})",
        )
        return True, f"Tipo de ticket '{nombre}' guardado correctamente."

    def cambiar_estado_tipo_ticket(self, cat_id: str, activo: bool, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        doc = self.ticket_repo.db.obtener_documento("categorias_ticket", str(cat_id))
        if not doc:
            return False, "Tipo de ticket no encontrado."
        doc["activo"] = activo
        self.ticket_repo.db.guardar_documento("categorias_ticket", str(cat_id), doc)
        self._auditar(
            usuario=usuario_autor,
            rol="Administrador",
            accion="ESTADO_TIPO_TICKET",
            detalle=f"Tipo de ticket '{doc.get('nombre')}' {'habilitado' if activo else 'deshabilitado'}.",
        )
        return True, f"Tipo de ticket '{doc.get('nombre')}' actualizado."

    def eliminar_tipo_ticket(self, cat_id: str, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        doc = self.ticket_repo.db.obtener_documento("categorias_ticket", str(cat_id))
        if not doc:
            return False, "Tipo de ticket no encontrado."
        nombre = doc.get("nombre", "")
        self.ticket_repo.db.eliminar_documento("categorias_ticket", str(cat_id))
        self._auditar(usuario_autor, "Administrador", "ELIMINAR_TIPO_TICKET", f"Eliminado tipo de ticket '{nombre}'.")
        return True, f"Tipo de ticket '{nombre}' eliminado."

    def editar_ticket_admin(
        self,
        ticket_id: str,
        titulo: str,
        categoria: str,
        prioridad: str,
        estado: str,
        notas_solucion: str,
        usuario_autor: str = "Administrador",
    ) -> tuple[bool, str]:
        with self._lock_tickets:
            ticket = self.ticket_repo.buscar_por_id(str(ticket_id))
            if not ticket:
                return False, "Ticket no encontrado."
            if titulo.strip():
                ticket.titulo = titulo.strip()
            if categoria.strip():
                ticket.categoria = categoria.strip()
            if prioridad in ("Crítica", "Alta", "Media", "Baja"):
                ticket.prioridad = prioridad
            if estado in self.ESTADOS_VALIDOS:
                ticket.estado = estado
                if estado in ("Resuelto", "Cerrado") and not ticket.fecha_cierre:
                    ticket.fecha_cierre = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ticket.notas_solucion = notas_solucion.strip()
            ticket.fecha_actualizacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.sla_service.evaluar_ticket(ticket)
            self.ticket_repo.actualizar(ticket)
        self._auditar(usuario_autor, "Administrador", "EDITAR_TICKET", f"Editado ticket {ticket.codigo}.")
        return True, f"Ticket {ticket.codigo} actualizado por Administrador."

    def eliminar_ticket(self, ticket_id: str, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        with self._lock_tickets:
            ticket = self.ticket_repo.buscar_por_id(str(ticket_id))
            if not ticket:
                return False, "Ticket no encontrado."
            codigo = ticket.codigo
            self.ticket_repo.db.eliminar_documento("tickets", str(ticket_id))
        self._auditar(usuario_autor, "Administrador", "ELIMINAR_TICKET", f"Eliminado ticket {codigo}.")
        return True, f"Ticket {codigo} eliminado."

    def vaciar_todos_los_tickets(self, usuario_autor: str = "Administrador") -> tuple[bool, str]:
        with self._lock_tickets:
            n = self.ticket_repo.db.vaciar_coleccion("tickets")
            self.ticket_repo.db.vaciar_coleccion("historial_tickets")
            self.ticket_repo.db.reiniciar_contador("tickets", 0)
        self._auditar(usuario_autor, "Administrador", "VACIAR_TICKETS", f"Eliminados {n} tickets.")
        return True, f"Se eliminaron todos los tickets ({n} registros)."

    def _seleccionar_tecnico_automatico(self) -> Optional[Usuario]:
        """
        Motor de Asignación Automática por Balanceo de Carga:
        Busca todos los usuarios activos con rol 'Técnico de soporte' y selecciona
        automáticamente al que tenga menor cantidad de tickets activos asignados.
        """
        tecnicos = [
            u for u in self.usuario_repo.listar_todos()
            if u.activo and u.rol == "Técnico de soporte"
        ]
        if not tecnicos:
            return None

        tickets_actuales = self.ticket_repo.listar_todos()
        carga_por_id: Dict[str, int] = {t.id: 0 for t in tecnicos}

        for tck in tickets_actuales:
            if tck.estado in ("Abierto", "Asignado", "En Proceso") and tck.tecnico_id in carga_por_id:
                carga_por_id[str(tck.tecnico_id)] += 1

        tecnicos.sort(key=lambda u: (carga_por_id.get(u.id, 0), int(u.id) if u.id.isdigit() else 99))
        return tecnicos[0]

    def registrar_ticket(
        self,
        titulo: str,
        descripcion: str,
        categoria: str,
        activo_id: str,
        solicitante_id: str,
        solicitante_nombre: str,
        impacto: str = "Medio",
        urgencia: str = "Media",
    ) -> tuple[bool, str, Optional[Ticket]]:
        """
        CU-04 + CU-05 Automático:
        Registra el ticket, calcula prioridad/SLA y lo ASIGNA AUTOMÁTICAMENTE
        al técnico de soporte con menor carga operativa.
        """
        titulo = (titulo or "").strip()
        descripcion = (descripcion or "").strip()
        categoria = (categoria or "").strip()

        if not titulo:
            return False, "El campo obligatorio 'Asunto' no puede estar vacío.", None
        if not descripcion:
            return False, "El campo obligatorio 'Descripción' no puede estar vacío.", None

        categorias_activas = self.listar_nombres_categorias_activas()
        if not categoria or (categoria not in categorias_activas and categoria not in self.CATEGORIAS_VALIDAS):
            categoria = categorias_activas[0] if categorias_activas else "Software"

        if len(titulo) > 150:
            return False, "El asunto excede la longitud máxima permitida (150 caracteres).", None

        activo = self.activo_repo.buscar_por_id(str(activo_id))
        if not activo or not activo.activo:
            return False, "El activo seleccionado no existe o se encuentra inactivo.", None

        with self._lock_tickets:
            prioridad = self.sla_service.calcular_prioridad_inicial(
                impacto=impacto,
                urgencia=urgencia,
                criticidad_activo=activo.criticidad,
            )
            tecnico_auto = self._seleccionar_tecnico_automatico()
            tec_id = tecnico_auto.id if tecnico_auto else None
            tec_nombre = tecnico_auto.nombre_completo if tecnico_auto else "En cola de asignación"
            estado_inicial = "Asignado" if tecnico_auto else "Abierto"

            ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            nuevo = Ticket(
                id="",
                codigo="",
                titulo=titulo,
                descripcion=descripcion,
                categoria=categoria,
                impacto=impacto,
                urgencia=urgencia,
                prioridad=prioridad,
                estado=estado_inicial,
                activo_id=activo.id,
                activo_nombre=f"{activo.codigo_inventario} - {activo.nombre}",
                activo_criticidad=activo.criticidad,
                solicitante_id=str(solicitante_id),
                solicitante_nombre=solicitante_nombre,
                tecnico_id=tec_id,
                tecnico_nombre=tec_nombre,
                notas_solucion="",
                fecha_creacion=ahora_str,
                fecha_actualizacion=ahora_str,
            )
            self.sla_service.evaluar_ticket(nuevo)
            creado = self.ticket_repo.crear_nuevo(nuevo)

            self.historial_repo.registrar_cambio(
                HistorialTicket(
                    id="",
                    ticket_id=creado.id,
                    ticket_codigo=creado.codigo,
                    estado_anterior="Nuevo",
                    estado_nuevo=estado_inicial,
                    usuario_responsable="Sistema (Asignación Automática)",
                    comentario=f"Asignado automáticamente por balanceo de carga a {tec_nombre} · Prioridad {creado.prioridad} (SLA: {creado.horas_limite_sla}h).",
                )
            )

        self._auditar(
            usuario=solicitante_nombre,
            rol="Usuario solicitante",
            accion="CREAR_TICKET",
            detalle=f"Ticket {creado.codigo} registrado ({creado.prioridad}) sobre {creado.activo_nombre}.",
        )

        # Si el ticket es de prioridad Crítica, despierta al hilo de alertas mediante threading.Condition
        if creado.prioridad == "Crítica" and self.notificar_ticket_critico:
            self.notificar_ticket_critico(creado)

        return (
            True,
            f"Ticket {creado.codigo} registrado ({creado.prioridad}) y asignado automáticamente a {creado.tecnico_nombre}.",
            creado,
        )

    def asignar_tecnico(
        self,
        ticket_id: str,
        tecnico_id: str,
        usuario_responsable: str,
    ) -> tuple[bool, str, Optional[Ticket]]:
        """CU-05: Asignar y derivar ticket a un técnico conservando el historial de estados."""
        with self._lock_tickets:
            ticket = self.ticket_repo.buscar_por_id(str(ticket_id))
            if not ticket:
                return False, "El ticket indicado no existe.", None

            tecnico = self.usuario_repo.buscar_por_id(str(tecnico_id))
            if not tecnico or not tecnico.activo:
                return False, "El técnico seleccionado no existe o está inactivo.", None

            estado_prev = ticket.estado
            ticket.tecnico_id = tecnico.id
            ticket.tecnico_nombre = tecnico.nombre_completo
            if ticket.estado == "Abierto":
                ticket.estado = "Asignado"
            ticket.fecha_actualizacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            self.sla_service.evaluar_ticket(ticket)
            self.ticket_repo.actualizar(ticket)

            self.historial_repo.registrar_cambio(
                HistorialTicket(
                    id="",
                    ticket_id=ticket.id,
                    ticket_codigo=ticket.codigo,
                    estado_anterior=estado_prev,
                    estado_nuevo=ticket.estado,
                    usuario_responsable=usuario_responsable,
                    comentario=f"Asignado al técnico {tecnico.nombre_completo}.",
                )
            )

        self._auditar(
            usuario=usuario_responsable,
            rol="Administrador / Soporte",
            accion="ASIGNAR_TICKET",
            detalle=f"Ticket {ticket.codigo} asignado a {tecnico.nombre_completo}.",
        )
        return True, f"Ticket {ticket.codigo} asignado a {tecnico.nombre_completo}.", ticket

    def actualizar_estado_ticket(
        self,
        ticket_id: str,
        nuevo_estado: str,
        notas_solucion: str,
        usuario_responsable: str,
    ) -> tuple[bool, str, Optional[Ticket]]:
        """CU-06: Actualizar estado y registrar notas de solución."""
        if nuevo_estado not in self.ESTADOS_VALIDOS:
            return False, f"El estado '{nuevo_estado}' no es válido.", None

        notas_clean = (notas_solucion or "").strip()
        if nuevo_estado in ("Resuelto", "Cerrado") and not notas_clean:
            return False, "Para marcar un ticket como Resuelto o Cerrado es obligatorio registrar la nota de solución.", None

        with self._lock_tickets:
            ticket = self.ticket_repo.buscar_por_id(str(ticket_id))
            if not ticket:
                return False, "Ticket no encontrado.", None

            estado_anterior = ticket.estado
            ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ticket.estado = nuevo_estado
            if notas_clean:
                ticket.notas_solucion = notas_clean
            ticket.fecha_actualizacion = ahora_str
            if nuevo_estado in ("Resuelto", "Cerrado"):
                ticket.fecha_cierre = ahora_str

            self.sla_service.evaluar_ticket(ticket)
            self.ticket_repo.actualizar(ticket)

            self.historial_repo.registrar_cambio(
                HistorialTicket(
                    id="",
                    ticket_id=ticket.id,
                    ticket_codigo=ticket.codigo,
                    estado_anterior=estado_anterior,
                    estado_nuevo=nuevo_estado,
                    usuario_responsable=usuario_responsable,
                    comentario=notas_clean or f"Cambio de estado a {nuevo_estado}",
                )
            )

        self._auditar(
            usuario=usuario_responsable,
            rol="Técnico / Admin",
            accion="ACTUALIZAR_ESTADO",
            detalle=f"Ticket {ticket.codigo}: {estado_anterior} -> {nuevo_estado}. Nota: {notas_clean[:80]}",
        )
        return True, f"Estado del ticket {ticket.codigo} actualizado a '{nuevo_estado}'.", ticket

    def consultar_tickets(
        self,
        texto_busqueda: str = "",
        estado: str = "Todos",
        prioridad: str = "Todas",
        categoria: str = "Todas",
        estado_sla: str = "Todos",
        solicitante_id: Optional[str] = None,
        tecnico_id: Optional[str] = None,
    ) -> List[Ticket]:
        """
        CU-08: Consultar, buscar y filtrar tickets.
        Recalcula en tiempo real el SLA de cada ticket (FA-01 de CU-07).
        """
        tickets = self.sla_service.recalcular_todos_los_tickets(persistir=False)
        resultado = []
        q = (texto_busqueda or "").strip().lower()

        for t in tickets:
            if solicitante_id and str(t.solicitante_id) != str(solicitante_id):
                continue
            if tecnico_id and str(t.tecnico_id) != str(tecnico_id):
                continue
            if estado and estado != "Todos" and t.estado != estado:
                continue
            if prioridad and prioridad != "Todas" and t.prioridad != prioridad:
                continue
            if categoria and categoria != "Todas" and t.categoria != categoria:
                continue
            if estado_sla and estado_sla != "Todos" and t.estado_sla != estado_sla:
                continue
            if q:
                texto_concat = f"{t.codigo} {t.titulo} {t.descripcion} {t.activo_nombre} {t.solicitante_nombre} {t.tecnico_nombre}".lower()
                if q not in texto_concat:
                    continue
            resultado.append(t)

        return resultado

    def obtener_historial_ticket(self, ticket_id: str) -> List[HistorialTicket]:
        return self.historial_repo.listar_por_ticket(ticket_id)

    def enviar_mensaje_chat(
        self,
        ticket_id: str,
        autor_nombre: str,
        autor_rol: str,
        mensaje: str,
    ) -> tuple[bool, str, Optional[MensajeChatTicket]]:
        texto = (mensaje or "").strip()
        if not texto:
            return False, "El mensaje no puede estar vacío.", None

        tid_str = str(ticket_id).strip()
        with self._lock_tickets:
            es_sesion_bot = tid_str.startswith("BOT_")
            ticket = None if es_sesion_bot else self.ticket_repo.buscar_por_id(tid_str)
            if not es_sesion_bot and not ticket:
                return False, "El ticket seleccionado no existe.", None

            if ticket and ticket.estado in ("Resuelto", "Cerrado"):
                return (
                    False,
                    f"El ticket {ticket.codigo} está {ticket.estado}. El chat solo está activo mientras el ticket se encuentra en atención.",
                    None,
                )

            codigo_tck = "AI-BOT" if es_sesion_bot else (ticket.codigo if ticket else "TCK")
            num, _ = self.ticket_repo.db.siguiente_consecutivo("mensajes_chat", "MSG")
            ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            nuevo_msg = MensajeChatTicket(
                id=str(num),
                ticket_id=tid_str,
                ticket_codigo=codigo_tck,
                autor_nombre=(autor_nombre or "Usuario").split("(")[0].strip(),
                autor_rol=autor_rol or "Usuario solicitante",
                mensaje=texto,
                fecha=ahora_str,
            )
            self.ticket_repo.db.guardar_documento("mensajes_chat", nuevo_msg.id, nuevo_msg.to_dict())

            # Si el técnico responde por chat y el ticket aún estaba Asignado/Abierto, pasa a En Proceso
            if ticket and autor_rol == "Técnico de soporte":
                if ticket.estado in ("Abierto", "Asignado"):
                    ticket.estado = "En Proceso"
                if not ticket.notas_solucion:
                    ticket.notas_solucion = texto
                ticket.fecha_actualizacion = ahora_str
                self.ticket_repo.actualizar(ticket)

        return True, "Mensaje enviado.", nuevo_msg

    def listar_mensajes_chat(self, ticket_id: str) -> List[MensajeChatTicket]:
        docs = self.ticket_repo.db.listar_coleccion("mensajes_chat")
        mensajes = [
            MensajeChatTicket.from_dict(d)
            for d in docs
            if str(d.get("ticket_id")) == str(ticket_id)
        ]
        mensajes.sort(key=lambda m: (int(m.id) if str(m.id).isdigit() else 0, m.fecha))
        return mensajes

    def vincular_sesion_bot_a_ticket(self, bot_session_id: str, ticket_id: str) -> int:
        """
        Transfiere el historial de mensajes de la sesión del AI Agent (`BOT_<user_id>`)
        al nuevo ticket creado al escalar a soporte técnico, para que el historial
        se conserve intacto y el técnico vea toda la conversación previa.
        """
        with self._lock_tickets:
            ticket = self.ticket_repo.buscar_por_id(str(ticket_id))
            if not ticket:
                return 0
            docs = self.ticket_repo.db.listar_coleccion("mensajes_chat")
            transferidos = 0
            for d in docs:
                if str(d.get("ticket_id")) == str(bot_session_id):
                    d_actualizado = dict(d)
                    d_actualizado["ticket_id"] = str(ticket.id)
                    d_actualizado["ticket_codigo"] = ticket.codigo
                    self.ticket_repo.db.guardar_documento("mensajes_chat", str(d["id"]), d_actualizado)
                    transferidos += 1
            return transferidos

    def limpiar_sesion_bot(self, bot_session_id: str) -> int:
        with self._lock_tickets:
            docs = self.ticket_repo.db.listar_coleccion("mensajes_chat")
            eliminados = 0
            for d in docs:
                if str(d.get("ticket_id")) == str(bot_session_id):
                    self.ticket_repo.db.eliminar_documento("mensajes_chat", str(d["id"]))
                    eliminados += 1
            return eliminados

    def calcular_metricas_dashboard(self, tickets_evaluados: Optional[List[Ticket]] = None) -> Dict[str, Any]:
        """
        CU-09: Calcula indicadores clave (KPIs), distribución por estado,
        incidentes por categoría, carga por técnico y lista priorizada de tickets críticos.
        """
        tickets = tickets_evaluados if tickets_evaluados is not None else self.sla_service.recalcular_todos_los_tickets()

        abiertos_proceso = sum(1 for t in tickets if t.estado in ("Abierto", "Asignado", "En Proceso"))
        cerrados_resueltos = sum(1 for t in tickets if t.estado in ("Resuelto", "Cerrado"))
        vencidos_sla = sum(1 for t in tickets if t.estado_sla == "Vencido")
        por_vencer_sla = sum(1 for t in tickets if t.estado_sla == "Por vencer")
        a_tiempo_sla = sum(1 for t in tickets if t.estado_sla == "A tiempo")

        total = len(tickets)
        cumplimiento_pct = round(((total - vencidos_sla) / total) * 100.0, 1) if total > 0 else 100.0

        dist_estado: Dict[str, int] = {}
        dist_categoria: Dict[str, int] = {}
        carga_tecnico: Dict[str, int] = {}

        for t in tickets:
            dist_estado[t.estado] = dist_estado.get(t.estado, 0) + 1
            dist_categoria[t.categoria] = dist_categoria.get(t.categoria, 0) + 1
            if t.estado not in ("Cerrado",):
                tec = t.tecnico_nombre or "Sin asignar"
                carga_tecnico[tec] = carga_tecnico.get(tec, 0) + 1

        # RN-04 de CU-09: Lista de tickets críticos pendientes ordenada por prioridad y cercanía al vencimiento SLA
        orden_prio = {"Crítica": 1, "Alta": 2, "Media": 3, "Baja": 4}
        pendientes = [t for t in tickets if t.estado not in ("Resuelto", "Cerrado")]
        pendientes.sort(key=lambda t: (orden_prio.get(t.prioridad, 9), -t.porcentaje_sla))

        return {
            "total_tickets": total,
            "tickets_abiertos": abiertos_proceso,
            "tickets_cerrados": cerrados_resueltos,
            "tickets_vencidos_sla": vencidos_sla,
            "tickets_por_vencer_sla": por_vencer_sla,
            "tickets_a_tiempo_sla": a_tiempo_sla,
            "cumplimiento_sla_pct": cumplimiento_pct,
            "distribucion_estado": dist_estado,
            "incidentes_por_categoria": dist_categoria,
            "carga_por_tecnico": carga_tecnico,
            "tickets_criticos_pendientes": [t.to_dict() for t in pendientes[:10]],
        }

    def _auditar(self, usuario: str, rol: str, accion: str, detalle: str) -> None:
        entrada = EntradaBitacora(
            id="",
            usuario=usuario,
            rol=rol,
            modulo="Gestión de Tickets",
            accion=accion,
            detalle=detalle,
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)
