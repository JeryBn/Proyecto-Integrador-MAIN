import {useEffect, useRef, useState} from 'react';
import {AcademicAdmin} from '../gestion-academica/academic-admin.jsx';
import {observeDirectory} from '../cuentas/user-directory-client.mjs';
import {attendanceNeedsReview, canSaveAttendance, editAttendance, hasAttendanceChange, makeAttendanceRows,
  markPendingPresent, mergeAttendance, resolveAttendance, saveAttendanceRows} from './attendance-draft.mjs';

const roomName = r => `${r.level === 'PRIMARIA' ? 'Primaria' : 'Secundaria'} · ${r.grade}° ${r.section}`;
function localDate() {
  const parts = new Intl.DateTimeFormat('es-PE',{
    timeZone:'America/Lima', year:'numeric', month:'2-digit', day:'2-digit',
  }).formatToParts(new Date());
  return ['year','month','day'].map(type=>parts.find(part=>part.type===type).value).join('-');
}
const emptyCatalog = {years:[], periods:[], classrooms:[], courses:[], teachers:[]};
const attendanceLabels = {PRESENT:'Presente', LATE:'Tardanza', ABSENT:'Falta', JUSTIFIED:'Justificada'};
const recoveryLabels = {PENDING:'Pendiente', IN_PROGRESS:'En proceso', COMPLETED:'Finalizada'};
const schoolTabs = ['Resumen','Aulas y matrículas','Cursos','Notas','Asistencia'];

