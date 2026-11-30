# COLEGIA · Sistema escolar MAIN

Plataforma web para alumnos, docentes, apoderados y administradores.

## Cómo funciona

- **React Usuario → Spring Boot:** login, tareas, agenda, notas, asistencia y libreta PDF.
- **React Admin → Django:** cuentas, activación, vínculos familiares, aulas, cursos y matrículas.
- **Una base compartida:** Flyway prepara el esquema compartido y Django administra su tabla de sesiones y el registro de migraciones interno. El acceso usa sesiones, cookies y CSRF, con permisos comprobados en el servidor.

```text
backend/
  springboot/       API escolar Java y migraciones
  django-admin/     API administrativa Python
frontend/
  usuario/          React para alumno, docente y apoderado
  admin/            React para Administración
database/           Datos de demostración
docs/               Documentación técnica
scripts/            Herramientas y pruebas
docker-compose.yml  Ejecución del conjunto
.env.example        Configuración de ejemplo
```

`mobile/` se conserva y no se necesita para ejecutar la web.

## Instalación local desde cero

Instala Git, Docker Desktop o Docker Engine con Compose v2 y Python 3.10 o superior. Usa contenedores Linux. Java, MySQL y Node se ejecutan dentro de Docker.

```sh
git clone --branch web-frontend/backend-actualizado https://github.com/JeryBn/Proyecto-Integrador-MAIN.git
cd Proyecto-Integrador-MAIN
```

Copia `.env.example` a `.env` con `Copy-Item .env.example .env` en PowerShell o `cp .env.example .env` en Linux/macOS. Completa `DB_PASSWORD`, `DB_ROOT_PASSWORD` y `DJANGO_SECRET_KEY` con tres valores privados distintos. Un modo de generar cada valor es `python -c "import secrets; print(secrets.token_hex(32))"`. En equipos donde el intérprete se llama `python3`, usa ese nombre en los comandos Python. Deja `AI_PROVIDER=disabled`. Si los puertos están ocupados, cambia `WEB_USER_PORT`, `WEB_ADMIN_PORT`, `SPRING_PORT` y `DJANGO_PORT` en `.env`.

```sh
docker compose -p colegia-local config --quiet
python scripts/install-schema.py --project colegia-local
docker compose -p colegia-local up -d --build --wait --wait-timeout 300
```

### Flyway V1–V27

Ejecuta el instalador antes de iniciar las aplicaciones en un proyecto Compose local independiente. En un esquema vacío, aplica las migraciones incluidas hasta V26 y después V27. También puede completar V27 desde un esquema en V26. Ante un V27 creado por este instalador, comprueba su estado. Mantén el mismo nombre de proyecto en todos los comandos.

Flyway usa una cuenta dedicada y una contraseña aleatoria que se pasa por la entrada estándar. V27 recibe `SUPER` temporal y `UPDATE` temporal únicamente sobre `flyway_schema_history`. El instalador bloquea la cuenta, cierra sus conexiones y revoca los permisos temporales al finalizar o ante un fallo controlado. La cuenta permanece como definidora de los disparadores, con permisos limitados a las tablas y columnas que usan. MySQL conserva el registro binario y las claves foráneas activos y `log_bin_trust_function_creators=0`.

Si se pierde el proceso o Docker abruptamente durante la migración, deja detenidas las aplicaciones. Cuando MySQL vuelva a estar disponible, ejecuta inmediatamente:

```sh
python scripts/install-schema.py --project colegia-local --recover-account
```

Si Flyway hubiera aplicado DDL parcial, conserva el volumen y restaura el último respaldo comprobado en otro volumen antes de reintentar. En una primera instalación sin datos, usa un nombre de proyecto nuevo. Evita `flyway repair` automático. Si migras una instalación local con datos desde V26, genera y verifica antes un respaldo privado. Los servicios ordinarios arrancan con la migración deshabilitada en este Compose.

### Cuentas y datos ficticios

Para una demostración opcional, sobre una instalación nueva y antes de crear cuentas, ejecuta:

```sh
docker compose -p colegia-local exec django-admin python manage.py seed_school_demo --yes-local-demo
```

Elige una contraseña inicial local cuando aparezca el aviso sin eco. Úsala para las cuatro cuentas ficticias: `demo_alumno`, `demo_docente`, `demo_apoderado` y `demo_admin`. Administración solicita cambiar su contraseña inicial al ingresar. La carga crea cinco aulas de secundaria, tres periodos, cursos, matrículas y el vínculo familiar. Al repetir el comando, conserva las cuentas, sus contraseñas y los datos existentes. Rechaza mezclar la demostración con registros escolares previos.

En una instalación sin datos ficticios, crea únicamente la cuenta administrativa inicial y luego usa el portal para gestionar las cuentas escolares:

