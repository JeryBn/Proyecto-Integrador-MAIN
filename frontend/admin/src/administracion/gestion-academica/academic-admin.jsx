import { useEffect, useRef, useState } from 'react';

const TAMANO_PAGINA = 20;
const FORMULARIO_VACIO = { id: '', name: '', teacherUsername: '', expectedVersion: null };

export const etiquetasDeAuditoria = {
  SCHOOL_YEAR_CREATED: 'Año escolar creado',
  CLASSROOM_CREATED: 'Aula creada',
  CLASSROOM_UPDATED: 'Aula editada',
  CLASSROOM_COURSE_ASSIGNED: 'Curso asignado al aula',
  SCHOOL_ENROLLMENT_CREATED: 'Matrícula escolar registrada',
  SCHOOL_MARK_CREATED: 'Evaluación registrada',
  SCHOOL_MARK_UPDATED: 'Evaluación editada',
  ATTENDANCE_RECORDED: 'Asistencia registrada',
  RECOVERY_CREATED: 'Plan de recuperación creado',
  RECOVERY_UPDATED: 'Plan de recuperación actualizado',
  ACCOUNT_ENABLED: 'Cuenta habilitada',
  ACCOUNT_ARCHIVED: 'Cuenta retirada del listado',
  ACTIVE_PERIOD_UPDATED: 'Periodo escolar actual actualizado',
  SCHOOL_PUBLICATION_CREATED: 'Publicación escolar creada',
  ACCOUNT_RESTORED: 'Cuenta restaurada al listado',
  ACTIVITY_CREATED: 'Actividad creada',
  ACTIVITY_UPDATED: 'Actividad editada',
  ACCOUNT_CREATED: 'Cuenta creada',
  ACCOUNT_DISABLED: 'Cuenta deshabilitada',
  PASSWORD_RESET: 'Contraseña restablecida',
  GUARDIAN_VERIFIED: 'Parentesco verificado',
  GUARDIAN_REVOKED: 'Parentesco revocado',
  CONTACT_APPROVED: 'Contacto autorizado',
  COURSE_CREATED: 'Curso creado',
  COURSE_UPDATED: 'Curso editado',
  COURSE_ARCHIVED: 'Curso archivado',
  COURSE_REACTIVATED: 'Curso reactivado',
  COURSE_DELETED: 'Curso eliminado',
  ENROLLMENT_GRANTED: 'Matrícula registrada',
  ENROLLMENT_REVOKED: 'Matrícula revocada',
  TIMETABLE_CREATED: 'Horario registrado',
  TIMETABLE_REMOVED: 'Horario retirado',
  GRADE_CREATED: 'Nota registrada',
  GRADE_UPDATED: 'Nota editada',
  GROUP_CREATED: 'Grupo creado',
  GROUP_INVITED: 'Invitación a grupo',
  GROUP_INVITATION_ACCEPTED: 'Invitación aceptada',
  GROUP_INVITATION_REJECTED: 'Invitación rechazada',
  GROUP_MEMBER_REMOVED: 'Miembro retirado',
  GROUP_MEMBER_ROLE_CHANGED: 'Rol de miembro editado',
  MESSAGE_APPROVED: 'Mensaje aprobado',
  MESSAGE_REJECTED: 'Mensaje rechazado',
  STATUS_APPROVED: 'Estado aprobado',
  STATUS_REJECTED: 'Estado rechazado',
};

