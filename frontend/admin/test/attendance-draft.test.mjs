import assert from 'node:assert/strict';
import test from 'node:test';
import {attendanceNeedsReview, canSaveAttendance, editAttendance, hasAttendanceChange, makeAttendanceRows,
  markPendingPresent, mergeAttendance, resolveAttendance, saveAttendanceRows} from '../src/administracion/gestion-escolar/attendance-draft.mjs';

const date='2026-11-29';
const enrollments=['a','b','c','d'].map(id=>({id,student_name:'Alumno '+id}));
const record=(id,status,version,note='')=>({enrollment_id:id,status,note,version});
const change=(row,status,note='')=>editAttendance(row,{status,note});

test('la tabla usa las matrículas del aula y deja pendientes los registros ausentes',()=>{
  const rows=makeAttendanceRows(enrollments,[record('b','JUSTIFIED',3,'Solicitud'),record('otra','PRESENT',0)]);
  assert.deepEqual(makeAttendanceRows([],[]),[]);
  assert.deepEqual(rows.map(r=>r.id),['a','b','c','d']);
  assert.equal(rows[0].draft.status,'');
  assert.deepEqual(rows[1].saved,{status:'JUSTIFIED',version:3,note:'Solicitud'});
  assert.ok(!rows.some(hasAttendanceChange));
});

test('la acción explícita sólo marca pendientes sin pisar un estado elegido ni histórico',()=>{
  const rows=makeAttendanceRows(enrollments,[record('b','LATE',2,'Tránsito'),record('d','ABSENT',0)]);
  rows[2]=change(rows[2],'JUSTIFIED','Justificante');
  const updated=markPendingPresent(rows);
  assert.deepEqual(updated.map(r=>r.draft.status),['PRESENT','LATE','JUSTIFIED','ABSENT']);
  assert.equal(updated[1],rows[1]);
  assert.equal(updated[2],rows[2]);
  assert.equal(updated[3],rows[3]);
  assert.equal(updated[0].saved.version,-1);
  assert.equal(rows[0].draft.status,'');
});

test('envía sólo cambios e informa éxitos y errores por fila sin volver a enviar éxitos',async()=>{
  const rows=makeAttendanceRows(enrollments,[record('a','LATE',2,'Original'),record('b','PRESENT',0)]);
  rows[0]=change(rows[0],'ABSENT','  Aviso  ');
  rows[2]=change(rows[2],'JUSTIFIED');
  rows[3]=editAttendance(rows[3],{note:'Falta estado'});
  const sent=[];
  const post=async payload=>{
    sent.push(payload);
    if(payload.enrollmentId==='c')throw Object.assign(Error('Rechazado'),{status:400});
    return {id:'guardado'};
  };
  const read=async()=>[record('a','ABSENT',3,'Aviso'),record('b','PRESENT',0)];
  const result=await saveAttendanceRows(rows,date,{post,read});
  assert.deepEqual(sent,[
    {enrollmentId:'a',date,status:'ABSENT',note:'Aviso',expectedVersion:2},
    {enrollmentId:'c',date,status:'JUSTIFIED',note:'',expectedVersion:-1},
  ]);
  assert.equal(result[0].outcome.type,'saved');
  assert.equal(result[0].saved.version,3);
  assert.equal(result[2].outcome.message,'Rechazado');
  assert.equal(result[3].draft.note,'Falta estado');
  assert.match(result[3].outcome.message,/estado/);
  assert.deepEqual(result.filter(canSaveAttendance).map(r=>r.id),['c','d']);
  sent.length=0;
  await saveAttendanceRows(result,date,{post,read});
  assert.deepEqual(sent.map(r=>r.enrollmentId),['c']);
});

test('HTTP 409 conserva el borrador y sólo la decisión explícita toma la versión actual',async()=>{
  const rows=makeAttendanceRows(enrollments,[record('a','PRESENT',0)]);
  rows[0]=change(rows[0],'LATE','Mi borrador');
  const original=rows[0];
  const result=await saveAttendanceRows(rows,date,{
    post:async()=>{throw Object.assign(Error('Conflicto'),{status:409});},
    read:async()=>[record('a','ABSENT',1,'Otra sesión')],
  });
  const row=result[0];
  assert.equal(row.draft,original.draft);
  assert.equal(row.saved.version,0);
  assert.equal(row.outcome.current.version,1);
  assert.ok(!canSaveAttendance(row));
  assert.equal(change(row,'JUSTIFIED'),row);
  const server=resolveAttendance(row,false);
  const retry=resolveAttendance(row,true);
  assert.equal(server.draft.note,'Otra sesión');
  assert.ok(!hasAttendanceChange(server));
  assert.equal(retry.draft.note,'Mi borrador');
  assert.equal(retry.saved.version,1);
  const sent=[];
  await saveAttendanceRows([retry],date,{
    post:async p=>{sent.push(p);return {id:'editada'};},
    read:async()=>[record('a','LATE',2,'Mi borrador')],
  });
  assert.equal(sent[0].expectedVersion,1);
});

test('una respuesta perdida se consulta y el valor confirmado no se reenvía',async()=>{
  const rows=makeAttendanceRows(enrollments,[]);
  rows[1]=change(rows[1],'PRESENT','Temporal');
  const unavailable=async()=>{throw Error('Red caída');};
  const locked=await saveAttendanceRows(rows,date,{post:unavailable,read:unavailable});
  assert.ok(attendanceNeedsReview(locked[1]));
  assert.equal(locked[1].draft.note,'Temporal');
  assert.ok(!canSaveAttendance(locked[1]));
  const saved=mergeAttendance(locked,[record('b','PRESENT',0,'Temporal')]);
  assert.equal(saved[1].outcome.type,'confirmed');
  assert.ok(!hasAttendanceChange(saved[1]));
  const notSaved=mergeAttendance(locked,[]);
  assert.ok(canSaveAttendance(notSaved[1]));
  const conflict=mergeAttendance(locked,[record('b','ABSENT',0)]);
  assert.equal(conflict[1].outcome.type,'conflict');
});

test('una respuesta tardía se combina con su borrador y no borra valores pendientes',async()=>{
  const rows=makeAttendanceRows(enrollments,[]);
  rows[0]=change(rows[0],'LATE','Borrador a');
  let finish;
  const delayed=new Promise(resolve=>{finish=resolve;});
  const result=saveAttendanceRows(rows,date,{
    post:async()=>{throw Object.assign(Error('Error de red'),{status:0});},
    read:()=>delayed,
  });
  const other=makeAttendanceRows(enrollments,[record('d','JUSTIFIED',5)]);
  finish([record('b','PRESENT',0)]);
  const settled=await result;
  assert.equal(settled[0].draft.note,'Borrador a');
  assert.equal(settled[1].saved.status,'PRESENT');
  assert.equal(other[1].saved.version,-1);
  assert.equal(other[3].saved.status,'JUSTIFIED');
});

test('el envío limita las operaciones simultáneas a cuatro',async()=>{
  const many=Array.from({length:11},(_,index)=>({id:String(index),student_name:'Alumno '+index}));
  const rows=markPendingPresent(makeAttendanceRows(many,[]));
  let active=0, peak=0;
  const result=await saveAttendanceRows(rows,date,{
    post:async payload=>{
      peak=Math.max(peak,++active);
      await new Promise(resolve=>setImmediate(resolve));
      active--;
      return {id:payload.enrollmentId};
    },
    read:async()=>many.map(({id})=>record(id,'PRESENT',0)),
  });
  assert.equal(peak,4);
  assert.equal(result.filter(row=>row.outcome.type==='saved').length,many.length);
});