```sh
docker compose -p colegia-local exec django-admin python manage.py provision_admin --username admin --name Administrador --prompt
```

| Portal | Dirección predeterminada |
|---|---|
| Acceso común para los cuatro roles | http://localhost:5174/acceso |
| Comunidad escolar | http://localhost:5173/ |
| Administración | http://localhost:5174/admin.html |

Usa `localhost` para el inicio unificado. Para detener o reiniciar sin perder datos:

```sh
docker compose -p colegia-local stop
docker compose -p colegia-local up -d --wait --wait-timeout 300
```

`docker compose down` conserva los volúmenes. Evita `down -v` si deseas conservar los datos y los modelos. Mantén `.env`, respaldos y credenciales fuera de Git.

## Asistente local con Ollama (opcional)

Requiere Docker Compose v2. En un proyecto local propio, con los servicios base
ya configurados, ejecuta estos comandos desde la raíz. Usa el mismo nombre de
proyecto en ambos pasos.

```sh
docker compose -p colegia-local -f docker-compose.yml -f compose.ollama.yml run --rm --no-deps ollama-fetch
docker compose -p colegia-local -f docker-compose.yml -f compose.ollama.yml up -d --build
```

La primera ejecución descarga la imagen y los 986 MB de
`qwen2.5:1.5b` (Apache 2.0). El modelo queda en el volumen del proyecto
y se reutiliza en los reinicios. El proceso de descarga termina antes del
arranque del asistente. Para usar un proyecto local ya iniciado, sustituye
`colegia-local` por su nombre y conserva sus variables de entorno y puertos.
Si se recrean los backends en un proyecto ya activo, recarga Nginx en los dos portales
con `docker compose -p colegia-local exec web-usuario nginx -s reload` y
`docker compose -p colegia-local exec web-admin nginx -s reload`, usando el mismo
archivo de entorno del arranque.

El archivo opcional conecta Spring Boot y Django con la misma instancia de Ollama por una red privada.
Ollama se ejecuta en CPU, sin funciones de nube ni puerto publicado.
No requiere cuenta de Ollama ni clave API. El asistente admite consultas de hasta 2.000 caracteres.
En el panel administrativo acepta también borradores ficticios y sugerencias de organización escolar.
Usa `AI_SCHOOL_DEMO_USERS` y `AI_ADMIN_DEMO_USERS` en tu `.env` para indicar exclusivamente
las cuentas ficticias ya existentes. Spring atiende a los tres roles escolares y Django al administrador.
Ambos comparten un máximo de una inferencia y aplican una cuota de 20 consultas por cuenta cada 24 horas.
Las respuestas pueden contener errores. Revisa cada respuesta durante la demostración supervisada.
Si el modelo está ocupado o detenido, el asistente muestra un error y el
portal escolar continúa disponible.

Para reiniciar con IA, conserva ambos archivos de Compose:

```sh
docker compose -p colegia-local -f docker-compose.yml -f compose.ollama.yml stop
docker compose -p colegia-local -f docker-compose.yml -f compose.ollama.yml up -d --wait --wait-timeout 300
```

Elige un solo modo para tu proyecto. Desde el modo con IA, detén Ollama y
reaplica la configuración base para deshabilitar el asistente:

```sh
docker compose -p colegia-local -f docker-compose.yml -f compose.ollama.yml stop ollama
docker compose -p colegia-local up -d --wait --wait-timeout 300 springboot django-admin
docker compose -p colegia-local exec web-usuario nginx -s reload
docker compose -p colegia-local exec web-admin nginx -s reload
```

Conserva `AI_PROVIDER=disabled` en tu `.env` para el modo base. La configuración
opcional se aplica únicamente cuando se pasa `-f compose.ollama.yml`.

## Limitaciones y trabajo en equipo

- **IA:** demostraciones supervisadas con datos ficticios. El modelo puede responder con información incorrecta. Mantén limitados los usuarios autorizados.
- **SMTP:** el envío de correo necesita configurar y probar un servidor SMTP. Sin esa configuración, distribuye los códigos de activación mediante canales privados autorizados.
- **Push:** las notificaciones remotas necesitan configuración de Firebase y validación en un dispositivo. El repositorio excluye las credenciales de Firebase.
- **Android:** los contratos HTTP y las pruebas unitarias se verificaron. La ejecución de las pruebas instrumentadas en un dispositivo sigue pendiente. Configura en Android la dirección accesible de Spring Boot para tu laboratorio.

Trabaja en ramas propias y conserva la autoría del historial anterior. Usa las direcciones y credenciales locales de tu instalación.

Detalles: [arquitectura](docs/arquitectura/arquitectura.md), [API](docs/api/endpoints.md), [base de datos](database/README.md) y [verificaciones](docs/verificacion-colegia.md).
