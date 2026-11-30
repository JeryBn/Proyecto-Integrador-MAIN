export const ACCESS_PAGE = '/acceso';
export const ACCESS_LOGIN = '/api/acceso/login';
export const ACCESS_CSRF = '/api/acceso/csrf';

export async function prepareUnifiedAccess(request = fetch) {
  const response = await request(ACCESS_CSRF, { credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) throw new Error('El acceso común no está disponible.');
  const data = await response.json();
  if (data.parameterName !== 'csrfmiddlewaretoken' || typeof data.token !== 'string' || !data.token) {
    throw new Error('No pudimos preparar el acceso.');
  }
  return data;
}

export function sendUnifiedAccess(form, token, submit) {
  const field = form.elements.namedItem('csrfmiddlewaretoken');
  if (!field || !token || form.getAttribute('action') !== ACCESS_LOGIN || form.method !== 'post') {
    throw new Error('No pudimos preparar el acceso.');
  }
  field.value = token;
  submit(form);
}
