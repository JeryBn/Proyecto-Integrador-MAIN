import assert from 'node:assert/strict';
import test from 'node:test';
import {
  activationResults, activationState, canInvite, focusCreatedAccount, loadActivationContact,
  loadDirectory, observeDirectory,
} from '../src/administracion/cuentas/user-directory-client.mjs';

const account = { username: 'familia_prueba', name: 'Cuenta sintética', role: 'FAMILIAR',
  enabled: false, archived: false, status: 'PENDING' };

test('combina el estado de solicitudes sin duplicar resultados ni incluir retiradas', () => {
  const archived = { ...account, username: 'retirada', archived: true, status: 'ARCHIVED' };
  const [only, ...unexpected] = activationResults([account, account, archived],
    [{ username: account.username }, { username: 'fuera_de_pagina' }]);
  assert.equal(only.username, account.username);
  assert.deepEqual(unexpected, []);
  assert.equal(activationState(only), 'Solicitud de apoderado pendiente');
  assert.equal(activationState(account), 'Pendiente de activación');
  assert.notEqual(activationState({ ...account, status: 'DISABLED' }), activationState(archived));
  assert.ok(canInvite(account));
  assert.ok(!canInvite(archived));
  assert.ok(!canInvite({ ...account, role: 'REVIEWER' }));
});

test('la cuenta recién creada se puede buscar directamente sin depender de otra página', async () => {
  const filters = focusCreatedAccount(account);
  await loadDirectory(path => {
    const params = new URLSearchParams(path.split('?')[1]);
    assert.equal(params.get('q'), account.username);
    assert.equal(params.get('archived'), 'false');
    assert.equal(params.get('offset'), '0');
    return { items: [account], limit: 20, offset: 0, pageCount: 1, total: 1, hasNext: false,
      summary: { total: 101, active: 79, inactive: 22, archived: 0 } };
  }, filters);
});

test('sólo se acepta el contacto de la identidad seleccionada y se descartan respuestas tardías', async () => {
  let finish;
  const old = loadActivationContact(path => {
    assert.match(path, /\/v1\/users\/otro\/contact$/);
    return new Promise(resolve => { finish = resolve; });
  }, 'otro');
  const shown = [];
  observeDirectory(old, item => shown.push(item.username), error => shown.push(error))();
  const current = loadActivationContact(async () => ({ username: account.username, email: '', verified: false }),
    account.username);
  observeDirectory(current, item => shown.push(item.username), error => shown.push(error));
  finish({ username: 'otro', email: '', verified: false });
  await Promise.all([old, current]);
  assert.deepEqual(shown, [account.username]);
  await assert.rejects(loadActivationContact(async () => ({ username: 'otro', email: '', verified: false }),
    account.username), /contacto/);
});
