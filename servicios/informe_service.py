"""
Capa de Lógica de Negocio - Servicio de Informes (CU-10 Modificado)
Arquitectura de Reportes en 2 Etapas (Texto Plano en Firestore -> PDF bajo demanda):
1. Al generar un reporte, NO se crean archivos binarios en la base de datos:
   toda la información del informe se estructura en TEXTO PLANO y se almacena
   como cadena de texto (String) en la colección `reportes_texto` de Firestore.
2. Al momento en que el usuario presiona "Descargar como PDF", el motor toma
   ese TEXTO PLANO almacenado en Firestore, interpreta sus bloques y lo renderiza
   a un documento PDF formal con portada, tablas estilizadas y gráficos usando ReportLab.
"""

import threading
from datetime import datetime
from typing import List, Optional, Dict, Any, Callable
from modelos.entidades import Ticket, ReporteTextoPlano, EntradaBitacora
from repositorios.repositorios import (
    ReporteTextoRepository,
    BitacoraRepository,
)
from servicios.sla_service import SLAService
from servicios.servicios_negocio import TicketService

from xml.sax.saxutils import escape

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        HRFlowable,
        PageBreak,
        KeepTogether,
    )
    from reportlab.graphics.shapes import Drawing, Rect, Line, String as RLString
    REPORTLAB_DISPONIBLE = True
except ImportError:
    REPORTLAB_DISPONIBLE = False


