import customtkinter as ctk
from tkinter import ttk, messagebox, simpledialog
from datetime import date, datetime, time
from conexion import conectar

# ============================================================
# SONRISA SANA - COLORES
# ============================================================

NEGRO = "#F4FBFA"
PANEL = "#FFFFFF"
PANEL_CLARO = "#EAF7F5"
DORADO = "#159F95"
DORADO_CLARO = "#087F78"
TEXTO = "#263B3A"
BLANCO = "#FFFFFF"
BORDE = "#B8DED8"
SELECCION = "#BFEDE6"

ROJO = "#B83A3A"
AMARILLO = "#BD8900"
VERDE = "#148455"


# ============================================================
# OBTENER CATALOGOS
# ============================================================

def obtener_catalogos():

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT IdPaciente, Nombre, Apellidos
            FROM dbo.Paciente
            ORDER BY Apellidos, Nombre
        """)
        pacientes = cur.fetchall()

        cur.execute("""
            SELECT IdOdontologa, Nombre, Apellidos
            FROM dbo.Odontologa
            ORDER BY Apellidos, Nombre
        """)
        odontologas = cur.fetchall()

        cur.execute("""
            SELECT DISTINCT CanalSolicitud
            FROM dbo.Cita
            WHERE CanalSolicitud IS NOT NULL
        """)

        registrados = [
            fila[0] for fila in cur.fetchall()
            if fila[0]
        ]

        canales = list(dict.fromkeys(
            registrados + [
                "Presencial", "Telefono", "Web", "WhatsApp"
            ]
        ))

        return pacientes, odontologas, canales

    finally:
        conexion.close()


# ============================================================
# CONSULTAR CITAS
# ============================================================

def consultar_citas():

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT
                c.IdCita,
                p.Nombre + ' ' + p.Apellidos,
                o.Nombre + ' ' + o.Apellidos,
                c.FechaCita,
                c.HoraCita,
                c.Motivo,
                c.CanalSolicitud,
                c.Estado,
                c.MotivoCancelacion,
                CASE
                    WHEN c.Estado IN (
                        'Cancelada',
                        'Atendida',
                        'No asistio'
                    ) THEN ''
                    ELSE ISNULL(a.EstadoAtencion, '')
                END
            FROM dbo.Cita c
            JOIN dbo.Paciente p
                ON p.IdPaciente = c.IdPaciente
            JOIN dbo.Odontologa o
                ON o.IdOdontologa = c.IdOdontologa
            LEFT JOIN dbo.EstadoAtencionCita a
                ON a.IdCita = c.IdCita
            ORDER BY
                c.FechaCita DESC,
                c.HoraCita DESC
        """)

        return cur.fetchall()

    finally:
        conexion.close()


# ============================================================
# CONSULTAR SEMAFOROS DE ODONTOLOGAS
# ============================================================

