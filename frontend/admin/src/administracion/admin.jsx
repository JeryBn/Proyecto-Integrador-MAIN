import { useCallback, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './estilos/admin.css';
import {Brand,Icon,RoleStrip,accountInitials} from '../diseno/ui.jsx';
import {StitchAccess, UnifiedAccess} from '../diseno/access.jsx';
import {ACCESS_PAGE, prepareUnifiedAccess} from '../diseno/unified-access-client.mjs';
import {AdminDashboard} from '../diseno/admin-dashboard.jsx';
import {AuditView} from '../diseno/audit-view.jsx';
import '../diseno/modernism.css';
import './estilos/admin-design.css';
import '../estilos/academic-theme.css';
import '../diseno/stitch-exact.css';
import '../diseno/model-shell.css';
import { CommunityAdmin } from './cuentas/community-admin.jsx';
import { AcademicAdmin } from './gestion-academica/academic-admin.jsx';
import { ReviewerPortal } from './revision/reviewer-portal.jsx';
import { SchoolAdmin } from './gestion-escolar/school-admin.jsx';
import { AdminAssistant } from './assistant.jsx';

/* ---------- Acceso a la API ---------- */
let csrf = null;
async function loadCsrf() {
  const r = await fetch('/api/admin/csrf', { credentials: 'same-origin' });
  if (!r.ok) throw new Error('No se pudo obtener el token de seguridad.');
  csrf = await r.json();
}
class ApiError extends Error {
  constructor(status, code, message, fields) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields || {};
  }
}
async function api(path, { method = 'GET', json, form, expectedStatus } = {}) {
  const headers = { Accept: 'application/json' };
  let body;
  if (method !== 'GET') {
    if (!csrf) await loadCsrf();
    headers[csrf.headerName] = csrf.token;
    if (json !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(json);
    }
    if (form) body = new URLSearchParams(form);
  }
  let r;
  try {
    r = await fetch('/api/admin' + path, { method, headers, body, credentials: 'same-origin' });
  } catch {
    throw new ApiError(0, 'NETWORK', 'No hay conexión con el servidor.');
  }
  const text = await r.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    /* sin JSON */
  }
  if (!r.ok) {
    const e = data?.error || {};
    throw new ApiError(
      r.status,
      e.code || 'ERROR',
      e.message || 'Ocurrió un error.',
      e.fields || data?.fields,
    );
  }
  if (expectedStatus !== undefined && (r.status !== expectedStatus || !data)) {
    throw new ApiError(r.status, 'UNCONFIRMED_RESULT', 'No se pudo confirmar el alta. Busca la cuenta antes de volver a registrarla.');
  }
  return data;
}
function returnToAccess() {
  prepareUnifiedAccess().then(() => location.replace(ACCESS_PAGE)).catch(() => {});
}
const sessionLost = (x) => x.status === 401 || x.status === 403;
const fmtFecha = (s) => (s ? String(s).replace('T', ' ').slice(0, 16) : '');

/* ---------- Login ---------- */
function Login({ notice, onOk }) {
  const [u, setU] = useState('');
  const [p, setP] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setErr('');
    setBusy(true);
    try {
      // La página puede seguir abierta tras reiniciar servidor o cambiar sesión en otra pestaña.
      await loadCsrf();
      await api('/login', { method: 'POST', form: { username: u, password: p } });
      await loadCsrf(); // la sesión cambió: hay que pedir un token nuevo
      const perfil = await api('/perfil');
      onOk(perfil);
    } catch (x) {
      setErr(
        x.status === 401
          ? 'Usuario o contraseña incorrectos.'
          : x.status === 403
            ? 'Esta cuenta no tiene acceso de administración.'
            : x.message,
      );
      setP('');
      try {
        await loadCsrf();
      } catch {
        /* se reintenta al enviar */
      }
    } finally {
      setBusy(false);
    }
  }

  return <StitchAccess admin username={u} password={p} onUsername={setU} onPassword={setP} onSubmit={submit} busy={busy} error={err} notice={notice}/>;
}

