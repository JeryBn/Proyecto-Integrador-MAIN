import React, { useEffect, useRef, useState } from 'react';
import { ACCESS_LOGIN, ACCESS_PAGE, prepareUnifiedAccess, sendUnifiedAccess } from './unified-access-client.mjs';
import { Material, StitchScreen } from './stitch-renderer.jsx';

export function StitchAccess({ onSubmit, username, password, onUsername, onPassword, busy, disabled, error, notice, common, formRef, links }) {
  const [visible, setVisible] = useState(false);
  const [help, setHelp] = useState(false);
  const [commonAvailable, setCommonAvailable] = useState(false);

  useEffect(() => {
    if (common) return;
    let active = true;
    prepareUnifiedAccess().then(() => {
      if (active) setCommonAvailable(true);
    }).catch(() => {});
    return () => { active = false; };
  }, [common]);

  const slots = {
    identifier: ({ attrs }) => (
      <input {...attrs} id="identifier" name="username" type="text" autoComplete="username"
        placeholder={common ? "Tu usuario institucional" : "Tu usuario administrativo"} value={username}
        onChange={onUsername && (event => onUsername(event.target.value))} required />
    ),
    'access-password': ({ attrs }) => (
      <input {...attrs} id="access-password" name="password" type={visible ? 'text' : 'password'}
        autoComplete="current-password" value={password}
        onChange={onPassword && (event => onPassword(event.target.value))} required />
    ),
    'password-eye': ({ attrs }) => (
      <button {...attrs} type="button" aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
        aria-pressed={visible} onClick={() => setVisible(open => !open)}>
        <Material>{visible ? 'visibility_off' : 'visibility'}</Material>
      </button>
    ),
    'access-submit': ({ attrs, children }) => (
      <button {...attrs} type="submit" disabled={busy || disabled}>{busy ? 'Ingresando…' : children()}</button>
    ),
    'access-form': ({ attrs, children }) => (
      <form {...attrs} method="post" action={common ? ACCESS_LOGIN : undefined} ref={formRef} onSubmit={onSubmit}>
        {children()}
        {common && <input type="hidden" name="csrfmiddlewaretoken" />}
        {error && <p className="stitch-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
      </form>
    ),
    'account-unified-recovery': common ? ({ attrs }) => (
      <button type="button" className={attrs.className + ' !bg-transparent !border-0 !p-0 cursor-pointer'}
        onClick={() => setHelp(true)}>¿Olvidaste tu contraseña?</button>
    ) : ({ attrs, children }) => (
      <button type="button" className={attrs.className + ' !bg-transparent !border-0 !p-0 !text-secondary cursor-pointer'}
        onClick={() => setHelp(true)}>{children()}</button>
    ),
    'account-school-options': common && links ? () => (
      <div className="flex flex-col gap-space-sm text-center">
        <p>¿Primer ingreso escolar? <a className="text-secondary font-bold" href={links.activate}>Activar cuenta</a></p>
        <a className="text-secondary font-bold" href={links.family}>Crear cuenta de apoderado</a>
      </div>
    ) : commonAvailable ? () => (
      <a className="text-secondary font-bold" href={ACCESS_PAGE}>Acceso principal de COLEGIA</a>
    ) : null,
    'account-support': ({ attrs, children }) => (
      <button type="button" className={attrs.className + ' !bg-transparent !border-0 !p-0 !text-secondary cursor-pointer'}
        onClick={() => setHelp(true)}>{children()}</button>
    ),
  };

  return <>
    <StitchScreen name="login" slots={slots} bindings={common ? {
      'Acceso a Administración': 'Acceso a la Plataforma',
      'Ingresa con tus credenciales administrativas.': 'Ingresa con tus credenciales institucionales.',
      'Usuario administrativo': 'Usuario',
    } : undefined} />
    {help && <div className="stitch-help-modal" role="dialog" aria-modal="true" aria-labelledby="admin-help-title">
      <div>
        <h2 id="admin-help-title">Recuperar acceso</h2>
        {common && links && <p><a className="text-secondary font-bold" href={links.reset}>Recuperar acceso escolar</a></p>}
        <p>Para recuperar acceso administrativo, contacta al responsable técnico del colegio.</p>
        <button autoFocus onClick={() => setHelp(false)}>Entendido</button>
      </div>
    </div>}
  </>;
}

export function UnifiedAccess() {
  const form = useRef(null);
  const submitting = useRef(false);
  const [prepared, setPrepared] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(() => new URLSearchParams(location.search).has('error')
    ? 'Usuario o contraseña incorrectos. Intenta nuevamente.' : '');

  useEffect(() => {
    let active = true;
    prepareUnifiedAccess().then(value => {
      if (active) setPrepared(value);
    }).catch(() => {
      if (active) setError('El acceso común no está disponible. Actualiza la página para volver a intentar.');
    });
    return () => { active = false; };
  }, []);

  function submit(event) {
    event.preventDefault();
    if (!prepared || submitting.current) return;
    submitting.current = true;
    try {
      sendUnifiedAccess(form.current, prepared.token, element => HTMLFormElement.prototype.submit.call(element));
      setBusy(true);
    } catch {
      submitting.current = false;
      setError('No pudimos preparar el acceso. Actualiza la página para volver a intentar.');
    }
  }

  return <StitchAccess common formRef={form} onSubmit={submit} error={error} links={prepared?.links}
    busy={busy} disabled={!prepared} />;
}
