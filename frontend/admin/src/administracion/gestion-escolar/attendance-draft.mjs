const emptyAttendance = {status:'', note:'', version:-1};

function recordValue(record) {
  return record ? {status:record.status, note:record.note ?? '', version:record.version} : emptyAttendance;
}

function byEnrollment(records) {
  return new Map(records.map(record => [record.enrollment_id, recordValue(record)]));
}

export function makeAttendanceRows(enrollments, records) {
  const existing = byEnrollment(records);
  return enrollments.map(enrollment => {
    const saved = existing.get(enrollment.id) ?? emptyAttendance;
    return {id:enrollment.id, name:enrollment.student_name, saved, draft:saved, outcome:null};
  });
}

function sameValues(a, b) {
  return a.status === b.status && a.note.trim() === b.note.trim();
}

export const hasAttendanceChange = row => !sameValues(row.draft, row.saved);
export const attendanceNeedsReview = row => ['conflict', 'uncertain'].includes(row.outcome?.type);
export const canSaveAttendance = row => hasAttendanceChange(row) && !attendanceNeedsReview(row);

export function editAttendance(row, change) {
  return attendanceNeedsReview(row) ? row : {...row, draft:{...row.draft, ...change}, outcome:null};
}

export function markPendingPresent(rows) {
  return rows.map(row => !row.saved.status && !row.draft.status
    ? editAttendance(row, {status:'PRESENT'}) : row);
}

function useAttendance(row, saved, outcome = null) {
  return {...row, saved, draft:saved, outcome};
}

export function mergeAttendance(rows, records) {
  const latest = byEnrollment(records);
  return rows.map(row => {
    const current = latest.get(row.id) ?? emptyAttendance;
    if (row.outcome?.type === 'conflict') {
      return {...row, outcome:{type:'conflict', current}};
    }
    if (row.outcome?.type === 'uncertain') {
      if (sameValues(row.draft, current)) {
        return useAttendance(row, current, {type:'confirmed'});
      }
      const outcome = current.version === row.saved.version
        ? {type:'error', message:'El servidor aún muestra el valor anterior. Puedes volver a guardar.'}
        : {type:'conflict', current};
      return {...row, outcome};
    }
    return hasAttendanceChange(row) ? row : useAttendance(row, current, row.outcome);
  });
}

export function resolveAttendance(row, keepDraft) {
  const current = row.outcome?.current;
  if (!current) return row;
  return keepDraft ? {...row, saved:current, outcome:null} : useAttendance(row, current);
}

async function saveRow(row, date, post) {
  if (!row.draft.status) return {...row, outcome:{type:'error', message:'Selecciona un estado para guardar la observación.'}};
  const {status, note} = row.draft;
  try {
    const result = await post({enrollmentId:row.id, date, status, note:note.trim(), expectedVersion:row.saved.version});
    if (typeof result?.id !== 'string' || !result.id) return {...row, outcome:{type:'uncertain'}};
    return useAttendance(row, {status, note:note.trim(), version:row.saved.version + 1}, {type:'saved'});
  } catch (error) {
    if (error.status === 409) return {...row, outcome:{type:'conflict'}};
    if (!error.status || error.status >= 500 || error.code === 'INVALID_RESPONSE') {
      return {...row, outcome:{type:'uncertain'}};
    }
    return {...row, outcome:{type:'error', message:error.message}};
  }
}

export async function saveAttendanceRows(rows, date, {post, read}) {
  const changed = rows.filter(canSaveAttendance);
  const results = new Map();
  for (let i = 0; i < changed.length; i += 4) {
    const batch = await Promise.all(changed.slice(i, i + 4).map(row => saveRow(row, date, post)));
    for (const row of batch) results.set(row.id, row);
  }
  const updated = rows.map(row => results.get(row.id) ?? row);
  try {
    return mergeAttendance(updated, await read());
  } catch {
    return updated;
  }
}