/* ---------- Listado ---------- */
const PAGE = 10;
function Lista({onOpen, onExpire, reload, onNew}) {
  const [off, setOff] = useState(0);
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');

  const [query, setQuery] = useState('');
  const [course, setCourse] = useState('');
  const [courses, setCourses] = useState([]);
  const [courseTotal, setCourseTotal] = useState(null);
  useEffect(() => {
    let alive = true;
    api('/cursos?limit=100').then(result => {
      if (alive) {
        setCourses(result.items);
        setCourseTotal(result.total);
      }
    }).catch(error => {
      if (alive && sessionLost(error)) onExpire();
    });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    let alive = true;
    setData(null); setErr('');
    const params = new URLSearchParams({offset: off, limit: PAGE, q: query, cursoId: course});
    api(`/actividades?${params}`)
      .then(d => alive && setData(d))
      .catch(x => { if (alive) (sessionLost(x) ? onExpire() : setErr(x.message)); });
    return () => { alive = false; };
  }, [off, reload, query, course]);

  const hasPrev = off > 0, hasNext = data && off + PAGE < data.total;
  return (
    <section>
      <div className="section-heading"><div><span className="eyebrow">GESTIÓN ACADÉMICA</span><h2>Actividades <span className="count-badge">{data?.total ?? 0}</span></h2><p>Organiza las actividades y consulta la información de tus cursos.</p></div><button className="primary" onClick={onNew}>+ Nueva actividad</button></div>
      <section className="admin-summary" aria-label="Resumen de actividades y cursos">
        <article>
          <span>{query.trim() || course ? 'Actividades encontradas' : 'Actividades registradas'}</span>
          <strong>{data ? data.total : '—'}</strong>
          <small>{query.trim() || course ? 'Según tu búsqueda y curso seleccionado' : 'En todos los cursos'}</small>
        </article>
        <article>
          <span>Cursos registrados</span>
          <strong>{courseTotal ?? '—'}</strong>
          <small>Disponibles para organizar las actividades</small>
        </article>
      </section>
      <div className="card activity-filters">
        <div>
        <label htmlFor="activity-query">Buscar por título</label>
        <input id="activity-query" type="search" maxLength={150} value={query}
          onChange={event => { setOff(0); setQuery(event.target.value); }} />
        </div>
        <div>
        <label htmlFor="activity-course">Filtrar por curso</label>
        <select id="activity-course" value={course}
          onChange={event => { setOff(0); setCourse(event.target.value); }}>
          <option value="">Todos los cursos</option>
          {courses.map(item => <option key={item.id} value={item.id}>{item.nombre}</option>)}
        </select>
        </div>
      </div>
      {err && <p className="err" role="alert">{err}</p>}
      {!data && !err && <p role="status">Cargando actividades…</p>}
      {data?.total === 0 && <p>{query.trim() || course ? 'No hay actividades que coincidan.' : 'Aún no hay actividades registradas.'}</p>}
      {data?.total > 0 && <>
      <div className="scroll">
        <table>
          <thead><tr><th>ID</th><th>Título</th><th>Curso</th><th>Docente</th><th>Fecha límite</th><th><span className="sr">Acciones</span></th></tr></thead>
          <tbody>
            {data.items.map(a => (
              <tr key={a.id}>
                <td className="record-id">{a.id}</td><td className="activity-title">{a.titulo}</td><td>{a.curso}</td><td>{a.docente}</td><td className="deadline-cell">{fmtFecha(a.fechaLimite)}</td>
                <td><button className="link detail-link" onClick={() => onOpen(a.id)} aria-label={`Ver detalle de ${a.titulo}`}>Ver detalle <span aria-hidden="true">↗</span></button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pager">
        <button disabled={!hasPrev} onClick={() => setOff(off - PAGE)}>Anterior</button>
        <span>{off + 1}–{Math.min(off + PAGE, data.total)} de {data.total}</span>
        <button disabled={!hasNext} onClick={() => setOff(off + PAGE)}>Siguiente</button>
      </div>
      </>}
    </section>
  );
}

/* ---------- Detalle ---------- */
function Detalle({ id, notice, onBack, onExpire, onEdit }) {
  const [a, setA] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    let alive = true;
    setA(null);
    setErr('');
    api(`/actividades/${id}`)
      .then((d) => alive && setA(d))
      .catch((x) => {
        if (alive) sessionLost(x) ? onExpire() : setErr(x.message);
      });
    return () => {
      alive = false;
    };
  }, [id]);

  return (
    <section>
      <button className="link" onClick={onBack}>
        ← Volver al listado
      </button>
      {notice && (
        <p className="ok" role="status">
          {notice}
        </p>
      )}
      {err && (
        <p className="err" role="alert">
          {err}
        </p>
      )}
      {!a && !err && <p role="status">Cargando…</p>}
      {a && (
        <article className="card">
          <h2>{a.titulo}</h2>
          <button onClick={() => onEdit(a)}>Editar actividad</button>
          <dl>
            <dt>ID</dt>
            <dd>{a.id}</dd>
            <dt>Curso</dt>
            <dd>
              {a.curso} (ID {a.cursoId})
            </dd>
            <dt>Docente</dt>
            <dd>{a.docente}</dd>
            <dt>Fecha límite</dt>
            <dd>{fmtFecha(a.fechaLimite)}</dd>
            <dt>Descripción</dt>
            <dd>{a.descripcion}</dd>
          </dl>
        </article>
      )}
    </section>
  );
}

/* ---------- Formulario ---------- */
const num = (v) => {
  const s = v.trim();
  if (s === '') return null;
  if (!/^\d+$/.test(s)) return s; // el servidor responde "Usa un entero JSON"
  const n = Number(s);
  return Number.isSafeInteger(n) ? n : s;
};
function Campo({ name, label, error, children }) {
  return (
    <div className="campo">
      <label htmlFor={name}>{label}</label>
      {children}
      {error && (
        <p className="err" id={name + '-err'}>
          {error}
        </p>
      )}
    </div>
  );
}
function Formulario({ onCreated, onBack, onExpire, activity }) {
  const [cursos, setCursos] = useState(null);
  const [f, setF] = useState({ cursoId: activity ? String(activity.cursoId) : '', titulo: activity?.titulo ?? '', descripcion: activity?.descripcion ?? '', fechaLimite: activity?.fechaLimite ?? '' });
  const [fields, setFields] = useState({});
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  useEffect(() => {
    let alive = true;
    api('/cursos?offset=0&limit=100')
      .then((d) => alive && setCursos(d.items))
      .catch((x) => {
        if (alive) sessionLost(x) ? onExpire() : setErr(x.message);
      });
    return () => {
      alive = false;
    };
  }, []);

  async function crearActividad(evento) {
    evento.preventDefault();
    setErr('');
    setFields({});
    setBusy(true);

    let fechaLimite = f.fechaLimite;
    if (fechaLimite.length === 16) {
      fechaLimite += ':00';
    }

    const datosActividad = {
      cursoId: num(f.cursoId),
      titulo: f.titulo,
      descripcion: f.descripcion,
      fechaLimite,
    };

    try {
      const actividad = await api(activity ? `/actividades/${activity.id}` : '/actividades', {
        method: activity ? 'PUT' : 'POST',
        json: datosActividad,
      });
      onCreated(actividad.id);
    } catch (errorDeApi) {
      if (errorDeApi.status === 401) {
        return onExpire();
      }

      setFields(errorDeApi.fields);
      if (errorDeApi.status !== 409 && Object.keys(errorDeApi.fields).length > 0) {
        setErr('Revisa los campos marcados.');
      } else {
        setErr(errorDeApi.message);
      }
    } finally {
      setBusy(false);
    }
  }

  const inv = (k) => ({
    'aria-invalid': !!fields[k],
    'aria-describedby': fields[k] ? k + '-err' : undefined,
  });
  return (
    <section>
      <button className="link" onClick={onBack}>
        ← Volver al listado
      </button>
      <h2>{activity ? 'Editar actividad' : 'Nueva actividad'}</h2>
      <form className="card" onSubmit={crearActividad} noValidate>
        {err && (
          <p className="err" role="alert">
            {err}
          </p>
        )}
        <Campo name="cursoId" label="Curso" error={fields.cursoId}>
          <select
            id="cursoId"
            value={f.cursoId}
            onChange={set('cursoId')}
            disabled={!cursos}
            {...inv('cursoId')}
          >
            <option value="">{cursos ? 'Selecciona un curso' : 'Cargando cursos…'}</option>
            {(cursos || []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.nombre} — {c.docente}
              </option>
            ))}
          </select>
        </Campo>
        <Campo name="titulo" label="Título (máx. 150)" error={fields.titulo}>
          <input id="titulo" value={f.titulo} onChange={set('titulo')} {...inv('titulo')} />
        </Campo>
        <Campo name="descripcion" label="Descripción (máx. 2000)" error={fields.descripcion}>
          <textarea
            id="descripcion"
            rows="4"
            value={f.descripcion}
            onChange={set('descripcion')}
            {...inv('descripcion')}
          />
        </Campo>
        <Campo name="fechaLimite" label="Fecha límite (hora de Lima)" error={fields.fechaLimite}>
          <input
            id="fechaLimite"
            type="datetime-local"
            value={f.fechaLimite}
            onChange={set('fechaLimite')}
            {...inv('fechaLimite')}
          />
        </Campo>
        <button type="submit" disabled={busy}>
          {busy ? 'Guardando…' : activity ? 'Guardar cambios' : 'Crear actividad'}
        </button>
      </form>
    </section>
  );
}