function Field({label, children}) { return <label className="school-field"><span>{label}</span>{children}</label>; }
function Select({label, value, onChange, items, placeholder='Selecciona…'}) {
  return <Field label={label}><select required value={value} onChange={e=>onChange(e.target.value)}><option value="">{placeholder}</option>{items.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></Field>;
}
function Table({headers, children, empty}) { return <div className="school-table"><table><thead><tr>{headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table>{empty && <p className="school-empty">No hay registros para esta selección.</p>}</div>; }

function AttendanceResult({row, onResolve}) {
  const result = row.outcome;
  if (result?.type === 'uncertain') return 'Guardado sin confirmar. Consulta los registros antes de reintentar.';
  if (result?.type === 'error') return result.message;
  if (result?.type === 'saved') return 'Guardado';
  if (result?.type === 'confirmed') return 'Confirmado en el servidor';
  if (result?.type === 'conflict') {
    const current = result.current;
    return <div>
      <p>Otra sesión cambió este registro. Tu borrador se conserva.</p>
      {current ? <>
        <p>En el servidor: {attendanceLabels[current.status] || 'Pendiente'}{current.note && ' · '+current.note}</p>
        <button type="button" onClick={()=>onResolve(false)}>Usar registro del servidor</button>
        <button type="button" onClick={()=>onResolve(true)}>Conservar mi borrador</button>
      </> : <p>Consulta los registros para comparar las versiones.</p>}
    </div>;
  }
  return hasAttendanceChange(row) ? 'Sin guardar' : '';
}

function AttendanceTable({api, classroomId, date, guard}) {
  const [rows,setRows]=useState(null);
  const [error,setError]=useState('');
  const [report,setReport]=useState(null);
  const [busy,setBusy]=useState(false);
  const working=useRef(false);
  const params=new URLSearchParams({classroomId,date});
  const path='/school/attendance?'+params;
  const dirty=rows?.some(hasAttendanceChange);
  useEffect(()=>{
    let current=true;
    Promise.all([api('/school/enrollments?'+params),api(path)])
      .then(([enrollments,records])=>{if(current)setRows(makeAttendanceRows(enrollments,records));})
      .catch(failure=>{if(current)setError(failure.message);});
    return()=>{current=false;};
  },[api,path]);
  useEffect(()=>{
    guard.current=()=>!working.current && (!dirty || window.confirm('Hay cambios de asistencia sin guardar. ¿Descartar los cambios y continuar?'));
    return()=>{guard.current=null;};
  },[guard,dirty]);
  useEffect(()=>{
    if(!dirty && !busy)return;
    const warn=event=>{event.preventDefault();event.returnValue='';};
    window.addEventListener('beforeunload',warn);
    return()=>window.removeEventListener('beforeunload',warn);
  },[dirty,busy]);
  async function perform(action) {
    if(working.current)return;
    working.current=true;setBusy(true);setError('');
    try{await action();}
    catch(failure){setError(failure.message);}
    finally{working.current=false;setBusy(false);}
  }
  function change(id, apply) {
    if(working.current)return;
    setRows(items=>items.map(row=>row.id===id?apply(row):row));
  }
  function refresh() {
    perform(async()=>{
      const records=await api(path);
      if(rows)setRows(items=>mergeAttendance(items,records));
      else {
        const enrollments=await api('/school/enrollments?'+params);
        setRows(makeAttendanceRows(enrollments,records));
      }
      setReport(null);
    });
  }
  function saveChanges() {
    perform(async()=>{
      const attempted=new Set(rows.filter(canSaveAttendance).map(row=>row.id));
      const result=await saveAttendanceRows(rows,date,{
        post:json=>api('/school/attendance',{method:'POST',json}), read:()=>api(path),
      });
      setRows(result);
      const saved=result.filter(row=>attempted.has(row.id)&&['saved','confirmed'].includes(row.outcome?.type)).length;
      setReport({saved,failed:attempted.size-saved});
    });
  }
  const counts={PRESENT:0,LATE:0,ABSENT:0,JUSTIFIED:0,'':0};
  for(const row of rows || [])counts[row.draft.status]++;
  return <section aria-label="Asistencia del aula">
    {error&&<p className="err" role="alert">{error}</p>}
    {!rows && !error && <p role="status">Cargando asistencia…</p>}
    {rows&&<>
      <p>{Object.entries({...attendanceLabels,'':'Pendiente'}).map(([status,label])=><span key={status}>{label} {counts[status]} · </span>)}{rows.filter(hasAttendanceChange).length} sin guardar</p>
      <Table headers={['Estudiante','Estado','Observación opcional','Resultado']} empty={!rows.length}>
        {rows.map(row=>{
          const disabled=busy||attendanceNeedsReview(row);
          return <tr key={row.id}>
            <td>{row.name}</td>
            <td><select aria-label={'Estado de '+row.name} value={row.draft.status} disabled={disabled}
              onChange={event=>{const status=event.target.value;change(row.id,item=>editAttendance(item,{status}));}}>
              <option value="" disabled={!!row.saved.status}>Pendiente</option>
              {Object.entries(attendanceLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
            </select></td>
            <td><input aria-label={'Observación de '+row.name} maxLength={500} value={row.draft.note} disabled={disabled}
              onChange={event=>{const note=event.target.value;change(row.id,item=>editAttendance(item,{note}));}}/></td>
            <td><fieldset disabled={busy} style={{border:0,margin:0,padding:0}}>
              <AttendanceResult row={row} onResolve={keep=>change(row.id,item=>resolveAttendance(item,keep))}/>
            </fieldset></td>
          </tr>;
        })}
      </Table>
      <button type="button" disabled={busy||!rows.some(row=>!row.saved.status&&!row.draft.status&&!attendanceNeedsReview(row))}
        onClick={()=>{if(!working.current)setRows(markPendingPresent);}}>Marcar pendientes como presentes</button>
      <button type="button" disabled={busy||!rows.some(canSaveAttendance)} onClick={saveChanges}>Guardar asistencia</button>
    </>}
    <button type="button" disabled={busy||(!rows&&!error)} onClick={refresh}>Consultar registros del servidor</button>
    {report&&<p className={report.failed?'err':'ok'} role="status">Registros guardados o confirmados: {report.saved}. Registros con error o sin confirmar: {report.failed}.</p>}
  </section>;
}

function ClassroomEditor({ year, room, busy, onSave, onClose }) {
  const [level,setLevel]=useState(room?.level ?? 'SECUNDARIA');
  const [grade,setGrade]=useState(String(room?.grade ?? 1));
  const grades=level==='PRIMARIA'?[1,2,3,4,5,6]:[1,2,3,4,5];
  function submit(event) {
    const form=Object.fromEntries(new FormData(event.currentTarget));
    const value={yearId:Number(year),level,grade:Number(grade),section:form.section,
      gradingMode:form.mode,maximum:Number(form.maximum),passingScore:Number(form.passing),
      passingAchievement:form.achievement};
    if (room) value.expectedRevision=room.revision;
    onSave(event,room?'classrooms/'+room.id:'classrooms',value,onClose,room?'PUT':'POST');
  }
  return <section className="card">
    <h3>{room?'Editar aula '+roomName(room):'Crear aula en '+(year||'un año escolar')}</h3>
    <p>El criterio identifica a quién acompañar. La promoción se gestiona por separado.</p>
    <form className="school-grid" onSubmit={submit}>
      <Select label="Nivel" value={level} onChange={value=>{setLevel(value);setGrade('1');}}
        items={['PRIMARIA','SECUNDARIA'].map(key=>[key,key==='PRIMARIA'?'Primaria (1° a 6°)':'Secundaria (1° a 5°)'])}/>
      <Select label="Grado" value={grade} onChange={setGrade} items={grades.map(key=>[key,key+'°'])}/>
      <Field label="Sección"><input name="section" maxLength="20" defaultValue={room?.section??'A'} required/></Field>
      <Field label="Calificación"><select name="mode" defaultValue={room?.grading_mode??'LITERAL'}><option value="LITERAL">AD / A / B / C</option><option value="NUMERIC">Numérica</option></select></Field>
      <Field label="Escala numérica máxima"><input name="maximum" type="number" min="0.01" max="1000" step="0.01" defaultValue={room?.maximum??20} required/></Field>
      <Field label="Apoyo si la nota es menor que"><input name="passing" type="number" min="0" step="0.01" defaultValue={room?.passing_score??11} required/></Field>
      <Field label="Apoyo si el logro es inferior a"><select name="achievement" defaultValue={room?.passing_achievement??'A'}>{['A','B','AD','C'].map(key=><option key={key}>{key}</option>)}</select></Field>
      <button disabled={busy||!year}>{room?'Guardar aula':'Crear aula'}</button>
      <button type="button" onClick={onClose}>{room?'Cancelar edición':'Cancelar creación'}</button>
    </form>
  </section>;
}

function useSchoolRead(api, path, revision, onExpire) {
  const [response,setResponse]=useState(null);
  useEffect(()=>{
    if(!path)return;
    let active=true;
    api(path)
      .then(data=>{if(active)setResponse({path,revision,data});})
      .catch(error=>{
        if(!active)return;
        if(error.status===401)onExpire();
        else setResponse({path,revision,error:error.message});
      });
    return()=>{active=false;};
  },[api,path,revision,onExpire]);
  return response?.path===path&&response.revision===revision ? response : {};
}

function SchoolReadStatus({result}) {
  return result.error?<p className="err" role="alert">{result.error}</p>:<p role="status">Cargando información del aula…</p>;
}

export function SchoolAdmin({api, onExpire, initialTab='Resumen'}) {
  const [catalog,setCatalog]=useState(emptyCatalog), [year,setYear]=useState(''), [requestedRoom,setRequestedRoom]=useState(''), [requestedPeriod,setPeriod]=useState('');
  const [requestedLevel,setLevel]=useState(''), [requestedGrade,setGrade]=useState('');
  const [classroomEditor,setClassroomEditor]=useState(null);
  const [query,setQuery]=useState(''), [selectedStudent,setSelectedStudent]=useState(null);
  const [candidateOffset,setCandidateOffset]=useState(0), [candidates,setCandidates]=useState(null);
  const [candidateError,setCandidateError]=useState('');
  const [tab,setTab]=useState(schoolTabs.includes(initialTab)?initialTab:'Resumen'), [revision,setRevision]=useState(0), [error,setError]=useState(''), [notice,setNotice]=useState(''), [busy,setBusy]=useState(false);
  const [student,setStudent]=useState(''), [day,setDay]=useState(localDate);
  const [mark,setMark]=useState(null), [recovery,setRecovery]=useState(null);
  const attendanceGuard=useRef(null);
  const [detailedNotes,setDetailedNotes]=useState(false);
  const [plansOpen,setPlansOpen]=useState(false);
  const rooms=catalog.classrooms.filter(r=>String(r.year_id)===year), periods=catalog.periods.filter(p=>String(p.year_id)===year);
  const levels = [...new Set(rooms.map(r => r.level))];
  const level = levels.includes(requestedLevel) ? requestedLevel : levels[0] || '';
  const grades = [...new Set(rooms.filter(r => r.level === level).map(r => String(r.grade)))];
  const grade = grades.includes(requestedGrade) ? requestedGrade : grades[0] || '';
  const sections = rooms.filter(r => r.level === level && String(r.grade) === grade);
  const room = sections.find(r => r.id === requestedRoom) ?? sections[0];
  const roomId = room?.id ?? '';
  const active = catalog.years.find(y => String(y.id) === year)?.active_period_id;
  const period = periods.find(p => p.id === requestedPeriod)?.id
    ?? periods.find(p => p.id === active)?.id ?? periods[0]?.id ?? '';
  const attendanceDay=day && !day.startsWith(year+'-') ? year+'-01-01' : day;
  function changeContext(action) {
    if(!attendanceGuard.current || attendanceGuard.current())action();
  }
  function selectTab(value) {
    if(value===tab)return;
    changeContext(()=>{setTab(value);setNotice('');setError('');});
  }
  useEffect(()=>{selectTab(schoolTabs.includes(initialTab)?initialTab:'Resumen');},[initialTab]);

  function changeYear(value) {
    setYear(value); setLevel(''); setGrade(''); setRequestedRoom(''); setPeriod('');
  }
  function changeRoomFilters(value, setter) {
    setter(value); setRequestedRoom('');
  }
  function fail(e) { if(e.status===401) onExpire(); else setError(e.message); }
  useEffect(()=>{let alive=true; api('/school/catalog?assignableCourses=1').then(c=>{if(alive){setCatalog(c);setYear(v=>v || String(c.years[0]?.id || ''));}}).catch(e=>alive&&fail(e)); return()=>{alive=false;};},[revision]);
  useEffect(() => {
    setSelectedStudent(null); setCandidateOffset(0); setClassroomEditor(null);
  }, [year,roomId]);
  useEffect(() => {
    setCandidates(null);
    setCandidateError('');
    if (tab !== 'Aulas y matrículas' || !roomId) return;
    const params = new URLSearchParams({classroomId: roomId, candidateQuery: query, offset: candidateOffset, limit: 20});
    return observeDirectory(api('/school/enrollments?' + params), setCandidates, failure => {
      if (failure.status === 401) onExpire();
      else setCandidateError(failure.message);
    });
  }, [api, onExpire, roomId, query, candidateOffset, revision, tab]);
  useEffect(()=>{setStudent('');setMark(null);setDetailedNotes(false);setRecovery(null);},[roomId,period]);
  const roomQuery=new URLSearchParams({classroomId:roomId});
  const periodQuery=new URLSearchParams({classroomId:roomId,periodId:period});
  const enrollmentRead=useSchoolRead(api,roomId&&['Resumen','Aulas y matrículas','Notas'].includes(tab)
    ? '/school/enrollments?'+roomQuery : '',revision,onExpire);
  const assignmentRead=useSchoolRead(api,roomId&&['Aulas y matrículas','Cursos','Notas'].includes(tab)
    ? '/school/assignments?'+roomQuery : '',revision,onExpire);
  const overview=useSchoolRead(api,roomId&&period&&tab==='Resumen'
    ? `/school/overview?${periodQuery}&studentId=${encodeURIComponent(student)}` : '',revision,onExpire);
  const marks=useSchoolRead(api,roomId&&period&&tab==='Notas'
    ? `/school/marks?${periodQuery}&includeQuick=1` : '',revision,onExpire);
  const plans=useSchoolRead(api,roomId&&period&&tab==='Notas'&&plansOpen
    ? '/school/recovery?'+roomQuery : '',revision,onExpire);
  const enrollments=enrollmentRead.data??[];
  const assignments=assignmentRead.data??[];
  const recoveries=(plans.data??[]).filter(item=>item.period_id===period);
  const hasEnrollmentAndCourseLists=!!enrollmentRead.data&&!!assignmentRead.data;
  async function save(event,path,payload,after,method='POST') {
    event.preventDefault();setBusy(true);setError('');setNotice('');
    try { await api(`/school/${path}`,{method,json:payload});setNotice('Registro guardado correctamente.');after?.();setRevision(v=>v+1); }
    catch(e){fail(e);} finally{setBusy(false);}
  }
  const values=e=>Object.fromEntries(new FormData(e.currentTarget));
  const grading = (initial={}) => room?.grading_mode==='LITERAL'
    ? <Field label="Nivel de logro"><select name="achievement" defaultValue={initial.achievement||'A'}>{['AD','A','B','C'].map(v=><option key={v}>{v}</option>)}</select></Field>
    : <Field label={`Nota (0 a ${room?.maximum})`}><input name="score" type="number" min="0" max={room?.maximum} step="0.01" required defaultValue={initial.score??''}/></Field>;
  const people = (initial, fixed=false) => <><Field label="Estudiante"><select name="enrollmentId" required disabled={fixed} defaultValue={initial?.enrollment_id||''}><option value="">Selecciona…</option>{enrollments.map(e=><option key={e.id} value={e.id}>{e.student_name} · {e.username}</option>)}</select></Field><Field label="Curso del aula"><select name="assignmentId" required disabled={fixed} defaultValue={initial?.assignment_id||''}><option value="">Selecciona…</option>{assignments.map(a=><option key={a.id} value={a.id}>{a.course_name}</option>)}</select></Field></>;
  const supportsQuick = room?.grading_mode==='NUMERIC' && Number(room.maximum)===20;
  const quickNotes = supportsQuick && !detailedNotes;
  function saveMark(event) {
    const v=values(event);
    const base={periodId:period,expectedVersion:mark?.version??-1};
    const payload=quickNotes ? {
      ...base, entryMode:'QUICK', enrollmentId:mark?.enrollment_id??v.enrollmentId,
      assignmentId:mark?.assignment_id??v.assignmentId, score:Number(v.score),
      ...(mark ? {quickMarkId:mark.id} : {}),
    } : {...v,...base,score:room.grading_mode==='NUMERIC'?Number(v.score):undefined};
    save(event,'marks',payload,()=>setMark(null));
  }
  function assignmentControls() {
    return <>
        <section className="card"><h3>Asignar curso y docente</h3>{!catalog.teachers.length&&<p>Crea una cuenta docente activa en Cuentas y vínculos para asignarla.</p>}<form className="school-grid" onSubmit={e=>{const v=values(e);save(e,'assignments',{classroomId:roomId,courseId:Number(v.course),teacherUsername:v.teacher});}}><Field label="Curso"><select name="course" required><option value="">Selecciona…</option>{catalog.courses.map(c=><option key={c.id} value={c.id}>{c.nombre}</option>)}</select></Field><Field label="Docente"><select name="teacher" required><option value="">Selecciona…</option>{catalog.teachers.map(t=><option key={t.username} value={t.username}>{t.display_name}</option>)}</select></Field><button disabled={busy}>Asignar curso</button></form></section>
        <Table headers={['Curso','Docente']} empty={!assignments.length}>{assignments.map(a=><tr key={a.id}><td>{a.course_name}</td><td>{a.teacher_name}</td></tr>)}</Table>
    </>;
  }

  const missingSecondary = [1,2,3,4,5].filter(number => !rooms.some(r => r.level === 'SECUNDARIA' && r.grade === number));
  return <section className="school-admin">
    <div className="section-heading"><div><span className="eyebrow">COLEGIA · ADMINISTRACIÓN ESCOLAR</span><h2>Seguimiento escolar</h2><p>Aulas, aprendizaje y acompañamiento de primaria y secundaria.</p></div></div>
    <nav className="school-tabs" aria-label="Gestión escolar">{schoolTabs.map(t=><button key={t} aria-current={tab===t?'page':undefined} onClick={()=>selectTab(t)}>{t}</button>)}</nav>
    {error&&<p className="err" role="alert">{error}</p>}{notice&&<p className="ok" role="status">{notice}</p>}
    <div className="card school-grid">
      <Select label="Año escolar" value={year} onChange={value=>changeContext(()=>changeYear(value))} items={catalog.years.map(y=>[y.id,y.name])}/>
      <Select label="Nivel del aula" value={level} onChange={value=>changeContext(()=>{changeRoomFilters(value,setLevel);setGrade('');})}
        items={levels.map(key=>[key,key==='PRIMARIA'?'Primaria':'Secundaria'])}/>
      <Select label="Grado del aula" value={grade} onChange={value=>changeContext(()=>changeRoomFilters(value,setGrade))}
        items={grades.map(key=>[key,key+'°'])}/>
      <Select label="Sección del aula" value={roomId} onChange={value=>changeContext(()=>setRequestedRoom(value))}
        items={sections.map(item=>[item.id,item.section])}/>
      {tab==='Asistencia'
        ? <Field label="Fecha de asistencia"><input type="date" value={year?attendanceDay:''} disabled={!year} required
            min={year+'-01-01'} max={year+'-12-31'} onChange={event=>{
              const value=event.target.value;
              if(!value||value.startsWith(year+'-'))changeContext(()=>setDay(value));
            }}/></Field>
        : tab!=='Cursos'&&<Select label="Periodo" value={period} onChange={setPeriod} items={periods.map(p=>[p.id,p.name])}/>}
      {year && <p>{missingSecondary.length ? 'Grados de Secundaria sin aulas en este año: '+missingSecondary.join(', ')+'.' : 'Los cinco grados de Secundaria tienen aulas registradas.'}</p>}
    </div>
    {tab==='Asistencia' ? (
      room && attendanceDay ? <AttendanceTable key={roomId+'/'+attendanceDay} api={api} classroomId={roomId}
        date={attendanceDay} guard={attendanceGuard}/> : <p>Selecciona un aula y una fecha del año escolar.</p>
    ) : tab==='Cursos' ? <>
      <AcademicAdmin api={api} onExpire={onExpire} coursesOnly teachers={catalog.teachers}
        onCoursesChange={()=>setRevision(value=>value+1)}/>
      {room ? assignmentRead.data?assignmentControls():<SchoolReadStatus result={assignmentRead}/> : <p>Selecciona un aula para asignar cursos.</p>}
    </> : tab==='Aulas y matrículas' ? <>
        <section className="card">
          <h3>Año y periodos</h3>
          <form className="school-grid" onSubmit={e=>{
            const v=values(e);
            save(e,'years',{year:Number(v.year),periodCount:Number(v.periodCount)},()=>changeYear(v.year));
          }}>
            <Field label="Año"><input name="year" type="number" min="1000" max="9999" defaultValue={localDate().slice(0,4)} required/></Field>
            <Field label="Organización"><select name="periodCount"><option value="3">Tres trimestres</option><option value="4">Cuatro bimestres</option></select></Field>
            <button disabled={busy}>Crear año escolar</button>
          </form>
          {year&&period&&<form onSubmit={e=>{
            e.preventDefault();
            const selected=periods.find(item=>item.id===period);
            if(window.confirm(`¿Establecer ${selected.name} como periodo actual para las familias?`))
              save(e,'active-period',{yearId:Number(year),periodId:period});
          }}>
            <p>Periodo actual para las familias: {periods.find(item=>item.id===active)?.name??'Sin establecer'}.</p>
            <button disabled={busy||period===active}>Establecer periodo seleccionado como actual</button>
          </form>}
        </section>
        <section className="card">
          <h3>{room?'Aulas y secciones · '+roomName(room):'Aulas y secciones'}</h3>
          <button type="button" disabled={busy||!year} onClick={()=>setClassroomEditor('create')}>Crear aula o sección</button>
          {room&&<button type="button" disabled={busy||!hasEnrollmentAndCourseLists||!!enrollments.length||!!assignments.length}
            onClick={()=>setClassroomEditor(room)}>Editar aula</button>}
          {room&&(!!enrollments.length||!!assignments.length)&&<p>El aula tiene matrículas o cursos vinculados.</p>}
          {room&&assignmentRead.error&&<SchoolReadStatus result={assignmentRead}/>}
          {!year&&<p>Crea un año escolar para registrar aulas.</p>}
        </section>
        {classroomEditor&&<ClassroomEditor key={classroomEditor.id??year} year={year}
          room={classroomEditor==='create'?null:classroomEditor} busy={busy} onSave={save}
          onClose={()=>setClassroomEditor(null)}/>}
        {room&&<>
        <section className="card">
          <h3>Matricular estudiante · {roomName(room)}</h3>
          <Field label="Buscar alumno para matrícula"><input type="search" maxLength={100} value={query}
            placeholder="Nombre, apellidos o usuario" onChange={event=>{
              setQuery(event.target.value); setCandidateOffset(0); setSelectedStudent(null);
            }}/></Field>
          {candidateError && <p role="alert">{candidateError}</p>}
          {!candidates && !candidateError && <p role="status">Buscando alumnos elegibles…</p>}
          {candidates && <>
            <Table headers={['Alumno','Usuario','Acción']} empty={!candidates.items.length}>
              {candidates.items.map(item=><tr key={item.username}><td>{item.name} · {item.studentId}</td><td>{item.username}</td>
                <td><button type="button" aria-label={'Seleccionar alumno '+item.username}
                  aria-pressed={selectedStudent?.username===item.username} disabled={busy}
                  onClick={()=>setSelectedStudent(item)}>Seleccionar</button></td></tr>)}
            </Table>
            <div className="pager">
              <button type="button" disabled={!candidateOffset} onClick={()=>setCandidateOffset(value=>Math.max(0,value-20))}>Alumnos anteriores</button>
              <button type="button" disabled={!candidates.hasNext} onClick={()=>setCandidateOffset(value=>value+20)}>Alumnos siguientes</button>
            </div>
          </>}
          <form onSubmit={e=>{
            if (!selectedStudent) { e.preventDefault(); return; }
            save(e,'enrollments',{classroomId:roomId,username:selectedStudent.username},()=>setSelectedStudent(null));
          }}>
            <p aria-live="polite">{selectedStudent ? 'Seleccionado: '+selectedStudent.name+' · '+selectedStudent.username : 'Selecciona un alumno activo.'}</p>
            <button disabled={busy||!selectedStudent}>Matricular</button>
          </form>
        </section>
        {enrollmentRead.data?<Table headers={['Estudiante','Usuario']} empty={!enrollments.length}>{enrollments.map(e=><tr key={e.id}><td>{e.student_name}</td><td>{e.username}</td></tr>)}</Table>
          : <SchoolReadStatus result={enrollmentRead}/>}
        </>}
    </> : !room||!period ? <div className="card school-empty"><h3>Selecciona un aula y un periodo</h3><p>Los años, periodos y aulas se gestionan en Aulas y matrículas.</p><button onClick={()=>selectTab('Aulas y matrículas')}>Ir a Aulas y matrículas</button></div>
    : tab==='Resumen' ? <>
        {enrollmentRead.data?<div className="card"><Select label="Ver rendimiento" value={student} onChange={setStudent} placeholder="Toda el aula" items={enrollments.map(e=>[e.student_id,e.student_name])}/><p>Criterio de apoyo: {room.grading_mode==='NUMERIC'?`promedio menor que ${room.passing_score} de ${room.maximum}`:`logro inferior a ${room.passing_achievement}`}. {room.grading_mode==='NUMERIC'?'Promedio simple de evaluaciones; cada estudiante tiene el mismo peso en el promedio del curso.':'Se muestra el logro más reciente de cada estudiante por curso.'}</p></div>
          : <SchoolReadStatus result={enrollmentRead}/>}
        {overview.data ? <>
        <div className="school-metrics">{[['Estudiantes',overview.data.students.length],['Con notas',overview.data.evaluatedStudents],['Necesitan apoyo',overview.data.supportStudents],['Sin notas',overview.data.students.length-overview.data.evaluatedStudents]].map(([label,n])=><article className="card" key={label}><span>{label}</span><strong>{n}</strong></article>)}</div>
        <section className="card"><h3>Rendimiento por curso</h3>{!overview.data.courses.length&&<p>Asigna los cursos del aula para comenzar.</p>}{overview.data.courses.map(c=><article className="school-chart-row" key={c.id}><div><strong>{c.name}</strong><span>{c.evaluated?room.grading_mode==='NUMERIC'?`${c.average} / ${c.maximum}`:Object.entries(c.distribution).map(([k,n])=>`${k}: ${n}`).join(' · '):'Sin notas'}</span></div>{room.grading_mode==='NUMERIC'?<div className="school-track" role="meter" aria-label={`Promedio de ${c.name}`} aria-valuemin={0} aria-valuemax={c.maximum} aria-valuenow={c.average??undefined}><span style={{width:`${c.average===null?0:c.average/c.maximum*100}%`}}/></div>:<div className="school-track school-segments">{Object.entries(c.distribution).map(([k,n])=>n>0&&<span className={`achievement-${k}`} style={{width:`${n/c.evaluated*100}%`}} key={k}>{k}: {n}</span>)}</div>}<small>{c.evaluated} evaluados · {c.needsSupport} necesitan apoyo</small></article>)}</section>
        <Table headers={['Estudiante','Cursos evaluados','Seguimiento']} empty={!overview.data.students.length}>{overview.data.students.map(s=><tr key={s.id}><td>{s.name}</td><td>{s.evaluatedCourses}</td><td><span className={`school-badge ${s.supportCourses?'support':''}`}>{!s.evaluatedCourses?'Sin notas':s.supportCourses?`Apoyo en ${s.supportCourses} curso(s)`:'Dentro del criterio'}</span></td></tr>)}</Table>
        </> : <SchoolReadStatus result={overview}/>}
    </> : <>
        {!enrollmentRead.data&&<SchoolReadStatus result={enrollmentRead}/>}
        {!assignmentRead.data&&<SchoolReadStatus result={assignmentRead}/>}
        {hasEnrollmentAndCourseLists&&marks.data&&<>
        <section className="card">
          <h3>{mark?'Editar evaluación':quickNotes?'Registrar evaluación':'Registrar evaluación detallada'}</h3>
          {supportsQuick&&<button type="button" disabled={busy} onClick={()=>{setDetailedNotes(quickNotes);setMark(null);setError('');}}>
            {quickNotes?'Evaluaciones detalladas':'Registro rápido'}
          </button>}
          <form key={`${quickNotes}-${mark?.id||'new'}`} className="school-grid" onSubmit={saveMark}>
            {people(mark,quickNotes&&!!mark)}
            {!quickNotes&&<>
              <Field label="Evaluación"><input name="assessment" required maxLength="80" defaultValue={mark?.assessment||''} readOnly={!!mark}/></Field>
              <Field label="Competencia"><input name="competency" required maxLength="120" defaultValue={mark?.competency||''} placeholder="Nombre de la competencia evaluada"/></Field>
            </>}
            {grading(mark||{})}
            <button disabled={busy}>Guardar nota</button>
            {mark&&<button type="button" onClick={()=>setMark(null)}>Cancelar edición</button>}
          </form>
        </section>
        <Table headers={['Estudiante','Curso','Competencia','Evaluación','Nota / logro','Acción']} empty={!marks.data.length}>{marks.data.map(m=><tr key={m.id}><td>{m.student_name}</td><td>{m.course_name}</td><td>{m.competency}</td><td>{m.assessment}</td><td>{m.achievement||`${m.score} / ${room.maximum}`}</td><td>
          <button type="button" disabled={busy} onClick={()=>{setDetailedNotes(true);setMark(m);}}>Editar detalle</button>
          {supportsQuick&&m.quick_entry&&m.assessment==='Registro de periodo'&&m.competency==='General'&&
            !marks.data.some(other=>other.id!==m.id&&other.enrollment_id===m.enrollment_id&&other.assignment_id===m.assignment_id)&&
            <button type="button" disabled={busy} onClick={()=>{setDetailedNotes(false);setMark(m);}}>Editar rápido</button>}
        </td></tr>)}</Table>
        </>}
        {!marks.data&&<SchoolReadStatus result={marks}/>}
        <details className="card" open={plansOpen} onToggle={event=>setPlansOpen(event.currentTarget.open)}>
          <summary>Planes de apoyo</summary>
          {plansOpen&&(hasEnrollmentAndCourseLists&&plans.data ? <>
            <h3>Plan de acompañamiento</h3><p>Registra el apoyo y su resultado. La nota original permanece en el historial.</p>
            <form key={recovery?.id||'new'} className="school-grid" onSubmit={e=>{const v=values(e);save(e,'recovery',{...v,score:room.grading_mode==='NUMERIC'?Number(v.score):undefined,periodId:period,expectedVersion:recovery?.version??-1},()=>setRecovery(null));}}>{people(recovery)}<Field label="Plan de apoyo"><textarea name="plan" maxLength="2000" required defaultValue={recovery?.plan||''}/></Field><Field label="Fecha de revisión"><input type="date" name="dueDate" required defaultValue={String(recovery?.due_date||attendanceDay).slice(0,10)}/></Field><Field label="Estado"><select name="status" defaultValue={recovery?.status||'PENDING'}>{Object.entries(recoveryLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></Field>{grading({score:recovery?.result_score??0,achievement:recovery?.result_achievement})}<small>El resultado se guarda únicamente al finalizar el plan.</small><button disabled={busy}>Guardar plan</button>{recovery&&<button type="button" onClick={()=>setRecovery(null)}>Cancelar edición</button>}</form>
            <Table headers={['Estudiante','Curso','Periodo','Revisión','Estado','Resultado','Acción']} empty={!recoveries.length}>{recoveries.map(r=><tr key={r.id}><td>{r.student_name}</td><td>{r.course_name}</td><td>{r.period_name}</td><td>{String(r.due_date).slice(0,10)}</td><td>{recoveryLabels[r.status]}</td><td>{r.result_achievement??r.result_score??'Pendiente'}</td><td><button type="button" onClick={()=>setRecovery(r)}>Editar</button></td></tr>)}</Table>
          </> : !plans.data&&<SchoolReadStatus result={plans}/>)}
        </details>
    </>}
  </section>;
}
