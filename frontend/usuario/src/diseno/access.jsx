import React, { useRef, useState } from 'react';
import { AccountAccess } from './account-access.jsx';
import { Material, StitchScreen } from './stitch-renderer.jsx';
import './account-access.css';

function SchoolAccess({ formRef, onSubmit, busy, error, notice }) {
  const [visible, setVisible] = useState(false);
  const [help, setHelp] = useState(false);
  const [access, setAccess] = useState(() => new URLSearchParams(location.search).get('access') || '');

  const slots = {
    identifier: ({ attrs }) => (
      <input {...attrs} id="identifier" name="username" type="text" autoComplete="username"
        placeholder="Tu usuario institucional" required />
    ),
    'access-password': ({ attrs }) => (
      <input {...attrs} id="access-password" name="password" type={visible ? 'text' : 'password'}
        autoComplete="current-password" required />
    ),
    'password-eye': ({ attrs }) => (
      <button {...attrs} type="button" aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
        aria-pressed={visible} onClick={() => setVisible(open => !open)}>
        <Material>{visible ? 'visibility_off' : 'visibility'}</Material>
      </button>
    ),
    'access-submit': ({ attrs, children }) => (
      <button {...attrs} type="submit" disabled={busy}>{busy ? 'Ingresando…' : children()}</button>
    ),
    'access-form': ({ attrs, children }) => (
      <form {...attrs} method="post" action="/login" ref={formRef} onSubmit={onSubmit}>
        {children()}
        <input type="hidden" name="csrfToken" />
        {error && <p className="stitch-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
      </form>
    ),
    'account-family': () => (
      <div className="colegia-family-registration">
        <span>¿Eres apoderado y aún no tienes cuenta?</span>
        <button type="button" onClick={() => setAccess('family')}>
          Crear cuenta de apoderado <Material>arrow_forward</Material>
        </button>
      </div>
    ),
    'account-activate': ({ attrs, children }) => (
      <a href="?access=activate" className={attrs.className} onClick={event => {
        event.preventDefault();
        setAccess('activate');
      }}>{children()}</a>
    ),
    'account-reset': ({ attrs, children }) => (
      <a href="?access=reset" className={attrs.className} onClick={event => {
        event.preventDefault();
        setAccess('reset');
      }}>{children()}</a>
    ),
    'account-support': ({ attrs, children }) => (
      <button type="button" className={attrs.className + ' !bg-transparent !border-0 !p-0 !text-secondary cursor-pointer'}
        onClick={() => setHelp(true)}>{children()}</button>
    ),
  };

  return <>
    {access && <AccountAccess key={access} mode={['activate', 'reset', 'family'].includes(access) ? access : 'activate'}
      onClose={() => setAccess('')} />}
    <StitchScreen name="login" slots={slots} />
    {help && <div className="stitch-help-modal" role="dialog" aria-modal="true" aria-labelledby="stitch-help-title">
      <div>
        <h2 id="stitch-help-title">Ayuda con tu cuenta</h2>
        <p>Solicita a la administración del colegio la creación o el restablecimiento de tu usuario. Para consultar notas como apoderado se necesita un vínculo verificado.</p>
        <button autoFocus onClick={() => setHelp(false)}>Entendido</button>
      </div>
    </div>}
  </>;
}

export function CommunityLogin() {
  const form = useRef(null);
  const query = new URLSearchParams(location.search);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(query.has('error') ? 'Usuario o contraseña incorrectos. Intenta nuevamente.' : '');

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const response = await fetch('/login-token', { credentials: 'same-origin', cache: 'no-store' });
      if (!response.ok) throw Error('No pudimos preparar el acceso. Intenta nuevamente.');
      const token = await response.json();
      const field = form.current.elements.namedItem('csrfToken');
      field.name = token.parameterName;
      field.value = token.token;
      HTMLFormElement.prototype.submit.call(form.current);
    } catch (error) {
      setError(error.message || 'No hay conexión con el servidor. Intenta nuevamente.');
      setBusy(false);
    }
  }

  return <SchoolAccess formRef={form} onSubmit={submit} busy={busy} error={error}
    notice={query.has('salida') ? 'Cerraste tu sesión correctamente.' : ''} />;
}