class InformeService:
    def __init__(
        self,
        ticket_service: TicketService,
        sla_service: SLAService,
        reporte_repo: ReporteTextoRepository,
        bitacora_repo: BitacoraRepository,
        encolar_auditoria: Optional[Callable[[EntradaBitacora], None]] = None,
    ):
        self.ticket_service = ticket_service
        self.sla_service = sla_service
        self.reporte_repo = reporte_repo
        self.bitacora_repo = bitacora_repo
        self.encolar_auditoria = encolar_auditoria
        self._semaforo_pdf = threading.Semaphore(2)  # Limita conversiones simultáneas TXT -> PDF

    def eliminar_reporte(self, reporte_id: str, usuario_autor: str = "Técnico de soporte") -> bool:
        rep = self.reporte_repo.buscar_por_id(str(reporte_id))
        codigo = rep.codigo_reporte if rep else f"ID-{reporte_id}"
        ok = self.reporte_repo.db.eliminar_documento("reportes_texto", str(reporte_id))
        if not self.reporte_repo.db.listar_coleccion("reportes_texto"):
            self.reporte_repo.db.reiniciar_contador("reportes", 0)
        entrada = EntradaBitacora(
            id="",
            usuario=usuario_autor,
            rol="Técnico / Admin",
            modulo="Informes (Texto Plano Firestore)",
            accion="ELIMINAR_REPORTE",
            detalle=f"Eliminado reporte {codigo} de Firebase Cloud Firestore.",
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)
        return ok

    def vaciar_reportes(self, usuario_autor: str = "Técnico de soporte") -> int:
        n = self.reporte_repo.db.vaciar_coleccion("reportes_texto")
        self.reporte_repo.db.reiniciar_contador("reportes", 0)
        entrada = EntradaBitacora(
            id="",
            usuario=usuario_autor,
            rol="Técnico / Admin",
            modulo="Informes (Texto Plano Firestore)",
            accion="VACIAR_REPORTES",
            detalle=f"Eliminados todos los reportes ({n} registros) de Firebase Cloud Firestore.",
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)
        return n

    # =========================================================================
    # ETAPA 1: GENERAR Y GUARDAR COMO TEXTO PLANO EN FIRESTORE (CERO ARCHIVOS)
    # =========================================================================

    def generar_y_guardar_en_texto_plano(
        self,
        fecha_inicio: str,
        fecha_fin: str,
        filtro_estado: str = "Todos",
        filtro_tecnico: str = "Todos",
        autor_nombre: str = "Administrador",
        rol_autor: str = "Administrador",
    ) -> tuple[bool, str, Optional[ReporteTextoPlano]]:
        """
        Compila los tickets del rango, construye el informe en TEXTO PLANO estructurado
        y lo guarda únicamente como texto dentro de Firebase Cloud Firestore.
        """
        if rol_autor not in ("Administrador", "Técnico de soporte"):
            return False, "No cuenta con permisos para generar informes técnicos.", None

        # FE-01: Validar rango de fechas
        try:
            dt_ini = datetime.strptime(fecha_inicio.strip(), "%Y-%m-%d")
            dt_fin = datetime.strptime(fecha_fin.strip(), "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        except ValueError:
            return False, "FE-01: Formato de fecha inválido. Utilice AAAA-MM-DD.", None

        if dt_fin < dt_ini:
            return False, "FE-01: La fecha final no puede ser anterior a la fecha inicial.", None

        todos = self.sla_service.recalcular_todos_los_tickets(persistir=False)
        filtrados: List[Ticket] = []

        for t in todos:
            try:
                dt_creacion = datetime.strptime(t.fecha_creacion, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                dt_creacion = datetime.now()

            if not (dt_ini <= dt_creacion <= dt_fin):
                continue
            if filtro_estado and filtro_estado != "Todos" and t.estado != filtro_estado:
                continue
            if filtro_tecnico and filtro_tecnico != "Todos" and t.tecnico_nombre != filtro_tecnico:
                continue
            filtrados.append(t)

        # FE-02 y RN-02: No generar reporte vacío si no hay datos en el rango
        if not filtrados:
            return False, "FE-02 / RN-02: No existen tickets registrados en el rango y filtros seleccionados.", None

        ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        texto_plano = self._construir_formato_texto_plano(
            tickets=filtrados,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            filtro_estado=filtro_estado,
            filtro_tecnico=filtro_tecnico,
            autor_nombre=autor_nombre,
            fecha_generacion=ahora_str,
        )

        reporte = ReporteTextoPlano(
            id="",
            codigo_reporte="",
            titulo=f"Informe Técnico de Incidentes ({fecha_inicio} a {fecha_fin})",
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            filtro_estado=filtro_estado,
            filtro_tecnico=filtro_tecnico,
            autor_nombre=autor_nombre,
            total_tickets=len(filtrados),
            contenido_texto_plano=texto_plano,
            fecha_generacion=ahora_str,
        )
        guardado = self.reporte_repo.guardar_reporte_texto(reporte)

        # Reemplazar el placeholder del código en el texto plano y actualizar en Firestore
        guardado.contenido_texto_plano = guardado.contenido_texto_plano.replace(
            "CODIGO_REPORTE: PENDIENTE", f"CODIGO_REPORTE: {guardado.codigo_reporte}"
        )
        self.reporte_repo.guardar_reporte_texto(guardado)

        # RN-05: Registrar en bitácora
        entrada = EntradaBitacora(
            id="",
            usuario=autor_nombre,
            rol=rol_autor,
            modulo="Informes (Texto Plano Firestore)",
            accion="GUARDAR_REPORTE_TEXTO_PLANO",
            detalle=f"Reporte {guardado.codigo_reporte} guardado en texto plano en Firestore ({len(filtrados)} tickets).",
            hilo_origen=threading.current_thread().name,
        )
        if self.encolar_auditoria:
            self.encolar_auditoria(entrada)
        else:
            self.bitacora_repo.registrar(entrada)

        return (
            True,
            f"Reporte {guardado.codigo_reporte} guardado como TEXTO PLANO en Firestore ({len(filtrados)} tickets).",
            guardado,
        )

    def _construir_formato_texto_plano(
        self,
        tickets: List[Ticket],
        fecha_inicio: str,
        fecha_fin: str,
        filtro_estado: str,
        filtro_tecnico: str,
        autor_nombre: str,
        fecha_generacion: str,
    ) -> str:
        """
        Genera la representación en TEXTO PLANO estructurado que se almacena en Firestore
        y que también sirve como fuente única de verdad para convertir a PDF al descargar.
        """
        total = len(tickets)
        a_tiempo = sum(1 for t in tickets if t.estado_sla == "A tiempo")
        por_vencer = sum(1 for t in tickets if t.estado_sla == "Por vencer")
        vencidos = sum(1 for t in tickets if t.estado_sla == "Vencido")
        cumplimiento = round(((total - vencidos) / total) * 100.0, 1) if total > 0 else 100.0

        por_categoria: Dict[str, int] = {}
        por_estado: Dict[str, int] = {}
        for t in tickets:
            por_categoria[t.categoria] = por_categoria.get(t.categoria, 0) + 1
            por_estado[t.estado] = por_estado.get(t.estado, 0) + 1

        lineas = [
            "================================================================================",
            "SERVICEDESK EXPRESS - INFORME TECNICO DE INCIDENTES Y SLA",
            "GESTION DE SERVICIOS TI · ACUERDOS DE NIVEL DE SERVICIO (SLA)",
            "================================================================================",
            "[METADATOS]",
            "CODIGO_REPORTE: PENDIENTE",
            f"FECHA_GENERACION: {fecha_generacion}",
            f"AUTOR_INFORME: {autor_nombre}",
            f"PERIODO_EVALUADO: {fecha_inicio} AL {fecha_fin}",
            f"FILTRO_ESTADO: {filtro_estado}",
            f"FILTRO_TECNICO: {filtro_tecnico}",
            "ALMACENAMIENTO_ORIGEN: Firebase Cloud Firestore (Coleccion reportes_texto - Texto Plano)",
            "",
            "[RESUMEN_EJECUTIVO_SLA]",
            f"TOTAL_TICKETS_INCLUIDOS: {total}",
            f"SLA_A_TIEMPO: {a_tiempo}",
            f"SLA_POR_VENCER: {por_vencer}",
            f"SLA_VENCIDOS: {vencidos}",
            f"INDICE_CUMPLIMIENTO_SLA: {cumplimiento}%",
            "",
            "[DISTRIBUCION_POR_ESTADO]",
        ]
        for est, cant in por_estado.items():
            lineas.append(f"ESTADO | {est} | {cant}")

        lineas.append("")
        lineas.append("[DISTRIBUCION_POR_CATEGORIA]")
        for cat, cant in por_categoria.items():
            lineas.append(f"CATEGORIA | {cat} | {cant}")

        lineas.append("")
        lineas.append("[TABLA_DETALLE_TICKETS]")
        lineas.append("CODIGO | TITULO | CATEGORIA | PRIORIDAD | ESTADO | ESTADO_SLA | HORAS_SLA | ACTIVO | TECNICO")
        lineas.append("--------------------------------------------------------------------------------")

        for t in tickets:
            titulo_limpio = t.titulo.replace("|", "/").replace("\n", " ")
            activo_limpio = t.activo_nombre.replace("|", "/")
            tecnico_limpio = (t.tecnico_nombre or "Sin asignar").replace("|", "/")
            horas_str = f"{t.horas_transcurridas:.1f}h / {t.horas_limite_sla:.0f}h ({t.porcentaje_sla:.0f}%)"
            lineas.append(
                f"{t.codigo} | {titulo_limpio} | {t.categoria} | {t.prioridad} | {t.estado} | "
                f"{t.estado_sla} | {horas_str} | {activo_limpio} | {tecnico_limpio}"
            )

        lineas.append("")
        lineas.append("[BITACORA_NOTAS_DE_SOLUCION]")
        for t in tickets:
            nota = (t.notas_solucion or "Sin nota registrada aún.").replace("\n", " ")
            lineas.append(f"NOTA | {t.codigo} | {t.estado} | {nota}")

        lineas.append("================================================================================")
        lineas.append("FIN DEL REPORTE EN TEXTO PLANO (LISTO PARA RENDERIZAR A PDF CON REPORTLAB)")
        lineas.append("================================================================================")
        return "\n".join(lineas)

    def listar_reportes_texto_plano(self) -> List[ReporteTextoPlano]:
        return self.reporte_repo.listar_todos()

    def obtener_reporte_por_id(self, reporte_id: str) -> Optional[ReporteTextoPlano]:
        return self.reporte_repo.buscar_por_id(reporte_id)

    # =========================================================================
    # ETAPA 2: PARSEAR EL TEXTO PLANO Y CONVERTIRLO A PDF CON FORMATO AL DESCARGAR
    # =========================================================================

    def parsear_texto_plano(self, texto_plano: str) -> Dict[str, Any]:
        """
        Analiza el contenido en texto plano almacenado en Firestore para reconstruir
        la estructura de metadatos, indicadores KPI, distribuciones y filas de tabla
        que ReportLab necesita para maquetar el PDF con diseño ejecutivo.
        """
        datos: Dict[str, Any] = {
            "metadatos": {},
            "resumen": {},
            "estados": [],
            "categorias": [],
            "filas_tickets": [],
            "notas": [],
        }
        seccion_actual = ""

        for linea_raw in texto_plano.splitlines():
            linea = linea_raw.strip()
            if not linea or linea.startswith("====") or linea.startswith("----"):
                continue
            if linea.startswith("[") and linea.endswith("]"):
                seccion_actual = linea[1:-1]
                continue

            if seccion_actual == "METADATOS" and ":" in linea:
                k, v = linea.split(":", 1)
                datos["metadatos"][k.strip()] = v.strip()
            elif seccion_actual == "RESUMEN_EJECUTIVO_SLA" and ":" in linea:
                k, v = linea.split(":", 1)
                datos["resumen"][k.strip()] = v.strip()
            elif seccion_actual == "DISTRIBUCION_POR_ESTADO" and linea.startswith("ESTADO |"):
                partes = [p.strip() for p in linea.split("|")]
                if len(partes) >= 3:
                    datos["estados"].append((partes[1], int(partes[2]) if partes[2].isdigit() else 0))
            elif seccion_actual == "DISTRIBUCION_POR_CATEGORIA" and linea.startswith("CATEGORIA |"):
                partes = [p.strip() for p in linea.split("|")]
                if len(partes) >= 3:
                    datos["categorias"].append((partes[1], int(partes[2]) if partes[2].isdigit() else 0))
            elif seccion_actual == "TABLA_DETALLE_TICKETS" and not linea.startswith("CODIGO |"):
                partes = [p.strip() for p in linea.split("|")]
                if len(partes) >= 9:
                    datos["filas_tickets"].append(partes[:9])
            elif seccion_actual == "BITACORA_NOTAS_DE_SOLUCION" and linea.startswith("NOTA |"):
                partes = [p.strip() for p in linea.split("|", 3)]
                if len(partes) >= 4:
                    datos["notas"].append((partes[1], partes[2], partes[3]))

        return datos

    def convertir_texto_plano_a_pdf(
        self,
        texto_plano: str,
        ruta_destino_pdf: str,
        usuario_descarga: str = "Administrador",
    ) -> tuple[bool, str]:
        """
        Toma el reporte en TEXTO PLANO y lo convierte en un archivo PDF formal
        con su formato visual (portada/encabezado, tarjetas KPI, gráficos y tablas con colores SLA).
        """
        if not texto_plano or not texto_plano.strip():
            return False, "El texto plano del reporte está vacío."

        with self._semaforo_pdf:
            try:
                estructura = self.parsear_texto_plano(texto_plano)
                if REPORTLAB_DISPONIBLE:
                    self._renderizar_pdf_con_reportlab(estructura, ruta_destino_pdf)
                else:
                    self._renderizar_pdf_nativo_fallback(texto_plano, ruta_destino_pdf)

                cod_rep = estructura.get("metadatos", {}).get("CODIGO_REPORTE", "REP")
                entrada = EntradaBitacora(
                    id="",
                    usuario=usuario_descarga,
                    rol="Administrador",
                    modulo="Informes (Conversión TXT -> PDF)",
                    accion="CONVERTIR_TEXTO_A_PDF",
                    detalle=f"Reporte {cod_rep} convertido de Texto Plano a PDF en '{ruta_destino_pdf}'.",
                    hilo_origen=threading.current_thread().name,
                )
                if self.encolar_auditoria:
                    self.encolar_auditoria(entrada)
                else:
                    self.bitacora_repo.registrar(entrada)

                return True, f"Texto plano convertido exitosamente a PDF con formato en:\n{ruta_destino_pdf}"
            except PermissionError:
                return False, "FE-03: Error de escritura. Verifique permisos o que el archivo PDF no esté abierto."
            except Exception as exc:
                return False, f"FE-04: Error al convertir el texto plano a PDF: {exc}"

    @staticmethod
    def _es_nota_poco_informativa(nota: str) -> bool:
        limpia = (nota or "").strip().lower()
        if len(limpia) < 4:
            return True
        frases_vacias = {
            "sin nota registrada aún.",
            "sin nota registrada aun.",
            "nada",
            "pues nada",
            "ninguna",
            "ninguno",
            "n/a",
            "na",
            "ok",
            "listo",
            "sin comentarios",
            "sin observaciones",
        }
        return limpia in frases_vacias

    @staticmethod
    def _crear_canvas_numerado(codigo_reporte: str, fecha_emision: str = ""):
        fecha_corta = (fecha_emision or "").split(" ")[0] or datetime.now().strftime("%Y-%m-%d")

        class _CanvasInstitucional(canvas.Canvas):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._estados_paginas: List[dict] = []

            def showPage(self):
                self._estados_paginas.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                total_paginas = len(self._estados_paginas)
                for estado in self._estados_paginas:
                    self.__dict__.update(estado)
                    self._dibujar_marco_pagina(total_paginas)
                    super().showPage()
                super().save()

            def _dibujar_marco_pagina(self, total_paginas: int) -> None:
                pagina_actual = self.getPageNumber()
                ancho, alto = A4
                margen = 15 * mm

                self.saveState()

                # Marco exterior fino de página (estilo formato institucional DAFP / MinSalud)
                self.setStrokeColor(colors.HexColor("#475569"))
                self.setLineWidth(0.6)
                self.rect(10 * mm, 10 * mm, ancho - 20 * mm, alto - 20 * mm, stroke=1, fill=0)

                # Encabezado institucional repetido en TODAS las páginas
                y_top = alto - 27 * mm
                # Emblema circular izquierdo + caja redondeada de entidad
                cx = margen + 7.5 * mm
                cy = y_top + 7.5 * mm
                self.setStrokeColor(colors.HexColor("#1E3A8A"))
                self.setFillColor(colors.HexColor("#1E3A8A"))
                self.circle(cx, cy, 6.8 * mm, stroke=1, fill=1)
                self.setFillColor(colors.white)
                self.circle(cx, cy, 4.8 * mm, stroke=0, fill=1)
                self.setFillColor(colors.HexColor("#1E3A8A"))
                self.setFont("Helvetica-Bold", 7)
                self.drawCentredString(cx, cy - 2.2, "SD")

                # Caja con bordes redondeados junto al emblema
                x_caja = margen + 16.5 * mm
                self.setStrokeColor(colors.HexColor("#334155"))
                self.setLineWidth(0.9)
                self.roundRect(x_caja, y_top + 1 * mm, 64 * mm, 13 * mm, 2.5 * mm, stroke=1, fill=0)
                self.setFillColor(colors.HexColor("#0F172A"))
                self.setFont("Helvetica-Bold", 8.5)
                self.drawString(x_caja + 3 * mm, y_top + 9.2 * mm, "ServiceDesk Express")
                self.setFont("Helvetica-Bold", 7.2)
                self.drawString(x_caja + 3 * mm, y_top + 5.6 * mm, "GESTIÓN DE SERVICIOS TI y SLA")
                self.setFont("Helvetica", 6.8)
                self.setFillColor(colors.HexColor("#475569"))
                self.drawString(x_caja + 3 * mm, y_top + 2.3 * mm, "Mesa de Ayuda y Soporte Técnico")

                # Título formal a la derecha del encabezado
                x_titulo_centro = x_caja + 64 * mm + ((ancho - margen) - (x_caja + 64 * mm)) / 2.0
                self.setFillColor(colors.HexColor("#1E3A8A"))
                self.setFont("Times-Bold", 11.5)
                self.drawCentredString(x_titulo_centro, y_top + 8.0 * mm, "INFORME TÉCNICO DE INCIDENTES")
                self.drawCentredString(x_titulo_centro, y_top + 3.2 * mm, "Y CUMPLIMIENTO SLA")

                # Pie de página institucional en todas las páginas
                y_pie_1 = 16.5 * mm
                y_pie_2 = 13.2 * mm
                self.setFillColor(colors.HexColor("#0F172A"))
                self.setFont("Helvetica-Oblique", 7.2)
                self.drawString(margen + 2 * mm, y_pie_1, f"Código: {codigo_reporte}")
                self.drawString(margen + 2 * mm, y_pie_2, f"Fecha: {fecha_corta}")

                self.drawCentredString(
                    ancho / 2.0,
                    y_pie_1,
                    "Copia Controlada: Documento generado desde Firebase Cloud Firestore (reportes_texto)",
                )
                self.drawCentredString(
                    ancho / 2.0,
                    y_pie_2,
                    "La versión vigente reposa en la base de datos central de ServiceDesk Express",
                )

                self.setFont("Helvetica-Bold", 7.8)
                self.drawRightString(ancho - margen - 2 * mm, y_pie_1, f"Página {pagina_actual} de {total_paginas}")
                self.restoreState()

        return _CanvasInstitucional

    def _renderizar_pdf_con_reportlab(self, estructura: Dict[str, Any], ruta_destino_pdf: str) -> None:
        """
        Maqueta el PDF con la estructura visual de informe formal de auditoría/control
        (tablas reticulares con bordes completos, bloques sombreados y encabezado institucional
        en cada página), conservando íntegramente el contenido del reporte de ServiceDesk Express.
        """
        meta = estructura.get("metadatos", {})
        resumen = estructura.get("resumen", {})
        cod_rep = meta.get("CODIGO_REPORTE", "REP-0001")
        fecha_gen = meta.get("FECHA_GENERACION", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        fecha_corta = fecha_gen.split(" ")[0] if fecha_gen else datetime.now().strftime("%Y-%m-%d")
        partes_fecha = fecha_corta.split("-") if "-" in fecha_corta else ["2026", "01", "01"]
        anio_em = partes_fecha[0] if len(partes_fecha) > 0 else "2026"
        mes_em = partes_fecha[1] if len(partes_fecha) > 1 else "01"
        dia_em = partes_fecha[2] if len(partes_fecha) > 2 else "01"

        periodo_str = meta.get("PERIODO_EVALUADO", "—")
        if " AL " in periodo_str:
            p_desde, p_hasta = [p.strip() for p in periodo_str.split(" AL ", 1)]
        else:
            p_desde, p_hasta = periodo_str, periodo_str

        autor = meta.get("AUTOR_INFORME", "Administrador")
        filtro_est = meta.get("FILTRO_ESTADO", "Todos")
        filtro_tec = meta.get("FILTRO_TECNICO", "Todos")
        origen_db = meta.get("ALMACENAMIENTO_ORIGEN", "Firebase Cloud Firestore (reportes_texto)")

        # Colores sobrios de plantilla formal de auditoría
        C_HEADER_FILL = colors.HexColor("#E6ECF5")
        C_SUBHEADER_FILL = colors.HexColor("#F1F5F9")
        C_GRID = colors.HexColor("#1E293B")
        C_TEXT = colors.HexColor("#0F172A")
        C_MUTED = colors.HexColor("#334155")

        ancho_util = 180 * mm  # A4 (210mm) - 15mm izq - 15mm der

        doc = SimpleDocTemplate(
            ruta_destino_pdf,
            pagesize=A4,
            rightMargin=15 * mm,
            leftMargin=15 * mm,
            topMargin=31 * mm,
            bottomMargin=22 * mm,
            title=f"Informe Técnico {cod_rep} - ServiceDesk Express",
            author=autor,
        )
        styles = getSampleStyleSheet()

        st_cell = ParagraphStyle(
            "GridCell",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.2,
            leading=10.5,
            textColor=C_TEXT,
        )
        st_cell_justify = ParagraphStyle(
            "GridCellJustify",
            parent=st_cell,
            alignment=4,
        )
        st_cell_center = ParagraphStyle(
            "GridCellCenter",
            parent=st_cell,
            alignment=1,
        )
        st_cell_bold = ParagraphStyle(
            "GridCellBold",
            parent=st_cell,
            fontName="Helvetica-Bold",
        )
        st_cell_bold_center = ParagraphStyle(
            "GridCellBoldCenter",
            parent=st_cell_bold,
            alignment=1,
        )
        st_banner = ParagraphStyle(
            "BannerTitle",
            parent=st_cell_bold_center,
            fontSize=9.2,
            leading=12,
        )

        def _banner_sombreado(titulo: str, alto_min: float = 9 * mm) -> Table:
            t = Table([[Paragraph(escape(titulo.upper()), st_banner)]], colWidths=[ancho_util], rowHeights=[alto_min])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), C_HEADER_FILL),
                        ("BOX", (0, 0), (-1, -1), 0.7, C_GRID),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ]
                )
            )
            return t

        elementos = []

        # =====================================================================
        # 1. FRANJA SUPERIOR: CÓDIGO DE REPORTE Y FECHA DE EMISIÓN (DÍA/MES/AÑO)
        # =====================================================================
        t_top = Table(
            [
                [
                    Paragraph("<b>REPORTE No.</b>", st_cell_bold_center),
                    Paragraph(escape(cod_rep), st_cell_center),
                    Paragraph("<b>FECHA DE EMISIÓN<br/>DEL INFORME</b>", st_cell_bold_center),
                    Paragraph("<b>Día:</b>", st_cell_bold_center),
                    Paragraph(escape(dia_em), st_cell_center),
                    Paragraph("<b>Mes:</b>", st_cell_bold_center),
                    Paragraph(escape(mes_em), st_cell_center),
                    Paragraph("<b>Año:</b>", st_cell_bold_center),
                    Paragraph(escape(anio_em), st_cell_center),
                ]
            ],
            colWidths=[28 * mm, 34 * mm, 38 * mm, 12 * mm, 14 * mm, 12 * mm, 14 * mm, 12 * mm, 16 * mm],
        )
        t_top.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("BACKGROUND", (0, 0), (0, 0), C_HEADER_FILL),
                    ("BACKGROUND", (2, 0), (2, 0), C_HEADER_FILL),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elementos.append(t_top)
        elementos.append(Spacer(1, 3.5 * mm))

        # =====================================================================
        # 2. FICHA TÉCNICA Y METADATOS DEL INFORME (TABLA RETICULAR 2 COLUMNAS)
        # =====================================================================
        estados_lista = estructura.get("estados", [])
        cats_lista = estructura.get("categorias", [])
        resumen_estados_str = ", ".join(f"{e}: {c}" for e, c in estados_lista) if estados_lista else "Sin registros"
        resumen_cats_str = ", ".join(f"{cat}: {c}" for cat, c in cats_lista) if cats_lista else "Sin registros"

        filas_ficha = [
            [
                Paragraph("<b>Proceso(s) Evaluado(s):</b>", st_cell_bold),
                Paragraph("Gestión de Incidentes, Solicitudes de Soporte TI y Cumplimiento SLA", st_cell),
            ],
            [
                Paragraph("<b>Plataforma / Origen de Datos:</b>", st_cell_bold),
                Paragraph(escape(origen_db), st_cell),
            ],
            [
                Paragraph("<b>Responsable / Autor del Informe:</b>", st_cell_bold),
                Paragraph(escape(autor), st_cell),
            ],
            [
                Paragraph("<b>Objetivo del Informe:</b>", st_cell_bold),
                Paragraph(
                    "Consolidar la operación de soporte técnico atendida en ServiceDesk Express durante el "
                    "periodo evaluado, verificando el cumplimiento de los Acuerdos de Nivel de Servicio (SLA), "
                    "la distribución por estado y categoría, el detalle individual de tickets y la trazabilidad "
                    "de las notas técnicas de solución registradas.",
                    st_cell_justify,
                ),
            ],
            [
                Paragraph("<b>Filtros de Consulta Aplicados:</b>", st_cell_bold),
                Paragraph(f"<b>Estado:</b> {escape(filtro_est)} &nbsp;&nbsp;|&nbsp;&nbsp; <b>Técnico:</b> {escape(filtro_tec)}", st_cell),
            ],
            [
                Paragraph("<b>Criterios y Distribución del Periodo:</b>", st_cell_bold),
                Paragraph(
                    f"<b>Distribución por Estado:</b> {escape(resumen_estados_str)}.<br/>"
                    f"<b>Distribución por Categoría:</b> {escape(resumen_cats_str)}.",
                    st_cell_justify,
                ),
            ],
        ]
        t_ficha = Table(filas_ficha, colWidths=[56 * mm, 124 * mm])
        t_ficha.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elementos.append(t_ficha)
        elementos.append(Spacer(1, 3.5 * mm))

        # =====================================================================
        # 3. CUADROS DE PERIODO EVALUADO Y RESUMEN EJECUTIVO SLA
        # =====================================================================
        total_t = resumen.get("TOTAL_TICKETS_INCLUIDOS", "0")
        sla_ok = resumen.get("SLA_A_TIEMPO", "0")
        sla_warn = resumen.get("SLA_POR_VENCER", "0")
        sla_late = resumen.get("SLA_VENCIDOS", "0")
        sla_pct = resumen.get("INDICE_CUMPLIMIENTO_SLA", "100.0%")

        t_periodo_kpi = Table(
            [
                [
                    Paragraph("<b>Periodo Evaluado</b>", st_cell_bold_center),
                    "",
                    Paragraph("<b>Indicadores de Cumplimiento SLA</b>", st_cell_bold_center),
                    "",
                    "",
                    "",
                    "",
                ],
                [
                    Paragraph("<b>Desde</b>", st_cell_bold_center),
                    Paragraph("<b>Hasta</b>", st_cell_bold_center),
                    Paragraph("<b>Total Tickets</b>", st_cell_bold_center),
                    Paragraph("<b>A Tiempo</b>", st_cell_bold_center),
                    Paragraph("<b>Por Vencer</b>", st_cell_bold_center),
                    Paragraph("<b>Vencidos</b>", st_cell_bold_center),
                    Paragraph("<b>Cumplimiento</b>", st_cell_bold_center),
                ],
                [
                    Paragraph(escape(p_desde), st_cell_center),
                    Paragraph(escape(p_hasta), st_cell_center),
                    Paragraph(f"<b>{escape(str(total_t))}</b>", st_cell_bold_center),
                    Paragraph(escape(str(sla_ok)), st_cell_center),
                    Paragraph(escape(str(sla_warn)), st_cell_center),
                    Paragraph(escape(str(sla_late)), st_cell_center),
                    Paragraph(f"<b>{escape(str(sla_pct))}</b>", st_cell_bold_center),
                ],
            ],
            colWidths=[25 * mm, 25 * mm, 26 * mm, 25 * mm, 25 * mm, 25 * mm, 29 * mm],
        )
        t_periodo_kpi.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("SPAN", (0, 0), (1, 0)),
                    ("SPAN", (2, 0), (6, 0)),
                    ("BACKGROUND", (0, 0), (-1, 0), C_HEADER_FILL),
                    ("BACKGROUND", (0, 1), (-1, 1), C_SUBHEADER_FILL),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        elementos.append(t_periodo_kpi)
        elementos.append(Spacer(1, 3 * mm))

        # Cuadro de responsables / metadatos de generación (3 columnas como en la plantilla DAFP)
        t_resp = Table(
            [
                [
                    Paragraph("<b>Responsable de Emisión</b>", st_cell_bold_center),
                    Paragraph("<b>Fecha y Hora de Generación</b>", st_cell_bold_center),
                    Paragraph("<b>Filtros Activos en el Reporte</b>", st_cell_bold_center),
                ],
                [
                    Paragraph(escape(autor), st_cell_center),
                    Paragraph(escape(fecha_gen), st_cell_center),
                    Paragraph(f"Estado: {escape(filtro_est)} · Técnico: {escape(filtro_tec)}", st_cell_center),
                ],
            ],
            colWidths=[60 * mm, 60 * mm, 60 * mm],
        )
        t_resp.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("BACKGROUND", (0, 0), (-1, 0), C_HEADER_FILL),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        elementos.append(t_resp)
        elementos.append(Spacer(1, 4.5 * mm))

        # =====================================================================
        # 4. TABLA PRINCIPAL RETICULAR: DETALLE DE TICKETS Y NOTAS DE SOLUCIÓN
        #    (Estructura visual de 4 columnas con bordes completos tipo DAFP)
        # =====================================================================
        elementos.append(_banner_sombreado("DETALLE DE TICKETS EVALUADOS Y TRAZABILIDAD DE SOLUCIÓN"))
        elementos.append(Spacer(1, 2.5 * mm))

        mapa_notas: Dict[str, str] = {}
        for cod_n, _est_n, txt_n in estructura.get("notas", []):
            mapa_notas[cod_n] = txt_n

        filas_matriz = [
            [
                Paragraph("<b>Descripción del Ticket, Activo Afectado<br/>y Tiempos de Atención</b>", st_cell_bold_center),
                Paragraph("<b>Categoría /<br/>Prioridad</b>", st_cell_bold_center),
                Paragraph("<b>Estado<br/>y SLA</b>", st_cell_bold_center),
                Paragraph("<b>Técnico Asignado y<br/>Nota Técnica de Solución</b>", st_cell_bold_center),
            ],
            [
                Paragraph(
                    f"<b>Proceso:</b> Soporte Técnico ServiceDesk Express · Periodo {escape(p_desde)} al {escape(p_hasta)}",
                    st_cell_bold,
                ),
                "",
                "",
                "",
            ],
        ]

        for fila in estructura.get("filas_tickets", []):
            cod, tit, cat, prio, est, sla, hrs, act, tec = fila
            nota_t = mapa_notas.get(cod, "Sin nota registrada aún.")

            col_1 = Paragraph(
                f"<b>{escape(cod)} — {escape(tit)}</b><br/><br/>"
                f"<b>Activo / Equipo:</b> {escape(act)}<br/>"
                f"<b>Tiempo SLA registrado:</b> {escape(hrs)}",
                st_cell_justify,
            )
            col_2 = Paragraph(
                f"<b>{escape(cat)}</b><br/><br/>Prioridad:<br/>{escape(prio)}",
                st_cell_center,
            )
            col_3 = Paragraph(
                f"<b>{escape(est)}</b><br/><br/>SLA:<br/><b>{escape(sla)}</b>",
                st_cell_center,
            )
            col_4 = Paragraph(
                f"<b>Técnico:</b> {escape(tec)}<br/><br/>"
                f"<b>Nota de solución:</b><br/>{escape(nota_t)}",
                st_cell_justify,
            )
            filas_matriz.append([col_1, col_2, col_3, col_4])

        t_matriz = Table(
            filas_matriz,
            colWidths=[68 * mm, 28 * mm, 24 * mm, 60 * mm],
            repeatRows=1,
        )
        t_matriz.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("BACKGROUND", (0, 0), (-1, 0), C_HEADER_FILL),
                    ("SPAN", (0, 1), (-1, 1)),
                    ("BACKGROUND", (0, 1), (-1, 1), C_SUBHEADER_FILL),
                    ("VALIGN", (0, 0), (3, 1), "MIDDLE"),
                    ("VALIGN", (0, 2), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elementos.append(t_matriz)
        elementos.append(Spacer(1, 5 * mm))

        # =====================================================================
        # 5. CUADRO DE CONCLUSIONES / RESUMEN DE DISTRIBUCIÓN Y APROBACIÓN
        # =====================================================================
        bloque_cierre = []
        bloque_cierre.append(_banner_sombreado("RESUMEN DE DISTRIBUCIÓN Y OBSERVACIONES DEL PERIODO", alto_min=8.5 * mm))

        codigos_sin_nota = [
            cod_n for cod_n, _e, txt_n in estructura.get("notas", []) if self._es_nota_poco_informativa(txt_n)
        ]
        obs_notas = (
            f"Todos los tickets del periodo ({total_t}) cuentan con nota técnica de solución documentada."
            if not codigos_sin_nota
            else (
                f"Se identificaron {len(codigos_sin_nota)} ticket(s) sin diagnóstico o nota técnica detallada "
                f"({', '.join(codigos_sin_nota)}). Se conserva su texto original tal como reposa en Firestore."
            )
        )

        t_conclusiones = Table(
            [
                [
                    Paragraph("<b>Resumen de Cumplimiento SLA</b>", st_cell_bold),
                    Paragraph(
                        f"Total evaluados: <b>{escape(str(total_t))}</b> &nbsp;|&nbsp; "
                        f"A tiempo: <b>{escape(str(sla_ok))}</b> &nbsp;|&nbsp; "
                        f"Por vencer: <b>{escape(str(sla_warn))}</b> &nbsp;|&nbsp; "
                        f"Vencidos: <b>{escape(str(sla_late))}</b> &nbsp;|&nbsp; "
                        f"Índice de cumplimiento: <b>{escape(str(sla_pct))}</b>.",
                        st_cell_justify,
                    ),
                ],
                [
                    Paragraph("<b>Distribución por Estado y Categoría</b>", st_cell_bold),
                    Paragraph(
                        f"<b>Por Estado:</b> {escape(resumen_estados_str)}.<br/>"
                        f"<b>Por Categoría:</b> {escape(resumen_cats_str)}.",
                        st_cell_justify,
                    ),
                ],
                [
                    Paragraph("<b>Trazabilidad de Notas de Solución</b>", st_cell_bold),
                    Paragraph(escape(obs_notas), st_cell_justify),
                ],
            ],
            colWidths=[48 * mm, 132 * mm],
        )
        t_conclusiones.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        bloque_cierre.append(t_conclusiones)
        bloque_cierre.append(Spacer(1, 5 * mm))

        # Tabla final de Aprobación / Firmas (como en la última página del documento guía)
        bloque_cierre.append(_banner_sombreado("APROBACIÓN Y CONTROL DEL INFORME TÉCNICO", alto_min=8.5 * mm))
        t_firmas = Table(
            [
                [
                    Paragraph("<b>Nombre Completo</b>", st_cell_bold_center),
                    Paragraph("<b>Responsabilidad</b>", st_cell_bold_center),
                    Paragraph("<b>Fecha / Firma</b>", st_cell_bold_center),
                ],
                [
                    Paragraph(escape(autor), st_cell_center),
                    Paragraph("Elaboración del Informe · Soporte Técnico TI", st_cell_center),
                    Paragraph(escape(fecha_corta), st_cell_center),
                ],
                [
                    Paragraph("Coordinación ServiceDesk Express", st_cell_center),
                    Paragraph("Revisión y Control de Nivel de Servicio (SLA)", st_cell_center),
                    Paragraph("", st_cell_center),
                ],
            ],
            colWidths=[60 * mm, 72 * mm, 48 * mm],
        )
        t_firmas.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.6, C_GRID),
                    ("BACKGROUND", (0, 0), (-1, 0), C_SUBHEADER_FILL),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        bloque_cierre.append(t_firmas)
        elementos.append(KeepTogether(bloque_cierre))

        doc.build(elementos, canvasmaker=self._crear_canvas_numerado(cod_rep, fecha_gen))

    def _renderizar_pdf_nativo_fallback(self, texto_plano: str, ruta_destino_pdf: str) -> None:
        """
        Generador PDF 100% Python estándar (sin dependencias externas) como respaldo
        si ReportLab aún no está instalado en el entorno.
        """
        lineas = texto_plano.splitlines()
        contenido_stream = ["BT", "/F1 9 Tf", "36 756 Td", "11 TL"]
        for linea in lineas[:62]:
            segura = (
                linea.encode("ascii", "replace")
                .decode("ascii")
                .replace("\\", "\\\\")
                .replace("(", "\\(")
                .replace(")", "\\)")
            )
            contenido_stream.append(f"({segura}) Tj T*")
        contenido_stream.append("ET")
        stream_bytes = "\n".join(contenido_stream).encode("latin-1")

        objetos = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
            b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
            f"5 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin-1") + stream_bytes + b"\nendstream endobj\n",
        ]

        pdf_bytes = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objetos:
            offsets.append(len(pdf_bytes))
            pdf_bytes.extend(obj)
        xref_pos = len(pdf_bytes)
        pdf_bytes.extend(f"xref\n0 {len(objetos)+1}\n0000000000 65535 f \n".encode("latin-1"))
        for off in offsets[1:]:
            pdf_bytes.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
        pdf_bytes.extend(
            f"trailer << /Size {len(objetos)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        with open(ruta_destino_pdf, "wb") as f:
            f.write(pdf_bytes)
