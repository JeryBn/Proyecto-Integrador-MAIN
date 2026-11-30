import {useEffect, useState} from 'react';
import {userApi} from '../datos/user-api.mjs';
import {TeacherPerformance} from './teacher-performance.jsx';
import {StudentSchoolReport} from './student-school-report.jsx';

async function api(path, body) {
  return userApi.call('/api/v1/'+path,{method:body?'PUT':'GET',json:body});
}
const emptyGrade={studentId:'',assessment:'',score:'',maximum:'20',expectedVersion:-1};
const hasVersion=grade=>Number.isSafeInteger(grade?.version)&&grade.version>=0;
export function Academic({profile}) {
  const [agenda,setAgenda]=useState(null),[grades,setGrades]=useState([]),[error,setError]=useState('');
  const [course,setCourse]=useState(''),[roster,setRoster]=useState([]),[revision,setRevision]=useState(0);
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  const [rosterState,setRosterState]=useState('idle');
  const [form,setForm]=useState(emptyGrade),[conflict,setConflict]=useState(null),[latest,setLatest]=useState(null);
  const teacher=profile?.rol==='Docente';
  useEffect(()=>{
    if(!profile)return;
    let active=true;setError('');setAgenda(null);
    Promise.all([api('agenda'),profile.rol==='Alumno'?api('grades'):Promise.resolve([])])
      .then(([a,g])=>{if(active){setAgenda(a);setGrades(g);if(teacher)setCourse(v=>a.courses.some(c=>String(c.id)===v)?v:String(a.courses[0]?.id||''));}}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[profile,revision]);
  useEffect(()=>{
    let active=true;setRoster([]);setForm(emptyGrade);setConflict(null);setLatest(null);
    if(teacher && course){setRosterState('loading');api(`teaching/courses/${course}/grades`).then(r=>{if(active){setRoster(r);setRosterState('ready');}}).catch(e=>{if(active){setError(e.message);setRosterState('error');}});}
    return ()=>{active=false;};
  },[course,teacher,revision]);
  const list=gs=>gs.length?<ul>{gs.map(g=><li key={g.id}><strong>{g.assessment}</strong>: {g.score} / {g.maximum}</li>)}</ul>:<p>Aún no se registraron notas.</p>;
  return <section className="list-panel academic" aria-label="Cursos y notas"><h1>Cursos y notas</h1>
    <button disabled={busy} onClick={()=>setRevision(v=>v+1)}>Actualizar cursos y notas</button>
    {error && <div role="alert"><p>{error}</p><button onClick={()=>setRevision(v=>v+1)}>Actualizar cursos</button></div>}
    {notice && <p role="status">{notice}</p>}
    {profile?.rol==='Alumno'&&<StudentSchoolReport revision={revision}/>}
    {!agenda && !error && <p role="status">Cargando cursos…</p>}
    {agenda && <>
      {teacher && agenda.courses.length>0 && <>
        <label>Curso para consultar el rendimiento<select value={course} onChange={e=>{setCourse(e.target.value);setError('');setNotice('');}}>{agenda.courses.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        {rosterState==='loading'&&<p role="status">Cargando notas para la gráfica…</p>}
        {rosterState==='ready'&&<TeacherPerformance key={course} roster={roster} courseName={agenda.courses.find(c=>String(c.id)===course)?.name}/>}
      </>}
      {profile?.rol==='Familiar'&&<><h2>Estudiantes vinculados</h2>{agenda.students.length?<ul>{agenda.students.map(s=><li key={s.id}>{s.name}</li>)}</ul>:<p>No tienes parentescos verificados.</p>}</>}
      {!agenda.courses.length && <p>No tienes cursos autorizados.</p>}
      {agenda.courses.map(c=><article className="activity-card" key={c.id}><div><h2>{c.name}</h2><p>Docente: {c.teacher}</p>
        {profile?.rol==='Alumno' && list(grades.find(g=>g.courseId===c.id)?.grades || [])}
        {teacher && <button disabled={busy} onClick={()=>{setCourse(String(c.id));setError('');setNotice('');}}>Registrar y editar notas de {c.name}</button>}
      </div></article>)}
      <h2>Horario</h2>{!agenda.timetable.length?<p>No hay horarios registrados.</p>:<ul>{agenda.timetable.map(t=><li key={t.id}>{['','Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'][t.dayOfWeek]} {t.startsAt}–{t.endsAt} · {t.course} · {t.classroom}</li>)}</ul>}
      {teacher && course && <section><h2>Notas del curso seleccionado</h2>
        {roster.map(s=><article key={s.studentId} className="activity-card"><div><h3>{s.name}</h3>{list(s.grades)}
          <button disabled={busy} onClick={()=>{setConflict(null);setLatest(null);setForm({...emptyGrade,studentId:String(s.studentId)});}}>Nueva nota para {s.name}</button>
          {s.grades.map(g=><button disabled={busy||!hasVersion(g)} key={g.id} onClick={()=>{setConflict(null);setLatest(null);setForm({studentId:String(s.studentId),assessment:g.assessment,score:String(g.score),maximum:String(g.maximum),expectedVersion:g.version});}}>Editar {g.assessment} de {s.name}</button>)}
        </div></article>)}
        {!roster.length && <p>No hay estudiantes cargados. Actualiza para volver a consultar.</p>}
        {form.studentId && <form onSubmit={async e=>{e.preventDefault();if(conflict)return;setBusy(true);setError('');setNotice('');
          try {await api(`teaching/courses/${course}/grades`,{...form,studentId:Number(form.studentId),score:Number(form.score),maximum:Number(form.maximum),expectedRecordedAt:'REQUIRES_REVISION'});setNotice('Nota guardada. El estudiante puede verla en la app y en la web.');setRevision(v=>v+1);}
          catch(e){if(e.status===409){setConflict(e.message);setLatest(null);}else setError(e.message);}finally{setBusy(false);}
        }}><fieldset disabled={busy}><legend>Evaluación de {roster.find(s=>String(s.studentId)===form.studentId)?.name}</legend>
          <label>Evaluación<input required maxLength="120" readOnly={form.expectedVersion!==-1||!!conflict} value={form.assessment} onChange={e=>setForm({...form,assessment:e.target.value})}/></label>
          <label>Nota<input required type="number" min="0" max={form.maximum} step="0.01" value={form.score} onChange={e=>setForm({...form,score:e.target.value})}/></label>
          <label>Escala máxima<input required type="number" min="0.01" max="1000" step="0.01" value={form.maximum} onChange={e=>setForm({...form,maximum:e.target.value})}/></label>
          {conflict&&<div role="alert"><p>{conflict}</p><button type="button" onClick={async()=>{setBusy(true);setError('');try{
            const current=await api(`teaching/courses/${course}/grades`);setRoster(current);
            const row=current.find(s=>String(s.studentId)===form.studentId)?.grades.find(g=>g.assessment===form.assessment);
            setLatest(hasVersion(row)?row:null);
            if(!hasVersion(row))setError('No hay una revisión disponible para esta evaluación.');
          }catch(e){setError(e.message);}finally{setBusy(false);}}}>Consultar nota actual</button>
          {latest&&<><p>Nota actual: {latest.score} / {latest.maximum}. Tu borrador se conserva.</p>
            <button type="button" onClick={()=>{setForm({...form,expectedVersion:latest.version});setConflict(null);setLatest(null);}}>Usar revisión actual</button></>}</div>}
          <p>No se calcula un promedio oficial. Si otra persona cambia la nota, actualiza el curso antes de reintentar.</p><button type="submit" disabled={!!conflict}>{busy?'Guardando…':'Guardar nota'}</button>
        </fieldset></form>}
      </section>}
    </>}
  </section>;
}
