# Integración de COLEGIA

La rama `main` reúne los flujos de COLEGIA y los portales React adaptados de `origin/web/frontend-backend`. Ambos portales y Android comparten la base de datos. El portal escolar y Android consumen Spring, y el panel usa Django. El modo básico de Spring sigue sirviendo la web en 8088.

## Probar el diseño

Con Docker, usa la configuración de [la guía de demostración](DEMO_LOCAL.md) y ejecuta `docker compose up --build --detach --wait`. Los servicios `portal` y `panel` publican los mismos puertos que el modo de desarrollo.

Para el modo de desarrollo, arranca los backends locales siguiendo la misma guía. Desde la raíz instala las dependencias y arranca cada portal en una terminal:

```powershell
npm --prefix frontend ci
npm --prefix frontend/usuario ci
npm --prefix frontend/admin ci
npm --prefix frontend/usuario run dev
```

```powershell
npm --prefix frontend/admin run dev
```

- [Portal escolar](http://127.0.0.1:5173/) y [portada pública](http://127.0.0.1:5173/bienvenida.html).
- [Administración](http://127.0.0.1:5174/).
- Android usa el portal escolar y el mismo panel React que el navegador. En el emulador de desarrollo ejecuta `adb reverse tcp:5173 tcp:5173`, `adb reverse tcp:5174 tcp:5174` y `adb reverse tcp:8088 tcp:8088`. Abre **Administración** en la app e ingresa con una cuenta administrativa.
- Para habilitar el panel en el APK de entrega, configura `MAIN_ADMIN_PUBLIC_ORIGIN` con el origen HTTPS del panel que sirve `/admin.html` y su API Django. La cuenta escolar y la administrativa conservan sesiones independientes.

Si el backend corre en otro puerto, establece `API_PROXY_TARGET` en la terminal del portal correspondiente antes de arrancarlo. Los servidores de desarrollo escuchan solo en la máquina local.

Los portales reutilizan los módulos de MAIN para chats, estados, asistente, llamadas, contactos, notas y asistencia. El panel reutiliza cuentas, invitaciones, cursos y matrículas. Los portales de desarrollo se prueban antes de cambiar las páginas que sirve el despliegue habitual.

El botón **Asistente COLEGIA** del panel abre el asistente de gestión escolar. Requiere una sesión de administración y usa Gemma a través de Ollama. Recibe el texto de la consulta y no carga expedientes ni datos de cuentas.

Si una instalación local existente devuelve `INVITATION_STORAGE_UNAVAILABLE`, comprueba que Spring haya aplicado la migración V36. Un operador de MySQL debe conceder `SELECT, INSERT, DELETE` sobre `account_activation_invitation` a la cuenta que usa Django, en el esquema y host de esa instalación. Docker configura los permisos al crear la base y el despliegue OCI los incluye en su script de permisos.

Las pantallas de evaluación por competencias, comunicados escolares y autoservicio de recuperación por correo de la rama original requieren sus propias APIs y migraciones. La gestión académica y el acceso de esta integración utilizan los flujos que ya ofrece MAIN.
