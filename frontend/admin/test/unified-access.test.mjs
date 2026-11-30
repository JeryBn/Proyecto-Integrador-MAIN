import assert from 'node:assert/strict';
import test from 'node:test';
import { ACCESS_LOGIN, prepareUnifiedAccess, sendUnifiedAccess } from '../src/diseno/unified-access-client.mjs';
import fs from 'node:fs';

test('prepara el token sólo en el mismo origen y sin credenciales de la cuenta', async () => {
  const payload = { parameterName: 'csrfmiddlewaretoken', token: 'synthetic', links: {} };
  let calls = 0;
  const result = await prepareUnifiedAccess(async (url, options) => {
    calls += 1;
    assert.equal(url, '/api/acceso/csrf');
    assert.deepEqual(options, { credentials: 'same-origin', cache: 'no-store' });
    return { ok: true, json: async () => payload };
  });
  assert.equal(calls, 1);
  assert.equal(result, payload);
});

test('rechaza un token ausente y el acceso desactivado', async () => {
  await assert.rejects(prepareUnifiedAccess(async () => ({ ok: false })));
  await assert.rejects(prepareUnifiedAccess(async () => ({ ok: true, json: async () => ({ token: 'synthetic' }) })));
});

test('sólo permite el POST nativo al coordinador', () => {
  const csrf = { value: '' };
  const form = {
    elements: { namedItem: name => name === 'csrfmiddlewaretoken' ? csrf : null },
    getAttribute: () => ACCESS_LOGIN,
    method: 'post',
  };
  let calls = 0;
  function submit(formElement) {
    assert.equal(formElement, form);
    assert.equal(csrf.value, 'synthetic');
    calls += 1;
  }
  sendUnifiedAccess(form, 'synthetic', submit);
  assert.equal(calls, 1);
  assert.throws(() => sendUnifiedAccess({ ...form, getAttribute: () => '/otro' }, 'synthetic', submit));
  assert.throws(() => sendUnifiedAccess({ ...form, method: 'get' }, 'synthetic', submit));
  assert.equal(calls, 1);
});

test('preserva los endpoints de la variante administrativa directa', () => {
  const src = fs.readFileSync(new URL('../src/administracion/admin.jsx', import.meta.url), 'utf8');
  assert.match(src, /api\('\/login', \{ method: 'POST', form: \{ username: u, password: p \} \}\)/);
  assert.match(src, /api\('\/perfil'\)/);
});
