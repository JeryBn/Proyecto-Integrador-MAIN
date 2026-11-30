export const DIRECTORY_PAGE_SIZE = 20;
export const DIRECTORY_ROLES = [
  ['', 'Todos'], ['ALUMNO', 'Alumnos'], ['DOCENTE', 'Docentes'], ['FAMILIAR', 'Apoderados'],
];
export const DIRECTORY_STATES = [
  ['', 'Todos los estados'], ['ACTIVE', 'Activas'], ['PENDING', 'Pendientes de activación'],
  ['DISABLED', 'Sin acceso'],
];
export const ACCOUNT_STATUS = {
  ACTIVE: 'Activa', PENDING: 'Pendiente de activación',
  DISABLED: 'Sin acceso · activación sin confirmar', ARCHIVED: 'Retirada',
};

export async function loadDirectory(api, { query = '', role = '', status = '', archived = false, offset = 0 } = {}) {
  const params = new URLSearchParams({ offset, limit: DIRECTORY_PAGE_SIZE, archived });
  if (query.trim()) params.set('q', query.trim());
  if (role) params.set('role', role);
  if (status && !archived) params.set('status', status);
  const page = await api('/v1/user-directory?' + params);
  const counts = [page?.total, page?.offset, page?.pageCount,
    page?.summary?.total, page?.summary?.active, page?.summary?.inactive, page?.summary?.archived];
  if (!Array.isArray(page?.items) || page.limit !== DIRECTORY_PAGE_SIZE || typeof page.hasNext !== 'boolean'
      || counts.some(value => !Number.isSafeInteger(value) || value < 0)
      || page.items.some(item => typeof item?.username !== 'string' || !Object.hasOwn(ACCOUNT_STATUS, item.status))) {
    throw new Error('No se pudo interpretar la página del directorio.');
  }
  return page;
}

export function observeDirectory(promise, onSuccess, onError) {
  let current = true;
  promise.then(value => { if (current) onSuccess(value); }, error => { if (current) onError(error); });
  return () => { current = false; };
}

export function confirmedAccount(value, requested) {
  if (value?.username !== requested.username.trim() || value.role !== requested.role
      || typeof value.name !== 'string' || typeof value.enabled !== 'boolean' || value.archived !== false) {
    throw new Error('No se pudo confirmar el alta. Busca la cuenta antes de volver a registrarla.');
  }
  return value;
}

export function focusCreatedAccount(account) {
  return { query: account.username, role: '', status: '', archived: false, offset: 0 };
}

export function activationResults(items, requests) {
  const pending = new Set(requests.map(request => request.username));
  return [...new Map(items.filter(account => !account.archived).map(account => [
    account.username, { ...account, familyRequest: pending.has(account.username) },
  ])).values()];
}

export function activationState(account) {
  return account.familyRequest && !account.enabled ? 'Solicitud de apoderado pendiente'
    : ACCOUNT_STATUS[account.status];
}

export function canInvite(account) {
  return !account.archived && ['ALUMNO', 'DOCENTE', 'FAMILIAR'].includes(account.role);
}

export function loadActivationContact(api, username) {
  return api('/v1/users/' + encodeURIComponent(username) + '/contact').then(contact => {
    if (contact?.username !== username || typeof contact.email !== 'string' || typeof contact.verified !== 'boolean') {
      throw new Error('No se pudo confirmar el contacto de la cuenta seleccionada.');
    }
    return contact;
  });
}