export function AcademicAdmin({ api, onExpire, coursesOnly = false, onCoursesChange, teachers }) {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('ALL');
  const [cursos, setCursos] = useState([]);
  const [auditoria, setAuditoria] = useState([]);
  const [estudiantes, setEstudiantes] = useState([]);
  const [inicioCursos, setInicioCursos] = useState(0);
  const [inicioAuditoria, setInicioAuditoria] = useState(0);
  const [inicioEstudiantes, setInicioEstudiantes] = useState(0);
  const [cursoSeleccionado, setCursoSeleccionado] = useState('');
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [guardando, setGuardando] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [usuarioEstudiante, setUsuarioEstudiante] = useState('');
  const [formulario, setFormulario] = useState(FORMULARIO_VACIO);
  const [editando, setEditando] = useState(false);
  const guardadoEnCurso = useRef(false);

  function mostrarError(errorDeApi) {
    if (errorDeApi.status === 401 || errorDeApi.status === 403) {
      onExpire();
      return;
    }

    setError(errorDeApi.message);
  }

  useEffect(() => {
    let pantallaActiva = true;

    async function cargarCursosYAuditoria() {
      setCargando(true);

      try {
        const [listaCursos, historial] = await Promise.all([
          api('/v1/courses?' + new URLSearchParams({offset: inicioCursos, limit: TAMANO_PAGINA, q: query, status})),
          coursesOnly ? Promise.resolve([]) : api(`/v1/audit?offset=${inicioAuditoria}&limit=${TAMANO_PAGINA}`),
        ]);

        if (pantallaActiva) {
          setCursos(listaCursos);
          setAuditoria(historial);
        }
      } catch (errorDeApi) {
        if (pantallaActiva) {
          mostrarError(errorDeApi);
        }
      } finally {
        if (pantallaActiva) {
          setCargando(false);
        }
      }
    }

    cargarCursosYAuditoria();
    return () => {
      pantallaActiva = false;
    };
  }, [inicioCursos, inicioAuditoria, revision, query, status, coursesOnly]);

  useEffect(() => {
    let pantallaActiva = true;
    setEstudiantes([]);

    async function cargarEstudiantes() {
      if (!cursoSeleccionado) {
        return;
      }

      try {
        const listaEstudiantes = await api(
          `/v1/courses/${cursoSeleccionado}/students?offset=${inicioEstudiantes}&limit=${TAMANO_PAGINA}`,
        );
        if (pantallaActiva) {
          setEstudiantes(listaEstudiantes);
        }
      } catch (errorDeApi) {
        if (pantallaActiva) {
          mostrarError(errorDeApi);
        }
      }
    }

    cargarEstudiantes();
    return () => {
      pantallaActiva = false;
    };
  }, [cursoSeleccionado, inicioEstudiantes, revision]);

  function actualizarPantalla() {
    setRevision((revisionActual) => revisionActual + 1);
  }

  async function guardar(accion, mensaje, alCompletar) {
    if (guardadoEnCurso.current) return;
    guardadoEnCurso.current = true;
    setGuardando(true);
    setError('');
    setAviso('');

    try {
      await accion();
      setAviso(mensaje);
      if (alCompletar) {
        alCompletar();
      }
      actualizarPantalla();
    } catch (errorDeApi) {
      mostrarError(errorDeApi);
    } finally {
      guardadoEnCurso.current = false;
      setGuardando(false);
    }
  }

  function prepararEdicion(curso) {
    setEditando(true);
    setFormulario({
      id: String(curso.id),
      name: curso.name,
      teacherUsername: teachers?.find(teacher => teacher.docente_id === curso.teacherId)?.username ?? '',
      expectedVersion: curso.version,
    });
    setAviso('Indica el usuario docente para confirmar la asignación.');
  }

  function prepararCursoNuevo() {
    setEditando(false);
    setFormulario(FORMULARIO_VACIO);
  }

  function cambiarEstadoCurso(curso, eliminar = false) {
    const archivar = !curso.archived && !eliminar;
    if (eliminar && !window.confirm(`¿Eliminar «${curso.name}» definitivamente? Sólo se puede eliminar si no tiene dependencias ni historial académico.`)) return;
    if (archivar && !window.confirm(`¿Archivar «${curso.name}»? Se conservarán sus asignaciones y su información histórica.`)) return;
    const json = {expectedVersion: curso.version};
    if (!eliminar) json.archived = archivar;
    guardar(
      () => api(`/v1/courses/${curso.id}`, {method: eliminar ? 'DELETE' : 'PATCH', json}),
      eliminar ? 'Curso eliminado.' : archivar ? 'Curso archivado.' : 'Curso reactivado.',
      () => {
        if (formulario.id === String(curso.id)) prepararCursoNuevo();
        if (eliminar && cursoSeleccionado === String(curso.id)) setCursoSeleccionado('');
        setInicioCursos(0);
        onCoursesChange?.();
      },
    );
  }

  function seleccionarCurso(curso) {
    setCursoSeleccionado(String(curso.id));
    setInicioEstudiantes(0);
  }

  function guardarCurso(evento) {
    evento.preventDefault();

    const id = Number(formulario.id);
    if (!Number.isSafeInteger(id) || id < 1) {
      setError('Usa un ID entero positivo.');
      return;
    }

    let ruta = '/v1/courses';
    let metodo = 'POST';
    if (editando) {
      ruta = `/v1/courses/${id}`;
      metodo = 'PUT';
    }

    guardar(
      () => api(ruta, { method: metodo, json: { ...formulario, id } }),
      'Curso guardado.',
      () => { prepararCursoNuevo(); setInicioCursos(0); setQuery(''); onCoursesChange?.(); },
    );
  }

  function matricularEstudiante(evento) {
    evento.preventDefault();

    guardar(
      () =>
        api(`/v1/courses/${cursoSeleccionado}/students`, {
          method: 'PUT',
          json: { username: usuarioEstudiante, enrolled: true },
        }),
      'Estudiante matriculado.',
      () => setUsuarioEstudiante(''),
    );
  }

  function revocarMatricula(estudiante) {
    const mensaje = `¿Revocar la matrícula de ${estudiante.name} en el curso ${cursoSeleccionado}?`;
    if (!window.confirm(mensaje)) {
      return;
    }

    guardar(
      () =>
        api(`/v1/courses/${cursoSeleccionado}/students`, {
          method: 'PUT',
          json: { username: estudiante.username, enrolled: false },
        }),
      'Matrícula revocada.',
    );
  }

  return (
    <section aria-label="Administración académica">
      <h2>{coursesOnly ? 'Catálogo de cursos' : 'Cursos y matrículas'}</h2>
      <label>Buscar curso<input type="search" maxLength={100} value={query}
        placeholder="Nombre o ID del curso" onChange={event => { setQuery(event.target.value); setInicioCursos(0); }} /></label>
      <label>Estado del curso<select value={status} onChange={event => { setStatus(event.target.value); setInicioCursos(0); }}>
        <option value="ALL">Todos</option>
        <option value="ACTIVE">Activos</option>
        <option value="ARCHIVED">Archivados</option>
      </select></label>
      {error && (
        <p role="alert" className="err">
          {error}
        </p>
      )}
      {aviso && (
        <p role="status" className="ok">
          {aviso}
        </p>
      )}
      <button disabled={guardando} onClick={actualizarPantalla}>
        {coursesOnly ? "Actualizar cursos" : "Actualizar cursos y auditoría"}
      </button>

      {cargando ? (
        <p role="status">Cargando…</p>
      ) : (
        <div className="scroll">
          <table>
            <caption>Cursos registrados</caption>
            <thead>
              <tr>
                <th>ID</th>
                <th>Curso</th>
                <th>Docente</th>
                <th>Estado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {cursos.map((curso) => (
                <tr key={curso.id}>
                  <td>{curso.id}</td>
                  <td>{curso.name}</td>
                  <td>{curso.teacher}</td>
                  <td>{curso.archived ? 'Archivado' : 'Activo'}</td>
                  <td>
                    <button disabled={guardando} onClick={() => prepararEdicion(curso)}>
                      Editar {curso.name}
                    </button>
                    <button type="button" disabled={guardando} onClick={() => cambiarEstadoCurso(curso)}>
                      {curso.archived ? 'Reactivar' : 'Archivar'}
                    </button>
                    <button type="button" disabled={guardando} onClick={() => cambiarEstadoCurso(curso, true)}>Eliminar</button>
                    {!coursesOnly && <button disabled={guardando} onClick={() => seleccionarCurso(curso)}>
                      Matrículas de {curso.name}
                    </button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!cursos.length && <p>No hay cursos en esta página.</p>}
        </div>
      )}

      <div className="pager">
        <button
          disabled={guardando || inicioCursos === 0}
          onClick={() => setInicioCursos(inicioCursos - TAMANO_PAGINA)}
        >
          Cursos anteriores
        </button>
        <span>Página {inicioCursos / TAMANO_PAGINA + 1}</span>
        <button
          disabled={guardando || cursos.length < TAMANO_PAGINA}
          onClick={() => setInicioCursos(inicioCursos + TAMANO_PAGINA)}
        >
          Cursos siguientes
        </button>
      </div>

      <fieldset className="card" disabled={guardando}>
        <legend>{editando ? 'Editar curso' : 'Crear curso'}</legend>
        <form onSubmit={guardarCurso}>
          <label>
            ID del curso
            <input
              required
              inputMode="numeric"
              readOnly={editando}
              value={formulario.id}
              onChange={(evento) => setFormulario({ ...formulario, id: evento.target.value })}
            />
          </label>
          <label>
            Nombre del curso
            <input
              required
              maxLength="100"
              value={formulario.name}
              onChange={(evento) => setFormulario({ ...formulario, name: evento.target.value })}
            />
          </label>
          <label>
            Usuario del docente responsable
            {teachers ? <select required value={formulario.teacherUsername}
              onChange={event => setFormulario({ ...formulario, teacherUsername: event.target.value })}>
              <option value="">Selecciona un docente</option>
              {teachers.map(t => <option key={t.username} value={t.username}>{t.display_name} · {t.username}</option>)}
            </select> :             <input
              required
              value={formulario.teacherUsername}
              onChange={(evento) =>
                setFormulario({ ...formulario, teacherUsername: evento.target.value })
              }
            />}
          </label>
          <p>
            Solo cuentas docentes activas. Si el curso cambió en otra sesión, actualiza y vuelve a
            seleccionarlo. Para reasignar un curso con horario, ajusta antes sus clases.
          </p>
          <button type="submit">{guardando ? 'Guardando…' : 'Guardar curso'}</button>
          <button type="button" onClick={prepararCursoNuevo}>
            Nuevo curso
          </button>
        </form>
      </fieldset>

      {cursoSeleccionado && (
        <section className="card">
          <h3>Matrículas del curso {cursoSeleccionado}</h3>
          <p>
            Revocar una matrícula retira acceso a actividades y notas del curso; conserva el
            historial académico. No elimina contactos ni conversaciones independientes.
          </p>
          <ul>
            {estudiantes.map((estudiante) => (
              <li key={estudiante.studentId}>
                {estudiante.name} ({estudiante.username}){' '}
                <button disabled={guardando} onClick={() => revocarMatricula(estudiante)}>
                  Revocar matrícula de {estudiante.name}
                </button>
              </li>
            ))}
          </ul>
          {!estudiantes.length && <p>No hay estudiantes en esta página.</p>}
          <div className="pager">
            <button
              disabled={guardando || inicioEstudiantes === 0}
              onClick={() => setInicioEstudiantes(inicioEstudiantes - TAMANO_PAGINA)}
            >
              Estudiantes anteriores
            </button>
            <button
              disabled={guardando || estudiantes.length < TAMANO_PAGINA}
              onClick={() => setInicioEstudiantes(inicioEstudiantes + TAMANO_PAGINA)}
            >
              Estudiantes siguientes
            </button>
          </div>
          <form onSubmit={matricularEstudiante}>
            <label>
              Usuario del estudiante
              <input
                required
                value={usuarioEstudiante}
                disabled={guardando}
                onChange={(evento) => setUsuarioEstudiante(evento.target.value)}
              />
            </label>
            <button type="submit" disabled={guardando}>
              Matricular estudiante
            </button>
          </form>
        </section>
      )}

      {!coursesOnly && <>
      <h3>Auditoría de cambios</h3>
      <p>
        Acceso exclusivo de administración. Registra actor, acción, objeto y fecha; no muestra
        contraseñas, claves ni contenido de mensajes.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Actor</th>
              <th>Acción</th>
              <th>Objeto</th>
            </tr>
          </thead>
          <tbody>
            {auditoria.map((evento) => (
              <tr key={evento.id}>
                <td>{evento.occurredAt}</td>
                <td>{evento.actor}</td>
                <td>{etiquetasDeAuditoria[evento.action] || evento.action}</td>
                <td>{evento.activityTitle ? `${evento.activityTitle} (ID ${evento.subject})` : evento.subject}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!auditoria.length && (
        <p>
          No hay cambios registrados en esta página. Los eventos anteriores a esta actualización no
          se reconstruyen.
        </p>
      )}
      <div className="pager">
        <button
          disabled={guardando || inicioAuditoria === 0}
          onClick={() => setInicioAuditoria(inicioAuditoria - TAMANO_PAGINA)}
        >
          Auditoría anterior
        </button>
        <span>Página {inicioAuditoria / TAMANO_PAGINA + 1}</span>
        <button
          disabled={guardando || auditoria.length < TAMANO_PAGINA}
          onClick={() => setInicioAuditoria(inicioAuditoria + TAMANO_PAGINA)}
        >
          Auditoría siguiente
        </button>
      </div>
      </>}
    </section>
  );
}