/* ---------- App ---------- */
function NavIcon({ kind }) {
  const paths = {
    list: 'M8 6h12M8 12h12M8 18h12M3 6h.01M3 12h.01M3 18h.01',
    new: 'M12 5v14M5 12h14',
    community:
      'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M18 8a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-3.87M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    academic: 'M3 4h7a3 3 0 0 1 3 3v14a4 4 0 0 0-4-2H3ZM21 4h-5a3 3 0 0 0-3 3v14a4 4 0 0 1 4-2h4Z',
    review: 'm12 3 8 4v5c0 5-8 9-8 9s-8-4-8-9V7Zm-4 9 3 3 5-6',
  };
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[kind]} />
    </svg>
  );
}
function App() {
  const [auth, setAuth] = useState('checking');
  const [user, setUser] = useState('');
  const [notice, setNotice] = useState('');
  const [view, setView] = useState({ name: 'dashboard' });
  const [assistantUser, setAssistantUser] = useState('');
  useEffect(()=>{
    let active=true;
    setAssistantUser('');
    if(auth==='in'&&user?.rol==='ADMIN'&&!user.mustChangePassword){
      api('/v1/assistant').then(status=>{
        if(active&&status?.enabled)setAssistantUser(user.usuario);
      }).catch(()=>{});
    }
    return ()=>{active=false;};
  },[auth,user]);
  const [reload, setReload] = useState(0);

  const expire = useCallback(() => {
    setAuth('out');
    setView({ name: 'list' });
    setNotice('Tu sesión expiró. Ingresa de nuevo.');
    returnToAccess();
  }, []);

  useEffect(() => {
    (async () => {
      try {
        await loadCsrf();
        const p = await api('/perfil');
        setUser(p);
        setAuth('in');
      } catch {
        setAuth('out');
      }
    })();
  }, []);

  async function logout() {
    setNotice('');
    try {
      // Otra pestaña puede haber renovado la sesión y el token CSRF.
      await loadCsrf();
      try {
        await api('/logout', { method: 'POST' });
      } catch (x) {
        if (x.status !== 403) throw x;
        await loadCsrf();
        await api('/logout', { method: 'POST' });
      }
    } catch (x) {
      if (x.status !== 401) {
        setNotice(
          'No se pudo confirmar el cierre de sesión. Comprueba la conexión y vuelve a intentarlo.',
        );
        return;
      }
    }
    setAuth('out');
    setView({ name: 'list' });
    setNotice('Sesión cerrada.');
    returnToAccess();
  }

  function confirmarIngreso(usuario) {
    setUser(usuario);
    setView({name:'dashboard'});
    requestAnimationFrame(()=>window.scrollTo(0,0));
    setNotice('');
    setAuth('in');
  }

  function abrirListado() {
    setNotice('');
    setView({ name: 'list' });
    setReload((revisionActual) => revisionActual + 1);
  }

  function abrirFormulario() {
    setNotice('');
    setView({ name: 'new' });
  }

  function abrirDetalle(id) {
    setNotice('');
    setView({ name: 'detail', id });
  }

  function mostrarActividadCreada(id) {
    setNotice(view.activity ? 'Actividad editada correctamente.' : 'Actividad creada correctamente.');
    setView({ name: 'detail', id });
  }

  if (auth === 'checking') {
    return (
      <p role="status" className="card narrow">
        Cargando…
      </p>
    );
  }
  if (auth === 'out') {
    return <Login notice={notice} onOk={confirmarIngreso} />;
  }
  if (user.rol === 'REVIEWER' || user.mustChangePassword) {
    return (
      <ReviewerPortal
        profile={user}
        api={api}
        onUpdated={setUser}
        onLogout={logout}
        notice={notice}
      />
    );
  }

  return (
    <div className="admin-shell modernism" data-role="ADMIN">
      <a className="skip-link" href="#admin-content">
        Saltar al contenido
      </a>
      <header className="admin-sidebar">
        <Brand href="#"/>
        <p className="nav-label">MENÚ PRINCIPAL</p>
        <nav aria-label="Administración">{[['dashboard','grid','Panel General'],['community','users','Usuarios'],['school','school','Gestión Escolar'],['enrollments','user','Matrículas'],['audit','shield','Auditoría']].map(([name,icon,label])=><button className="link" key={name} aria-current={view.name===name?'page':undefined} onClick={()=>setView({name})}><Icon name={icon}/>{label}</button>)}</nav>
        <details className="admin-more"><summary>Más herramientas</summary><button className="link" onClick={abrirListado}>Actividades</button><button className="link" onClick={abrirFormulario}>Nueva actividad</button><button className="link" onClick={()=>setView({name:'academic'})}>Cursos y vínculos académicos</button><a href="/moderation.html">Revisar contenido</a></details>
        <details className="profile-menu admin-profile-menu"><summary className="sidebar-account" aria-label="Opciones de perfil">
          <span className="user-avatar" aria-hidden="true">
            {accountInitials(user.nombre||user.usuario)}
          </span>
          <div>
            <strong>{user.nombre||user.usuario}</strong>
            <small>Administración</small>
          </div><Icon name="settings"/>
        </summary><div className="profile-options">
        <button className="logout-button" onClick={logout}>
          Cerrar sesión <span aria-hidden="true">↗</span>
        </button></div></details>
      </header>
      <div className="admin-workspace">
        <div className="admin-topbar"><RoleStrip role="ADMIN"/><div className="admin-topbar-account">
          {assistantUser===user.usuario&&<button type="button" className="assistant-trigger admin-assistant-label" aria-label="Asistente COLEGIA" title="Asistente COLEGIA" aria-pressed={view.name==='assistant'} onClick={()=>setView({name:'assistant'})}><Icon name="spark"/><span>Asistente COLEGIA</span></button>}
          <span className="admin-notice-indicator" aria-label="Notificaciones"><Icon name="bell"/></span><span className="modern-avatar">{accountInitials(user.nombre||user.usuario)}</span></div></div>
        <main id="admin-content" tabIndex={-1}>
          {view.name === 'dashboard' && <AdminDashboard api={api} onExpire={expire} onNavigate={(name, focus)=>setView({name, focus})}/>}
          {view.name === 'assistant' && assistantUser===user.usuario && <AdminAssistant onBack={()=>setView({name:'dashboard'})} onExpire={expire}/>}
          {['school','enrollments'].includes(view.name) && <SchoolAdmin api={api} onExpire={expire} initialTab={view.name==='enrollments'?'Aulas y matrículas':'Resumen'} />}
          {view.name === 'audit' && <AuditView api={api} onExpire={expire}/>}
          {view.name === 'academic' && <AcademicAdmin api={api} onExpire={expire} />}
          {notice && view.name !== 'detail' && <p role="status">{notice}</p>}
          {view.name === 'community' && (
            <CommunityAdmin api={api} onExpire={expire} currentUser={user.usuario}
              focusCreate={view.focus === 'create-account'} focusUser={view.focus?.username} />
          )}
          {view.name === 'list' && (
            <Lista
              reload={reload}
              onExpire={expire}
              onNew={abrirFormulario}
              onOpen={abrirDetalle}
            />
          )}
          {view.name === 'detail' && (
            <Detalle onEdit={activity => setView({ name: 'edit', activity })} id={view.id} notice={notice} onExpire={expire} onBack={abrirListado} />
          )}
          {['new', 'edit'].includes(view.name) && (
            <Formulario
              activity={view.activity}
              onExpire={expire}
              onBack={() => setView(view.activity ? { name: 'detail', id: view.activity.id } : { name: 'list' })}
              onCreated={mostrarActividadCreada}
            />
          )}
        </main>
        <footer className="admin-footer">
          COLEGIA · Gestión académica <span>Un espacio para aprender y conectar.</span>
        </footer>
      </div>
    </div>
  );
}

createRoot(document.getElementById('root')).render(
  location.pathname === ACCESS_PAGE ? <UnifiedAccess /> : <App />,
);