def consultar_semaforos():

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT
                o.IdOdontologa,
                o.Nombre,
                o.Apellidos,
                CASE
                    WHEN MAX(
                        CASE
                            WHEN a.EstadoAtencion = 'En atencion'
                            THEN 1 ELSE 0
                        END
                    ) = 1 THEN 'Ocupada'

                    WHEN MAX(
                        CASE
                            WHEN a.EstadoAtencion = 'En espera'
                            THEN 1 ELSE 0
                        END
                    ) = 1 THEN 'En espera'

                    ELSE 'Disponible'
                END
            FROM dbo.Odontologa o

            LEFT JOIN dbo.Cita c
                ON c.IdOdontologa = o.IdOdontologa
                AND c.FechaCita = CAST(GETDATE() AS DATE)
                AND c.Estado NOT IN (
                    'Cancelada',
                    'Atendida',
                    'No asistio'
                )

            LEFT JOIN dbo.EstadoAtencionCita a
                ON a.IdCita = c.IdCita

            GROUP BY
                o.IdOdontologa,
                o.Nombre,
                o.Apellidos

            ORDER BY o.Apellidos, o.Nombre
        """)

        return cur.fetchall()

    finally:
        conexion.close()


# ============================================================
# VALIDAR HORARIO
# ============================================================

def validar_horario_atencion(fecha_cita, hora_cita):

    if fecha_cita < date.today():
        return False, (
            "No puedes registrar una cita en fecha pasada."
        )

    if fecha_cita.weekday() == 6:
        return False, (
            "La clinica permanece cerrada los domingos."
        )

    horario_manana = (
        time(9, 0) <= hora_cita < time(14, 0)
    )

    horario_tarde = (
        time(15, 0) <= hora_cita < time(19, 0)
    )

    if not (horario_manana or horario_tarde):
        return False, (
            "Horario: lunes a sabado, "
            "09:00-14:00 y 15:00-19:00."
        )

    return True, ""


# ============================================================
# VERIFICAR CITAS OCUPADAS
# ============================================================

def existe_cita_en_horario(
    id_odontologa,
    fecha_cita,
    hora_cita,
    excluir_id=None
):

    conexion = conectar()

    try:
        cur = conexion.cursor()

        sql = """
            SELECT COUNT(*)
            FROM dbo.Cita
            WHERE IdOdontologa = ?
              AND FechaCita = ?
              AND HoraCita = ?
              AND Estado <> 'Cancelada'
        """

        parametros = [
            id_odontologa,
            fecha_cita,
            hora_cita
        ]

        if excluir_id is not None:
            sql += " AND IdCita <> ?"
            parametros.append(excluir_id)

        cur.execute(sql, parametros)

        return cur.fetchone()[0] > 0

    finally:
        conexion.close()


# ============================================================
# REGISTRAR CITA
# ============================================================

def registrar_cita(
    id_paciente,
    id_odontologa,
    fecha_cita,
    hora_cita,
    motivo,
    canal
):

    if not motivo.strip() or len(motivo.strip()) > 200:
        raise ValueError(
            "Escribe un motivo de 1 a 200 caracteres."
        )

    if canal not in (
        "Presencial",
        "Telefono",
        "Web",
        "WhatsApp"
    ):
        raise ValueError(
            "Selecciona un canal de solicitud valido."
        )

    valido, mensaje = validar_horario_atencion(
        fecha_cita,
        hora_cita
    )

    if not valido:
        raise ValueError(mensaje)

    conexion = conectar()

    try:
        cur = conexion.cursor()

        # EVITAR DOS CITAS AL MISMO TIEMPO
        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.Cita WITH (TABLOCKX, HOLDLOCK)
        """)
        cur.fetchone()

        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.Cita
            WHERE IdOdontologa = ?
              AND FechaCita = ?
              AND HoraCita = ?
              AND Estado <> 'Cancelada'
        """, (
            id_odontologa,
            fecha_cita,
            hora_cita
        ))

        if cur.fetchone()[0]:
            raise ValueError(
                "La odontologa ya tiene una cita "
                "en ese horario."
            )

        cur.execute("""
            INSERT INTO dbo.Cita
            (
                IdPaciente,
                IdOdontologa,
                FechaCita,
                HoraCita,
                Motivo,
                CanalSolicitud,
                Estado
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Pendiente')
        """, (
            id_paciente,
            id_odontologa,
            fecha_cita,
            hora_cita,
            motivo.strip(),
            canal
        ))

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()


# ============================================================
# REPROGRAMAR CITA
# ============================================================

def reprogramar_cita(id_cita, fecha_cita, hora_cita):

    valido, mensaje = validar_horario_atencion(
        fecha_cita,
        hora_cita
    )

    if not valido:
        raise ValueError(mensaje)

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.Cita WITH (TABLOCKX, HOLDLOCK)
        """)
        cur.fetchone()

        cur.execute("""
            SELECT IdOdontologa, Estado
            FROM dbo.Cita
            WHERE IdCita = ?
        """, (id_cita,))

        fila = cur.fetchone()

        if not fila:
            raise ValueError(
                "No se encontro la cita seleccionada."
            )

        if fila[1] in (
            "Cancelada",
            "Atendida",
            "No asistio"
        ):
            raise ValueError(
                "No se puede reprogramar una cita cerrada."
            )

        cur.execute("""
            SELECT EstadoAtencion
            FROM dbo.EstadoAtencionCita
            WHERE IdCita = ?
        """, (id_cita,))

        atencion = cur.fetchone()

        if atencion and atencion[0] in (
            "En espera",
            "En atencion"
        ):
            raise ValueError(
                "No puedes reprogramar una cita "
                "en espera o en atencion."
            )

        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.Cita
            WHERE IdOdontologa = ?
              AND FechaCita = ?
              AND HoraCita = ?
              AND Estado <> 'Cancelada'
              AND IdCita <> ?
        """, (
            fila[0],
            fecha_cita,
            hora_cita,
            id_cita
        ))

        if cur.fetchone()[0]:
            raise ValueError(
                "La odontologa ya tiene una cita "
                "en ese horario."
            )

        cur.execute("""
            UPDATE dbo.Cita
            SET FechaCita = ?,
                HoraCita = ?
            WHERE IdCita = ?
        """, (
            fecha_cita,
            hora_cita,
            id_cita
        ))

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()


# ============================================================
# CANCELAR CITA
# ============================================================

def cancelar_cita(id_cita, motivo_cancelacion):

    motivo = motivo_cancelacion.strip()

    if not motivo or len(motivo) > 200:
        raise ValueError(
            "Escribe un motivo de cancelacion "
            "de 1 a 200 caracteres."
        )

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT Estado
            FROM dbo.Cita WITH (UPDLOCK)
            WHERE IdCita = ?
        """, (id_cita,))

        fila = cur.fetchone()

        if not fila:
            raise ValueError(
                "La cita ya no existe."
            )

        if fila[0] in (
            "Cancelada",
            "Atendida",
            "No asistio"
        ):
            raise ValueError(
                "La cita ya esta cancelada o cerrada."
            )

        cur.execute("""
            SELECT EstadoAtencion
            FROM dbo.EstadoAtencionCita
            WHERE IdCita = ?
        """, (id_cita,))

        atencion = cur.fetchone()

        if atencion and atencion[0] == "En atencion":
            raise ValueError(
                "Primero finaliza la atencion "
                "antes de cancelar."
            )

        if atencion and atencion[0] == "En espera":
            cur.execute("""
                UPDATE dbo.EstadoAtencionCita
                SET EstadoAtencion = 'Finalizada',
                    FechaActualizacion = SYSDATETIME()
                WHERE IdCita = ?
            """, (id_cita,))

        cur.execute("""
            UPDATE dbo.Cita
            SET Estado = 'Cancelada',
                MotivoCancelacion = ?
            WHERE IdCita = ?
        """, (
            motivo,
            id_cita
        ))

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()


# ============================================================
# ELIMINAR CITA
# ============================================================

def eliminar_cita(id_cita):
    raise PermissionError(
        "No se permite eliminar citas definitivamente. "
        "Utiliza Cancelar cita para conservar el historial (RN-03)."
    )


# ============================================================
# ACTUALIZAR ESTADO DE ATENCION
# ============================================================

