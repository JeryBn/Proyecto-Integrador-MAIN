import assert from 'node:assert/strict';
import test from 'node:test';
import { confirmedAccount, focusCreatedAccount, loadDirectory, observeDirectory } from '../src/administracion/cuentas/user-directory-client.mjs';

const page = { items: [], total: 0, offset: 0, limit: 20, pageCount: 0, hasNext: false,
  summary: { total: 99, active: 77, inactive: 20, archived: 2 } };

test('envía búsqueda, rol y estado para filtrar antes de paginar', async () => {
  const result = await loadDirectory(path => {
    assert.equal(path.split('?')[0], '/v1/user-directory');
    assert.deepEqual(Object.fromEntries(new URLSearchParams(path.split('?')[1])),
      { offset: '20', limit: '20', archived: 'false', q: 'María López', role: 'DOCENTE', status: 'PENDING' });
    return page;
  }, { query: '  María López  ', role: 'DOCENTE', status: 'PENDING', offset: 20 });
  assert.equal(result.summary.active, 77);
  await assert.rejects(loadDirectory(() => ({ ...page, summary: null })), /interpretar/);
});

test('limpiar búsqueda conserva una petición acotada y omite estado de las retiradas', async () => {
  await loadDirectory(path => {
    assert.equal(path, '/v1/user-directory?offset=0&limit=20&archived=true');
    return page;
  }, { query: '   ', archived: true, status: 'ACTIVE' });
});

test('respuestas y errores anteriores no reemplazan la búsqueda vigente', async () => {
  const shown = [];
  let resolveOld, rejectOld;
  const slow = new Promise(resolve => { resolveOld = resolve; });
  const obsoleteError = new Promise((resolve, reject) => { rejectOld = reject; });
  observeDirectory(slow, value => shown.push(value), error => shown.push(error))();
  observeDirectory(obsoleteError, value => shown.push(value), error => shown.push(error))();
  observeDirectory(Promise.resolve('actual'), value => shown.push(value), error => shown.push(error));
  resolveOld('anterior');
  rejectOld(new Error('obsoleto'));
  await Promise.allSettled([slow, obsoleteError]);
  assert.deepEqual(shown, ['actual']);
});

test('alta confirmada vuelve a la primera página y busca el usuario devuelto', () => {
  const requested = { username: '  zeta  ', role: 'ALUMNO' };
  const stored = { username: 'zeta', role: 'ALUMNO', name: 'Alumno sintético', enabled: false, archived: false };
  assert.deepEqual(focusCreatedAccount(confirmedAccount(stored, requested)),
    { query: 'zeta', role: '', status: '', archived: false, offset: 0 });
  assert.throws(() => confirmedAccount(null, requested), /confirmar el alta/);
  assert.throws(() => confirmedAccount({ ...stored, role: 'DOCENTE' }, requested), /confirmar el alta/);
  assert.throws(() => confirmedAccount({ ...stored, enabled: undefined }, requested), /confirmar el alta/);
});
