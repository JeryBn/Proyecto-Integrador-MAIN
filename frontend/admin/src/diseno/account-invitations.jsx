import React, { useEffect, useRef, useState } from 'react';
import {
  activationResults, activationState, canInvite, DIRECTORY_PAGE_SIZE, DIRECTORY_ROLES,
  DIRECTORY_STATES, focusCreatedAccount, loadActivationContact, loadDirectory, observeDirectory,
} from '../administracion/cuentas/user-directory-client.mjs';

const ROLE_LABEL = { ALUMNO: 'Alumno', DOCENTE: 'Docente', FAMILIAR: 'Apoderado', ADMIN: 'Administrador', REVIEWER: 'Revisor' };
const EMPTY_FILTERS = { query: '', role: '', status: '', offset: 0 };

export function AccountInvitations({ api, focusTarget, onExpire, onDirectoryChange }) {
  const heading = useRef(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(null);
  const [directoryError, setDirectoryError] = useState('');
  const [requests, setRequests] = useState([]);
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [requestsError, setRequestsError] = useState('');
  const [requestsOffset, setRequestsOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState(null);
  const [contact, setContact] = useState(null);
  const [contactLoading, setContactLoading] = useState(false);
  const [email, setEmail] = useState('');
  const [verified, setVerified] = useState(false);
  const [delivery, setDelivery] = useState('SCHOOL');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [invitation, setInvitation] = useState(null);
  const username = selected?.username;
  const results = activationResults(page?.items ?? [], requests);
  const account = results.find(item => item.username === username)
    ?? (selected && { ...selected, familyRequest: requests.some(item => item.username === username) });
  const contactReady = contact?.username === username && !!username && !busy && !contactLoading;

  useEffect(() => {
    setPage(null);
    setDirectoryError('');
    return observeDirectory(loadDirectory(api, filters), setPage, failure => {
      if (failure.status === 401) onExpire();
      else setDirectoryError(failure.message);
    });
  }, [api, filters, onExpire, revision]);

  useEffect(() => {
    setRequestsLoading(true);
    setRequestsError('');
    return observeDirectory(api('/access/requests?offset=' + requestsOffset + '&limit=' + DIRECTORY_PAGE_SIZE), value => {
      setRequests(value);
      setRequestsLoading(false);
    }, failure => {
      if (failure.status === 401) onExpire();
      else setRequestsError(failure.message);
      setRequestsLoading(false);
    });
  }, [api, onExpire, requestsOffset, revision]);

  useEffect(() => {
    if (!focusTarget) return;
    choose(focusTarget);
    setFilters(focusCreatedAccount(focusTarget));
    heading.current?.scrollIntoView({ block: 'start' });
    heading.current?.focus({ preventScroll: true });
  }, [focusTarget]);

  useEffect(() => {
    if (!username) return;
    setContactLoading(true);
    return observeDirectory(loadActivationContact(api, username), value => {
      setContact(value);
      setEmail(value.email);
      setVerified(value.verified);
      setContactLoading(false);
    }, failure => {
      if (failure.status === 401) onExpire();
      else setError(failure.message);
      setContactLoading(false);
    });
  }, [api, onExpire, username]);

  function changeFilter(name, value) {
    setFilters(previous => ({ ...previous, [name]: value, offset: 0 }));
  }

  function choose(value) {
    if (value?.username !== username) {
      setContact(null);
      setEmail('');
      setVerified(false);
    }
    setSelected(value);
    setError('');
    setNotice('');
    setInvitation(null);
  }

  async function run(action) {
    if (!contactReady) return;
    setBusy(true);
    setError('');
    setNotice('');
    setInvitation(null);
    try {
      await action();
      setRevision(value => value + 1);
      onDirectoryChange?.();
    } catch (failure) {
      if (failure.status === 401) onExpire();
      else setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <fieldset className="account-invitations">
    <legend ref={heading} tabIndex={-1}>Activación y recuperación de cuentas</legend>
    <p>Verifica la identidad de la persona antes de entregar una invitación. El parentesco se autoriza por separado.</p>
    <section aria-label="Buscador de activación">
      <label>Buscar cuenta para activación<input type="search" maxLength={100} value={filters.query}
        placeholder="Nombre, apellidos o usuario" onChange={event => changeFilter('query', event.target.value)} /></label>
      <label>Rol para activación<select value={filters.role} onChange={event => changeFilter('role', event.target.value)}>
        {[...DIRECTORY_ROLES, ['ADMIN', 'Administradores'], ['REVIEWER', 'Revisores']].map(([value, label]) =>
          <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Estado para activación<select value={filters.status} onChange={event => changeFilter('status', event.target.value)}>
        {DIRECTORY_STATES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      {directoryError && <p role="alert">{directoryError}</p>}
      {!page && !directoryError && <p role="status">Buscando cuentas…</p>}
      {page && <>
        <p aria-live="polite">{page.total} cuentas encontradas</p>
        {results.length ? <div className="scroll"><table>
          <thead><tr><th>Nombre y usuario</th><th>Rol</th><th>Estado</th><th>Acción</th></tr></thead>
          <tbody>{results.map(item => <tr key={item.username}>
            <td><strong>{item.name}</strong> · {item.username}</td>
            <td>{ROLE_LABEL[item.role] ?? item.role}</td>
            <td>{activationState(item)}</td>
            <td><button type="button" disabled={busy} aria-label={'Seleccionar ' + item.username}
              aria-pressed={username === item.username} onClick={() => choose(item)}>Seleccionar</button></td>
          </tr>)}</tbody>
        </table></div> : <p>No hay cuentas para este filtro de activación.</p>}
        {page.pageCount > 1 && <div className="pager" aria-label="Páginas de activación">
          <button type="button" disabled={!page.offset} onClick={() => setFilters(previous => ({
            ...previous, offset: Math.max(0, page.offset - page.limit),
          }))}>Anterior</button>
          <span>Página {Math.floor(page.offset / page.limit) + 1} de {page.pageCount}</span>
          <button type="button" disabled={!page.hasNext} onClick={() => setFilters(previous => ({
            ...previous, offset: page.offset + page.limit,
          }))}>Siguiente</button>
        </div>}
      </>}
    </section>

    {account && <section aria-label="Cuenta de activación seleccionada">
      <h3>{account.name} · {account.username}</h3>
      <p>{ROLE_LABEL[account.role] ?? account.role} · {activationState(account)}</p>
      <button type="button" disabled={busy} onClick={() => choose(null)}>Quitar selección</button>
      {contactLoading && <p role="status">Consultando contacto…</p>}
      <form onSubmit={event => {
        event.preventDefault();
        run(async () => {
          await api('/v1/users/' + encodeURIComponent(username) + '/contact',
            { method: 'POST', json: { email, verified } });
          setNotice('Contacto guardado.');
        });
      }}>
        <label>Correo electrónico<input type="email" required disabled={!contactReady} maxLength={254}
          value={email} onChange={event => setEmail(event.target.value)} /></label>
        <label className="account-contact-check"><input type="checkbox" disabled={!contactReady}
          checked={verified} onChange={event => setVerified(event.target.checked)} /> El colegio ya verificó que este correo pertenece a la persona</label>
        <button type="submit" disabled={!contactReady}>Guardar contacto</button>
      </form>
      {canInvite(account) && <form onSubmit={event => {
        event.preventDefault();
        run(async () => {
          const result = await api('/v1/users/' + encodeURIComponent(username) + '/invitation',
            { method: 'POST', json: { delivery } });
          setInvitation(result);
        });
      }}>
        <label>Entrega de la invitación<select value={delivery} disabled={!contactReady} onChange={event => setDelivery(event.target.value)}>
          <option value="SCHOOL">Entrega privada por el colegio</option>
          <option value="EMAIL">Enviar al correo registrado</option>
        </select></label>
        <button type="submit" disabled={!contactReady}>Generar invitación de activación</button>
      </form>}
    </section>}
    {error && <p className="err" role="alert">{error}</p>}
    {notice && <p className="ok" role="status">{notice}</p>}
    {invitation && <div className="account-invitation-result" role="status">
      <strong>{invitation.message}</strong>
      {invitation.code && <>
        <p>Usuario {invitation.username}</p>
        <label>Código de uso único<input readOnly value={invitation.code} autoComplete="off" /></label>
        <p>La persona debe abrir Activar cuenta en el acceso común. El código caduca en 30 minutos.</p>
      </>}
      <button type="button" onClick={() => setInvitation(null)}>Ocultar invitación</button>
    </div>}

    <section className="account-requests" aria-labelledby="account-requests-title">
      <div className="account-requests-heading">
        <h3 id="account-requests-title">Solicitudes de apoderados</h3>
        <button type="button" disabled={requestsLoading || busy} onClick={() => setRevision(value => value + 1)}>Actualizar solicitudes</button>
      </div>
      {requestsError && <p role="alert">{requestsError}</p>}
      {requestsLoading ? <p role="status">Consultando solicitudes…</p> : requests.length ?
        <div className="scroll"><table>
          <thead><tr><th>Apoderado</th><th>Correo registrado</th><th>Estado</th><th>Acción</th></tr></thead>
          <tbody>{requests.map(request => <tr key={request.username}>
            <td><strong>{request.name}</strong> · {request.username}</td><td>{request.email}</td>
            <td><span className="pending-request-badge">Pendiente de revisión</span></td>
            <td><button type="button" disabled={busy} aria-label={'Revisar solicitud de ' + request.name}
              onClick={() => choose({ ...request, role: 'FAMILIAR', enabled: false, archived: false, status: 'DISABLED' })}>Revisar</button></td>
          </tr>)}</tbody>
        </table></div> : !requestsError && <p>No hay solicitudes pendientes en esta página.</p>}
      {(requestsOffset > 0 || requests.length === DIRECTORY_PAGE_SIZE) && <div className="account-requests-pagination">
        <button type="button" disabled={!requestsOffset || requestsLoading || busy}
          onClick={() => setRequestsOffset(value => value - DIRECTORY_PAGE_SIZE)}>Anterior</button>
        <span>Página {Math.floor(requestsOffset / DIRECTORY_PAGE_SIZE) + 1}</span>
        <button type="button" disabled={requests.length < DIRECTORY_PAGE_SIZE || requestsLoading || busy}
          onClick={() => setRequestsOffset(value => value + DIRECTORY_PAGE_SIZE)}>Siguiente</button>
      </div>}
    </section>
  </fieldset>;
}