def cambiar_estado_atencion(id_cita, estado_nuevo):

    estados_permitidos = (
        "En espera",
        "En atencion",
        "Finalizada"
    )

    if estado_nuevo not in estados_permitidos:
        raise ValueError(
            "Estado de atencion no permitido."
        )

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.EstadoAtencionCita
            WITH (TABLOCKX, HOLDLOCK)
        """)
        cur.fetchone()

        cur.execute("""
            SELECT
                IdOdontologa,
                FechaCita,
                Estado
            FROM dbo.Cita WITH (UPDLOCK, HOLDLOCK)
            WHERE IdCita = ?
        """, (id_cita,))

        cita = cur.fetchone()

        if not cita:
            raise ValueError(
                "La cita no existe."
            )

        id_odontologa = cita[0]
        fecha_cita = cita[1]
        estado_cita = cita[2]

        if fecha_cita != date.today():
            raise ValueError(
                "Los cambios de atencion solo pueden "
                "hacerse en citas de hoy."
            )

        if estado_cita in (
            "Cancelada",
            "Atendida",
            "No asistio"
        ):
            raise ValueError(
                "Esta cita ya esta cerrada."
            )

        cur.execute("""
            SELECT EstadoAtencion
            FROM dbo.EstadoAtencionCita
            WHERE IdCita = ?
        """, (id_cita,))

        fila = cur.fetchone()

        estado_anterior = fila[0] if fila else None

        # PACIENTE EN ESPERA
        if estado_nuevo == "En espera":

            if estado_anterior is not None:
                raise ValueError(
                    "La cita ya tiene un estado de atencion."
                )

        # INICIAR ATENCION
        if estado_nuevo == "En atencion":

            if estado_anterior != "En espera":
                raise ValueError(
                    "Primero marca la cita EN ESPERA."
                )

            cur.execute("""
                SELECT COUNT(*)
                FROM dbo.EstadoAtencionCita a
                JOIN dbo.Cita c
                    ON c.IdCita = a.IdCita
                WHERE c.IdOdontologa = ?
                  AND c.FechaCita = ?
                  AND c.IdCita <> ?
                  AND a.EstadoAtencion = 'En atencion'
                  AND c.Estado NOT IN (
                      'Cancelada',
                      'Atendida',
                      'No asistio'
                  )
            """, (
                id_odontologa,
                fecha_cita,
                id_cita
            ))

            if cur.fetchone()[0]:
                raise ValueError(
                    "La odontologa ya esta ocupada "
                    "con otra cita."
                )

        # FINALIZAR ATENCION
        if estado_nuevo == "Finalizada":

            if estado_anterior != "En atencion":
                raise ValueError(
                    "Primero inicia la atencion "
                    "para poder finalizarla."
                )

        # ACTUALIZAR O INSERTAR ESTADO
        if fila:

            cur.execute("""
                UPDATE dbo.EstadoAtencionCita
                SET EstadoAtencion = ?,
                    FechaActualizacion = SYSDATETIME()
                WHERE IdCita = ?
            """, (
                estado_nuevo,
                id_cita
            ))

        else:

            cur.execute("""
                INSERT INTO dbo.EstadoAtencionCita
                    (IdCita, EstadoAtencion)
                VALUES (?, ?)
            """, (
                id_cita,
                estado_nuevo
            ))

        if estado_nuevo == "Finalizada":

            cur.execute("""
                UPDATE dbo.Cita
                SET Estado = 'Atendida'
                WHERE IdCita = ?
            """, (id_cita,))

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()



# ============================================================
# RF-05 - CONFIRMAR CITA Y NOTIFICAR AL PACIENTE
# ============================================================


def confirmar_cita(id_cita):

    conexion = conectar()

    try:
        cur = conexion.cursor()

        # DEF-04 - U4-E3
        # Consultar y bloquear la cita durante la transaccion.
        # Esto evita confirmaciones simultaneas.

        cur.execute("""
            SELECT IdPaciente, Estado
            FROM dbo.Cita WITH (UPDLOCK, HOLDLOCK)
            WHERE IdCita = ?
        """, (id_cita,))

        fila = cur.fetchone()

        if fila is None:
            raise ValueError(
                "No se encontro la cita seleccionada."
            )

        id_paciente = int(fila[0])
        estado = str(fila[1]).strip().lower()

        # Solo se pueden confirmar citas pendientes.

        if estado != "pendiente":
            raise ValueError(
                "Solo se pueden confirmar citas pendientes."
            )

        # Actualizar sin OUTPUT.
        # Compatible con el trigger de auditoria.

        cur.execute("""
            UPDATE dbo.Cita
            SET Estado = 'Confirmada'
            WHERE IdCita = ?
              AND Estado = 'Pendiente'
        """, (id_cita,))

        # Verificar que la confirmacion se realizo.

        cur.execute("""
            SELECT Estado
            FROM dbo.Cita
            WHERE IdCita = ?
        """, (id_cita,))

        resultado = cur.fetchone()

        if resultado is None or resultado[0] != "Confirmada":
            raise ValueError(
                "No fue posible confirmar la cita."
            )

        # Verificar que no exista una notificacion duplicada.

        cur.execute("""
            SELECT COUNT(*)
            FROM dbo.NotificacionCita
            WHERE IdCita = ?
              AND IdPaciente = ?
              AND Tipo = 'Confirmacion'
        """, (
            id_cita,
            id_paciente
        ))

        existe_notificacion = cur.fetchone()[0]

        # Registrar la notificacion interna del paciente.

        if existe_notificacion == 0:

            cur.execute("""
                INSERT INTO dbo.NotificacionCita
                    (IdCita, IdPaciente, Tipo)
                VALUES (?, ?, 'Confirmacion')
            """, (
                id_cita,
                id_paciente
            ))

        # Guardar la confirmacion, historial y notificacion
        # dentro de la misma transaccion.

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()



# ============================================================
# RF-09 - REGISTRAR INASISTENCIA
# Restauracion de funcionalidad original - U4-E3
# ============================================================

def registrar_inasistencia(id_cita):

    conexion = conectar()

    try:
        cur = conexion.cursor()

        cur.execute("""
            SET NOCOUNT ON;
            DECLARE @cambios TABLE (IdCita int);
            UPDATE dbo.Cita
            SET Estado = 'No asistio'
            OUTPUT inserted.IdCita INTO @cambios
            WHERE IdCita = ?
              AND Estado IN ('Pendiente', 'Confirmada')
              AND (
                  FechaCita < CAST(SYSDATETIME() AS date)
                  OR (
                      FechaCita = CAST(SYSDATETIME() AS date)
                      AND HoraCita < CAST(SYSDATETIME() AS time)
                  )
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM dbo.EstadoAtencionCita
                  WHERE IdCita = ?
                    AND EstadoAtencion IN (
                        'En espera',
                        'En atencion',
                        'Finalizada'
                    )
              );
            SELECT COUNT(*) FROM @cambios;
        """, (id_cita, id_cita))

        while cur.description is None:
            if not cur.nextset():
                raise RuntimeError("No se pudo verificar la inasistencia.")

        if cur.fetchone()[0] != 1:
            raise ValueError(
                "La cita no es elegible: "
                "comprueba fecha, estado y atencion."
            )

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise

    finally:
        conexion.close()



# ============================================================
# PANEL DE CITAS DE LA RECEPCIONISTA
# ============================================================

class PanelCitas(ctk.CTkFrame):

    def __init__(self, parent):

        super().__init__(
            parent,
            fg_color=NEGRO,
            corner_radius=0
        )

        self.crear_interfaz()
        self.filtrar_citas()

        # ACTUALIZAR AUTOMATICAMENTE CADA 30 SEGUNDOS
        self.after(
            30000,
            self.actualizar_periodicamente
        )

    # ========================================================
    # BOTONES
    # ========================================================

    def boton(
        self,
        padre,
        texto,
        comando,
        color=DORADO,
        ancho=125
    ):

        control = ctk.CTkButton(
            padre,
            text=texto,
            command=comando,
            height=37,
            width=ancho,
            fg_color=color,
            hover_color=DORADO_CLARO,
            text_color=BLANCO,
            font=("Arial", 11, "bold")
        )

        control.pack(
            side="left",
            padx=(0, 7),
            pady=3
        )

        return control

    # ========================================================
    # CREAR INTERFAZ
    # ========================================================

    def crear_interfaz(self):

        encabezado = ctk.CTkFrame(
            self,
            fg_color=PANEL,
            corner_radius=14,
            border_width=1,
            border_color=DORADO
        )

        encabezado.pack(
            fill="x",
            padx=16,
            pady=(12, 10)
        )

        ctk.CTkLabel(
            encabezado,
            text="GESTION DE CITAS",
            font=("Arial", 24, "bold"),
            text_color=DORADO_CLARO
        ).pack(
            anchor="w",
            padx=18,
            pady=(14, 3)
        )

        ctk.CTkLabel(
            encabezado,
            text=(
                "Agenda, reprograma y controla "
                "la atencion de las citas dentales."
            ),
            text_color=TEXTO,
            font=("Arial", 12)
        ).pack(
            anchor="w",
            padx=18,
            pady=(0, 14)
        )

        # BARRA DE BUSQUEDA
        barra = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )

        barra.pack(
            fill="x",
            padx=16,
            pady=(0, 9)
        )

        self.busqueda = ctk.CTkEntry(
            barra,
            height=37,
            placeholder_text=(
                "Buscar paciente, odontologa, "
                "motivo o estado..."
            ),
            fg_color=PANEL_CLARO,
            border_color=DORADO,
            text_color=TEXTO
        )

        self.busqueda.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 8)
        )

        self.busqueda.bind(
            "<KeyRelease>",
            lambda e: self.filtrar_citas()
        )

        self.boton(
            barra,
            "Actualizar",
            self.filtrar_citas,
            ancho=100
        )

        self.boton(
            barra,
            "+ Nueva cita",
            self.formulario_nueva_cita,
            ancho=115
        )

        # SEMAFORO DE ODONTOLOGAS
        self.marco_semaforos = ctk.CTkFrame(
            self,
            fg_color=PANEL,
            border_width=1,
            border_color=BORDE,
            corner_radius=10
        )

        self.marco_semaforos.pack(
            fill="x",
            padx=16,
            pady=(0, 9)
        )

        # TABLA DE CITAS
        tabla_frame = ctk.CTkFrame(
            self,
            fg_color=PANEL,
            corner_radius=12
        )

        tabla_frame.pack(
            fill="both",
            expand=True,
            padx=16,
            pady=(0, 9)
        )

        tabla_frame.grid_columnconfigure(
            0,
            weight=1
        )

        tabla_frame.grid_rowconfigure(
            0,
            weight=1
        )

        estilo = ttk.Style()

        estilo.configure(
            "Citas.Treeview",
            background=PANEL_CLARO,
            foreground=TEXTO,
            fieldbackground=PANEL_CLARO,
            rowheight=29,
            font=("Arial", 10)
        )

        estilo.configure(
            "Citas.Treeview.Heading",
            font=("Arial", 10, "bold")
        )

        estilo.map(
            "Citas.Treeview",
            background=[
                ("selected", SELECCION)
            ],
            foreground=[
                ("selected", TEXTO)
            ]
        )

        columnas = (
            "id",
            "paciente",
            "odontologa",
            "fecha",
            "hora",
            "motivo",
            "canal",
            "estado",
            "atencion"
        )

        encabezados = (
            "ID",
            "Paciente",
            "Odontologa",
            "Fecha",
            "Hora",
            "Motivo",
            "Canal",
            "Estado",
            "Atencion"
        )

        anchos = (
            55, 170, 165, 110, 75,
            200, 95, 110, 115
        )

        self.tabla = ttk.Treeview(
            tabla_frame,
            columns=columnas,
            show="headings",
            style="Citas.Treeview",
            selectmode="browse"
        )

        for columna, titulo, ancho in zip(
            columnas,
            encabezados,
            anchos
        ):

            self.tabla.heading(
                columna,
                text=titulo
            )

            self.tabla.column(
                columna,
                width=ancho,
                minwidth=60,
                anchor="center"
            )

        scroll_y = ttk.Scrollbar(
            tabla_frame,
            orient="vertical",
            command=self.tabla.yview
        )

        scroll_x = ttk.Scrollbar(
            tabla_frame,
            orient="horizontal",
            command=self.tabla.xview
        )

        self.tabla.configure(
            yscrollcommand=scroll_y.set,
            xscrollcommand=scroll_x.set
        )

        self.tabla.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(10, 0),
            pady=(10, 0)
        )

        scroll_y.grid(
            row=0,
            column=1,
            sticky="ns",
            padx=(0, 10),
            pady=(10, 0)
        )

        scroll_x.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=(10, 0),
            pady=(0, 10)
        )

        # BOTONES DE GESTION
        acciones = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )

        acciones.pack(
            fill="x",
            padx=16,
            pady=(0, 10)
        )

        fila1 = ctk.CTkFrame(
            acciones,
            fg_color="transparent"
        )

        fila1.pack(fill="x")

        self.boton(
            fila1,
            "Reprogramar cita",
            self.accion_reprogramar,
            ancho=145
        )

        self.boton(
            fila1,
            "Cancelar cita",
            self.accion_cancelar,
            color=ROJO
        )


        self.etiqueta_total = ctk.CTkLabel(
            fila1,
            text="",
            text_color=TEXTO
        )

        self.etiqueta_total.pack(
            side="right",
            padx=8
        )

        # RF-05: confirmacion administrativa (sin envio externo).
        # RF-09: inasistencia tras hora de cita.
        fila_rf = ctk.CTkFrame(acciones, fg_color="transparent")
        fila_rf.pack(fill="x", pady=(4, 0))
        self.boton(fila_rf, "Confirmar (interno)", self.accion_confirmar,
                   ancho=175)
        self.boton(fila_rf, "Registrar inasistencia", self.accion_inasistencia,
                   ancho=190)

        # BOTONES DEL SEMAFORO
        fila2 = ctk.CTkFrame(
            acciones,
            fg_color="transparent"
        )

        fila2.pack(
            fill="x",
            pady=(4, 0)
        )

        self.boton(
            fila2,
            "● Paciente en espera",
            lambda: self.accion_atencion("En espera"),
            color=AMARILLO,
            ancho=175
        )

        self.boton(
            fila2,
            "● Iniciar atencion",
            lambda: self.accion_atencion("En atencion"),
            color=ROJO,
            ancho=170
        )

        self.boton(
            fila2,
            "● Finalizar atencion",
            lambda: self.accion_atencion("Finalizada"),
            color=VERDE,
            ancho=175
        )

    # ========================================================
    # ACTUALIZACION PERIODICA
    # ========================================================

    def actualizar_periodicamente(self):

        if self.winfo_exists():

            self.filtrar_citas()

            self.after(
                30000,
                self.actualizar_periodicamente
            )

    # ========================================================
    # MOSTRAR SEMAFOROS
    # ========================================================

    def refrescar_semaforos(self):

        for hijo in self.marco_semaforos.winfo_children():
            hijo.destroy()

        ctk.CTkLabel(
            self.marco_semaforos,
            text="ESTADO ACTUAL DE ODONTOLOGAS",
            text_color=DORADO_CLARO,
            font=("Arial", 12, "bold")
        ).pack(
            anchor="w",
            padx=12,
            pady=(8, 4)
        )

        try:
            registros = consultar_semaforos()

        except Exception as error:

            ctk.CTkLabel(
                self.marco_semaforos,
                text=str(error),
                text_color=ROJO
            ).pack(
                anchor="w",
                padx=12,
                pady=6
            )

            return

        fila = None

        colores = {
            "Disponible": VERDE,
            "En espera": AMARILLO,
            "Ocupada": ROJO
        }

        for indice, registro in enumerate(registros):

            if indice % 3 == 0:

                fila = ctk.CTkFrame(
                    self.marco_semaforos,
                    fg_color="transparent"
                )

                fila.pack(
                    fill="x",
                    padx=12,
                    pady=(0, 5)
                )

            nombre = f"{registro[1]} {registro[2]}"
            estado = registro[3]

            ctk.CTkLabel(
                fila,
                text=f"● {nombre}: {estado}",
                text_color=colores.get(
                    estado,
                    TEXTO
                ),
                font=("Arial", 11, "bold")
            ).pack(
                side="left",
                padx=(0, 15)
            )

        if not registros:

            ctk.CTkLabel(
                self.marco_semaforos,
                text="Sin odontologas registradas",
                text_color=TEXTO
            ).pack(
                anchor="w",
                padx=12,
                pady=8
            )

    # ========================================================
    # CONSULTAR Y FILTRAR CITAS
    # ========================================================

    def filtrar_citas(self):

        try:
            citas = consultar_citas()

            termino = (
                self.busqueda.get().strip().lower()
            )

            for item in self.tabla.get_children():
                self.tabla.delete(item)

            total = 0

            for cita in citas:

                (
                    id_cita,
                    paciente,
                    odontologa,
                    fecha,
                    hora,
                    motivo,
                    canal,
                    estado,
                    motivo_cancelacion,
                    atencion
                ) = cita

                valores = (
                    id_cita,
                    paciente,
                    odontologa,
                    fecha.strftime("%Y-%m-%d") if fecha else "",
                    str(hora)[:5] if hora else "",
                    motivo or "",
                    canal or "",
                    estado or "",
                    atencion or ""
                )

                texto = " ".join(
                    str(x) for x in valores
                ).lower()

                if termino and termino not in texto:
                    continue

                if estado == "Cancelada":
                    tag = "cancelada"

                elif atencion == "En atencion":
                    tag = "ocupada"

                elif atencion == "En espera":
                    tag = "espera"

                else:
                    tag = "normal"

                self.tabla.insert(
                    "",
                    "end",
                    values=valores,
                    tags=(tag,)
                )

                total += 1

            for nombre, color in (
                ("cancelada", ROJO),
                ("ocupada", ROJO),
                ("espera", AMARILLO),
                ("normal", TEXTO)
            ):

                self.tabla.tag_configure(
                    nombre,
                    foreground=color
                )

            self.etiqueta_total.configure(
                text=f"Citas mostradas: {total}"
            )

            self.refrescar_semaforos()

        except Exception as error:

            messagebox.showerror(
                "Error al consultar citas",
                str(error),
                parent=self.winfo_toplevel()
            )

    # ========================================================
    # OBTENER CITA SELECCIONADA
    # ========================================================

    def obtener_id_seleccionado(self):

        seleccion = self.tabla.selection()

        if not seleccion:

            messagebox.showwarning(
                "Selecciona una cita",
                "Primero selecciona una cita de la tabla.",
                parent=self.winfo_toplevel()
            )

            return None

        return int(
            self.tabla.item(
                seleccion[0],
                "values"
            )[0]
        )

    # ========================================================
    # CAMBIAR ESTADO DE ATENCION
    # ========================================================

    def accion_atencion(self, estado):

        id_cita = self.obtener_id_seleccionado()

        if id_cita is None:
            return

        textos = {
            "En espera": "Marcar al paciente en espera",
            "En atencion": "Iniciar la atencion",
            "Finalizada": (
                "Finalizar la atencion y "
                "marcar la cita atendida"
            )
        }

        confirmar = messagebox.askyesno(
            "Confirmar",
            f"¿{textos[estado]} para la cita #{id_cita}?",
            parent=self.winfo_toplevel()
        )

        if not confirmar:
            return

        try:

            cambiar_estado_atencion(
                id_cita,
                estado
            )

            self.filtrar_citas()

            messagebox.showinfo(
                "Sonrisa Sana",
                "Estado actualizado correctamente.",
                parent=self.winfo_toplevel()
            )

        except Exception as error:

            messagebox.showerror(
                "Error",
                str(error),
                parent=self.winfo_toplevel()
            )

    # ========================================================
    # FORMULARIO PARA NUEVA CITA
    # ========================================================

    def formulario_nueva_cita(self):

        try:
            pacientes, odontologas, canales = (
                obtener_catalogos()
            )

        except Exception as error:

            messagebox.showerror(
                "Error",
                str(error),
                parent=self.winfo_toplevel()
            )

            return

        if not pacientes or not odontologas:

            messagebox.showwarning(
                "Faltan datos",
                "Registra pacientes y odontologas primero.",
                parent=self.winfo_toplevel()
            )

            return

        ventana = ctk.CTkToplevel(
            self.winfo_toplevel()
        )

        ventana.title("Registrar nueva cita")
        ventana.geometry("560x670")
        ventana.resizable(False, False)
        ventana.configure(fg_color=NEGRO)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()

        ctk.CTkLabel(
            ventana,
            text="REGISTRAR NUEVA CITA",
            font=("Arial", 22, "bold"),
            text_color=DORADO_CLARO
        ).pack(pady=18)

        form = ctk.CTkFrame(
            ventana,
            fg_color=PANEL,
            corner_radius=12,
            border_width=1,
            border_color=DORADO
        )

        form.pack(
            fill="both",
            expand=True,
            padx=18,
            pady=(0, 18)
        )

        def etiqueta(texto):

            ctk.CTkLabel(
                form,
                text=texto,
                text_color=TEXTO,
                font=("Arial", 11, "bold")
            ).pack(
                anchor="w",
                padx=18,
                pady=(9, 3)
            )

        def entrada(ejemplo=""):

            campo = ctk.CTkEntry(
                form,
                placeholder_text=ejemplo,
                height=36,
                fg_color=PANEL_CLARO,
                border_color=DORADO,
                text_color=TEXTO
            )

            campo.pack(
                fill="x",
                padx=18
            )

            return campo

        def combo(opciones):

            control = ctk.CTkComboBox(
                form,
                values=opciones,
                height=36,
                fg_color=PANEL_CLARO,
                border_color=DORADO,
                button_color=DORADO,
                text_color=TEXTO,
                dropdown_fg_color=PANEL_CLARO,
                dropdown_text_color=TEXTO
            )

            control.pack(
                fill="x",
                padx=18
            )

            control.set(opciones[0])

            return control

        mapa_pacientes = {
            f"{p[1]} {p[2]} (ID {p[0]})": p[0]
            for p in pacientes
        }

        mapa_odontologas = {
            f"{o[1]} {o[2]} (ID {o[0]})": o[0]
            for o in odontologas
        }

        etiqueta("Paciente")

        selector_paciente = combo(
            list(mapa_pacientes)
        )

        etiqueta("Odontologa")

        selector_odontologa = combo(
            list(mapa_odontologas)
        )

        etiqueta("Fecha (AAAA-MM-DD)")

        campo_fecha = entrada("2026-11-12")

        campo_fecha.insert(
            0,
            date.today().isoformat()
        )

        etiqueta("Hora (HH:MM)")

        campo_hora = entrada("10:30")

        etiqueta("Motivo de la cita")

        campo_motivo = entrada(
            "Motivo de consulta"
        )

        etiqueta("Canal de solicitud")

        selector_canal = combo(canales)

        # GUARDAR NUEVA CITA
        def guardar():

            try:
                paciente = selector_paciente.get()
                odontologa = selector_odontologa.get()

                if (
                    paciente not in mapa_pacientes
                    or odontologa not in mapa_odontologas
                ):
                    raise ValueError(
                        "Selecciona un paciente y "
                        "odontologa validos."
                    )

                fecha_cita = datetime.strptime(
                    campo_fecha.get().strip(),
                    "%Y-%m-%d"
                ).date()

                hora_cita = datetime.strptime(
                    campo_hora.get().strip(),
                    "%H:%M"
                ).time()

                registrar_cita(
                    mapa_pacientes[paciente],
                    mapa_odontologas[odontologa],
                    fecha_cita,
                    hora_cita,
                    campo_motivo.get(),
                    selector_canal.get()
                )

                messagebox.showinfo(
                    "Cita registrada",
                    "La cita se registro correctamente.",
                    parent=ventana
                )

                ventana.destroy()
                self.filtrar_citas()

            except ValueError as error:

                messagebox.showwarning(
                    "Revisa los datos",
                    str(error),
                    parent=ventana
                )

            except Exception as error:

                messagebox.showerror(
                    "Error al registrar",
                    str(error),
                    parent=ventana
                )

        ctk.CTkButton(
            form,
            text="GUARDAR CITA",
            command=guardar,
            height=40,
            fg_color=DORADO,
            hover_color=DORADO_CLARO,
            font=("Arial", 12, "bold")
        ).pack(
            fill="x",
            padx=18,
            pady=16
        )

    # ========================================================
    # REPROGRAMAR CITA
    # ========================================================

    def accion_reprogramar(self):

        id_cita = self.obtener_id_seleccionado()

        if id_cita is None:
            return

        valores = self.tabla.item(
            self.tabla.selection()[0],
            "values"
        )

        if valores[7] in (
            "Cancelada",
            "Atendida",
            "No asistio"
        ):

            messagebox.showwarning(
                "Cita cerrada",
                "Esta cita no puede reprogramarse.",
                parent=self.winfo_toplevel()
            )

            return

        ventana = ctk.CTkToplevel(
            self.winfo_toplevel()
        )

        ventana.title("Reprogramar cita")
        ventana.geometry("430x335")
        ventana.resizable(False, False)
        ventana.configure(fg_color=NEGRO)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()

        ctk.CTkLabel(
            ventana,
            text=f"REPROGRAMAR CITA #{id_cita}",
            text_color=DORADO_CLARO,
            font=("Arial", 19, "bold")
        ).pack(pady=22)

        ctk.CTkLabel(
            ventana,
            text="Nueva fecha (AAAA-MM-DD)",
            text_color=TEXTO
        ).pack(
            anchor="w",
            padx=28
        )

        campo_fecha = ctk.CTkEntry(
            ventana,
            height=38,
            fg_color=PANEL_CLARO,
            border_color=DORADO,
            text_color=TEXTO
        )

        campo_fecha.pack(
            fill="x",
            padx=28,
            pady=(5, 12)
        )

        campo_fecha.insert(
            0,
            str(valores[3])
        )

        ctk.CTkLabel(
            ventana,
            text="Nueva hora (HH:MM)",
            text_color=TEXTO
        ).pack(
            anchor="w",
            padx=28
        )

        campo_hora = ctk.CTkEntry(
            ventana,
            height=38,
            fg_color=PANEL_CLARO,
            border_color=DORADO,
            text_color=TEXTO
        )

        campo_hora.pack(
            fill="x",
            padx=28,
            pady=(5, 15)
        )

        campo_hora.insert(
            0,
            str(valores[4])[:5]
        )

        def guardar():

            try:

                dia = datetime.strptime(
                    campo_fecha.get().strip(),
                    "%Y-%m-%d"
                ).date()

                hora = datetime.strptime(
                    campo_hora.get().strip(),
                    "%H:%M"
                ).time()

                reprogramar_cita(
                    id_cita,
                    dia,
                    hora
                )

                messagebox.showinfo(
                    "Cita reprogramada",
                    "Cambios guardados correctamente.",
                    parent=ventana
                )

                ventana.destroy()
                self.filtrar_citas()

            except Exception as error:

                messagebox.showerror(
                    "Error",
                    str(error),
                    parent=ventana
                )

        ctk.CTkButton(
            ventana,
            text="GUARDAR CAMBIOS",
            command=guardar,
            fg_color=DORADO,
            hover_color=DORADO_CLARO,
            height=40
        ).pack(
            fill="x",
            padx=28
        )

    # ========================================================
    # CANCELAR CITA
    # ========================================================

    def accion_cancelar(self):

        id_cita = self.obtener_id_seleccionado()

        if id_cita is None:
            return

        valores = self.tabla.item(
            self.tabla.selection()[0],
            "values"
        )

        if valores[7] == "Cancelada":

            messagebox.showwarning(
                "Cita cancelada",
                "La cita ya esta cancelada.",
                parent=self.winfo_toplevel()
            )

            return

        confirmar = messagebox.askyesno(
            "Confirmar cancelacion",
            (
                f"¿Deseas cancelar la cita "
                f"#{id_cita} de {valores[1]}?"
            ),
            parent=self.winfo_toplevel()
        )

        if not confirmar:
            return

        motivo = simpledialog.askstring(
            "Motivo de cancelacion",
            "Escribe el motivo:",
            parent=self.winfo_toplevel()
        )

        if motivo is None:
            return

        try:

            cancelar_cita(
                id_cita,
                motivo
            )

            messagebox.showinfo(
                "Cita cancelada",
                "Se cancelo correctamente.",
                parent=self.winfo_toplevel()
            )

            self.filtrar_citas()

        except Exception as error:

            messagebox.showerror(
                "Error al cancelar",
                str(error),
                parent=self.winfo_toplevel()
            )

    # ========================================================
    # ACCIONES RF-05 y RF-09
    # ========================================================

    def accion_confirmar(self):
        id_cita = self.obtener_id_seleccionado()
        if id_cita is None:
            return
        if not messagebox.askyesno("Confirmar cita", f"¿Confirmar cita #{id_cita}?",
                                   parent=self.winfo_toplevel()):
            return
        try:
            confirmar_cita(id_cita)
            self.filtrar_citas()
            messagebox.showinfo("Confirmada", "Cita confirmada internamente. "
                                "Aun no se ha enviado aviso al paciente.",
                                parent=self.winfo_toplevel())
        except Exception as error:
            messagebox.showerror("No se pudo confirmar", str(error),
                                 parent=self.winfo_toplevel())

    def accion_inasistencia(self):
        id_cita = self.obtener_id_seleccionado()
        if id_cita is None:
            return
        if not messagebox.askyesno("Registrar inasistencia",
                                   f"¿Marcar la cita #{id_cita} como NO ASISTIO?",
                                   parent=self.winfo_toplevel()):
            return
        try:
            registrar_inasistencia(id_cita)
            self.filtrar_citas()
            messagebox.showinfo("Registrada", "Inasistencia registrada.",
                                parent=self.winfo_toplevel())
        except Exception as error:
            messagebox.showerror("No se pudo registrar", str(error),
                                 parent=self.winfo_toplevel())

    # ========================================================
    # ELIMINACION FISICA BLOQUEADA PARA PRESERVAR HISTORIAL
    # ========================================================

    def accion_eliminar(self):

        id_cita = self.obtener_id_seleccionado()

        if id_cita is None:
            return

        valores = self.tabla.item(
            self.tabla.selection()[0],
            "values"
        )

        confirmar = messagebox.askyesno(
            "Eliminar cita",
            (
                f"¿Eliminar definitivamente la cita "
                f"#{id_cita} de {valores[1]}?"
            ),
            default="no",
            parent=self.winfo_toplevel()
        )

        if not confirmar:
            return

        try:

            eliminar_cita(id_cita)

            self.filtrar_citas()

            messagebox.showinfo(
                "Cita eliminada",
                "La cita se elimino correctamente.",
                parent=self.winfo_toplevel()
            )

        except Exception as error:

            messagebox.showerror(
                "Error al eliminar",
                str(error),
                parent=self.winfo_toplevel()
            )


# ============================================================
# SONRISA SANA - RF-05
# CONFIRMACION Y NOTIFICACION INTERNA AL PACIENTE
# ============================================================




# ============================================================
# ACTUALIZAR ACCION ORIGINAL DE CONFIRMAR
# ============================================================

def _accion_confirmar_rf05(self):

    id_cita = self.obtener_id_seleccionado()

    if id_cita is None:
        return

    respuesta = messagebox.askyesno(
        "Sonrisa Sana - Confirmar cita",
        f"¿Deseas confirmar la cita #{id_cita} "
        "y registrar la notificacion para el paciente?",
        parent=self.winfo_toplevel()
    )

    if not respuesta:
        return

    try:
        confirmar_cita(id_cita)

        self.filtrar_citas()

        messagebox.showinfo(
            "Cita confirmada",
            "La cita fue confirmada correctamente.\n\n"
            "Se registro una notificacion para el paciente.\n\n"
            "El paciente puede verla desde su portal "
            "en la seccion Mis confirmaciones.",
            parent=self.winfo_toplevel()
        )

    except Exception as error:
        messagebox.showerror(
            "Error al confirmar cita",
            str(error),
            parent=self.winfo_toplevel()
        )


# Conservar la clase original PanelCitas
PanelCitas.accion_confirmar = _accion_confirmar_rf05


# ============================================================
# EJECUCION INDEPENDIENTE
# ============================================================

if __name__ == "__main__":

    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    ventana = ctk.CTk()

    ventana.title(
        "Sonrisa Sana | Gestion de citas"
    )

    ventana.geometry("1250x760")
    ventana.configure(fg_color=NEGRO)

    panel = PanelCitas(ventana)
    panel.pack(
        fill="both",
        expand=True
    )

    ventana.mainloop()
