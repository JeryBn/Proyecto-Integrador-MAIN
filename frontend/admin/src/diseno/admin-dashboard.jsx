import React, { useEffect, useState } from 'react';
import { StitchScreen, Material, textSlot } from './stitch-renderer.jsx';
import {
  ACCOUNT_STATUS, DIRECTORY_ROLES, DIRECTORY_STATES, loadDirectory, observeDirectory,
} from '../administracion/cuentas/user-directory-client.mjs';

const ROLE_LABELS = { ALUMNO: 'Alumno', DOCENTE: 'Docente', FAMILIAR: 'Apoderado', ADMIN: 'Administrador', REVIEWER: 'Revisor' };

export function AdminDashboard({ api, onExpire, onNavigate }) {
  const [catalogData, setCatalogData] = useState(null);
  const [catalogError, setCatalogError] = useState('');
  const [page, setPage] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState('');
  const [filters, setFilters] = useState({ query: '', role: '', status: '', offset: 0 });

  useEffect(() => {
    let current = true;
    async function loadCatalog() {
      const catalog = await api('/school/catalog');
      if (!current) return;
      setCatalogData({ catalog, details: [] });
      const details = await Promise.allSettled(catalog.classrooms.map(async room => ({
        room,
        enrollments: await api('/school/enrollments?classroomId=' + encodeURIComponent(room.id)),
        assignments: await api('/school/assignments?classroomId=' + encodeURIComponent(room.id)),
      })));
      if (current) setCatalogData({ catalog, details: details.filter(item => item.status === 'fulfilled').map(item => item.value) });
    }
    loadCatalog().catch(failure => {
      if (!current) return;
      if (failure.status === 401) onExpire();
      else setCatalogError(failure.message);
    });
    return () => { current = false; };
  }, [api, onExpire]);

  useEffect(() => {
    setPage(null);
    setError('');
    return observeDirectory(loadDirectory(api, filters), result => {
      setPage(result);
      setSummary(result.summary);
    }, failure => {
      if (failure.status === 401) onExpire();
      else setError(failure.message);
    });
  }, [api, filters, onExpire]);

  function changeFilter(key, value) {
    setFilters(previous => ({ ...previous, [key]: value, offset: 0 }));
  }

  const catalog = catalogData?.catalog;
  const enrollmentCount = catalog?.classrooms.reduce((sum, room) => sum + Number(room.students || 0), 0);

  function academicLabel(user) {
    const details = catalogData?.details || [];
    const classroom = details.find(d => d.enrollments.some(e => e.username === user.username));
    if (classroom) {
      const { grade, section, level } = classroom.room;
      return grade + '° ' + section + ' ' + (level === 'PRIMARIA' ? 'Primaria' : 'Secundaria');
    }
    const teaching = details.flatMap(d => d.assignments.filter(a => a.teacher_username === user.username)
      .map(a => a.course_name + ' · ' + (d.room.level === 'PRIMARIA' ? 'Primaria' : 'Secundaria')));
    return teaching.length ? [...new Set(teaching)].join(', ') : user.role === 'FAMILIAR' ? 'Consultar vínculos' : '—';
  }

  const slots = {
    'admin-title': textSlot('Panel Administrativo · COLEGIA'),
    'admin-subtitle': textSlot(catalog?.years.map(y => y.name).join(' · ') || 'Configuración escolar'),
    'admin-status': textSlot(catalogError || error ? 'Consulta incompleta' : catalog && page ? 'Datos consultados' : 'Cargando…'),
    'users-label': textSlot('Usuarios Activos'),
    'users-count': textSlot(summary?.active ?? '—'),
    'users-note': textSlot(summary ? 'Total global no retirado · ' + summary.inactive + ' sin acceso' : 'Total global no retirado'),
    'rooms-count': textSlot(catalog?.classrooms.length ?? '—'),
    'rooms-note': textSlot('Aulas registradas'),
    'years-count': textSlot(enrollmentCount ?? '—'),
    'years-note': textSlot('Matrículas escolares registradas'),
    'directory-title': textSlot('Directorio de cuentas'),
    'directory-subtitle': textSlot('Consulta cuentas por nombre, usuario, rol o estado.'),
    'new-account': ({ attrs }) => <button {...attrs} onClick={() => onNavigate('community', 'create-account')}><Material>add</Material>Nuevo registro</button>,
    search: ({ attrs }) => <input {...attrs} type="search" maxLength={100} value={filters.query}
      placeholder="Buscar por nombre o usuario…" aria-label="Buscar cuenta" onChange={e => changeFilter('query', e.target.value)} />,
    'user-filters': ({ attrs }) => <div {...attrs}>
      {DIRECTORY_ROLES.map(([value, label]) => <button className={'stitch-tab ' + (filters.role === value ? 'selected' : '')}
        type="button" aria-pressed={filters.role === value} key={value} onClick={() => changeFilter('role', value)}>{label}</button>)}
      <select aria-label="Estado de la cuenta" value={filters.status} onChange={e => changeFilter('status', e.target.value)}>
        {DIRECTORY_STATES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    </div>,
    'users-rows': ({ attrs }) => <tbody {...attrs}>
      {error && <tr><td colSpan="6" role="alert">{error}</td></tr>}
      {page?.items.map(user => <tr className="border-b border-surface-container" key={user.username}>
        <td className="px-space-lg py-space-md text-secondary text-label-md">{user.username}</td>
        <td className="py-space-md font-semibold">{user.name}</td>
        <td>{ROLE_LABELS[user.role] || user.role}</td>
        <td className="directory-academic" title={academicLabel(user)}>{academicLabel(user)}</td>
        <td><span className={'stitch-badge ' + (user.enabled ? 'good' : '')}>{ACCOUNT_STATUS[user.status]}</span></td>
        <td><button type="button" title={'Administrar ' + user.username} aria-label={'Administrar ' + user.username}
          onClick={() => onNavigate('community', { username: user.username })}><Material>edit</Material></button></td>
      </tr>)}
      {page?.total === 0 && <tr><td colSpan="6">No hay cuentas para este filtro.</td></tr>}
      {!page && !error && <tr><td colSpan="6" role="status">Consultando cuentas…</td></tr>}
    </tbody>,
    'directory-footer': ({ attrs }) => <div {...attrs}>
      {page && <>
        <span aria-live="polite">{page.items.length} en esta página · {page.total} resultados · {page.total ? Math.floor(page.offset / page.limit) + 1 : 0} de {page.pageCount} páginas</span>
        <div className="pager">
          <button type="button" disabled={!page.offset} onClick={() => setFilters(previous => ({ ...previous, offset: Math.max(0, page.offset - page.limit) }))}>Anterior</button>
          <button type="button" disabled={!page.hasNext} onClick={() => setFilters(previous => ({ ...previous, offset: page.offset + page.limit }))}>Siguiente</button>
        </div>
      </>}
    </div>,
    'directory-link': ({ attrs }) => <button {...attrs} className={(attrs.className || '') + ' directory-link'}
      onClick={() => onNavigate('community')}>Ver directorio completo <Material>arrow_forward</Material></button>,
  };
  return <StitchScreen name="admin" slots={slots} />;
}
