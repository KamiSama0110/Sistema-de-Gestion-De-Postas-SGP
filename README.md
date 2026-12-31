<div align="center">

<img src="icon.svg" alt="Logo de SGP" width="96" height="96">

# Sistema de Gestión de Postas (SGP)

Aplicación web para planificar, controlar y reportar las guardias de seguridad de una instalación: postas, turnos, agentes (ASP) y guardias de cuadros.

![Versión](https://img.shields.io/badge/versi%C3%B3n-1.0.0-1565C0?style=flat-square)
![Estado](https://img.shields.io/badge/estado-en%20desarrollo-E65100?style=flat-square)
![Idioma](https://img.shields.io/badge/idioma-espa%C3%B1ol-2E7D32?style=flat-square)

![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.136-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%20async-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-2.13-E92063?style=flat-square&logo=pydantic&logoColor=white)
![Alembic](https://img.shields.io/badge/Alembic-1.18-6BA81E?style=flat-square)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-13%2B-4169E1?style=flat-square&logo=postgresql&logoColor=white)

![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?style=flat-square&logo=vuedotjs&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![Vuetify](https://img.shields.io/badge/Vuetify-4.1-1867C0?style=flat-square&logo=vuetify&logoColor=white)
![Pinia](https://img.shields.io/badge/Pinia-3-FFD859?style=flat-square&logo=pinia&logoColor=black)
![Vue Router](https://img.shields.io/badge/Vue%20Router-5-4FC08D?style=flat-square&logo=vuedotjs&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-20.19%2B%20%7C%2022.12%2B-5FA04E?style=flat-square&logo=nodedotjs&logoColor=white)
![npm](https://img.shields.io/badge/npm-gestor%20de%20paquetes-CB3837?style=flat-square&logo=npm&logoColor=white)

</div>

---

## Contenido

- [Descripción](#descripción)
- [Funcionalidades](#funcionalidades)
- [Reglas de negocio](#reglas-de-negocio)
- [Tecnologías](#tecnologías)
- [Cómo está organizado](#cómo-está-organizado)
- [Requisitos](#requisitos)
- [Instalación y puesta en marcha](#instalación-y-puesta-en-marcha)
- [Variables de entorno](#variables-de-entorno)
- [Datos de prueba](#datos-de-prueba)
- [Roles y permisos](#roles-y-permisos)
- [Seguridad (resumen)](#seguridad-resumen)
- [API](#api)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Comandos útiles](#comandos-útiles)
- [Pruebas](#pruebas)
- [Capturas de pantalla](#capturas-de-pantalla)
- [Estado del proyecto](#estado-del-proyecto)

---

## Descripción

SGP centraliza la operación diaria de seguridad en dos módulos:

| Módulo | Qué gestiona |
|--------|--------------|
| **Operativo (ASP)** | Cargos, Agentes de Seguridad y Protección (ASP), postas y sus turnos, guardias diarias con llegada, salida, ausencias y novedades, reportes y auditoría. |
| **Guardias de cuadros** | Cuadros y sus cuentas de acceso, franjas horarias, feriados, planes mensuales con generación automática y aprobación, ciclo de vida de cada guardia, incidencias y panel propio del cuadro. |

Ambos módulos se integran en un **panel principal** que resume el estado del día, las alertas que requieren acción, los indicadores de los últimos 30 días y el avance del plan de cuadros del mes.

Toda la interfaz y los mensajes del sistema, incluidos los errores de validación del backend, están en español.

---

## Funcionalidades

### Panel principal

- Estado del día de guardias ASP y de cuadros, con indicador neutro de **"Sin llegada registrada"**.
- **Alertas accionables** que llevan directamente a la vista filtrada correspondiente:
  - Turnos con **dotación incompleta**: cada turno indica cuántos ASP faltan por planificar e incluye un botón **Planificar** que abre el formulario de guardia ya rellenado.
  - Guardias **sin cerrar** (más de 24 h después del fin del turno), separadas en *sin llegada* y *sin salida*.
  - Novedades críticas recientes e incidencias de cuadros **pendientes de seguimiento**.
- Indicadores de los últimos 30 días: cumplimiento, ausentismo y **ausencias sin justificar**, calculados sobre guardias cerradas.
- Avance del plan de cuadros del mes: finalizadas, próximas, sin cerrar, incumplidas y canceladas.
- Botón **Marcar como atendida** para cerrar el seguimiento de una incidencia desde el propio panel.

### Operativo (ASP)

- Catálogo de cargos compartido con cuadros (ámbito `asp`, `cuadro` o `ambos`).
- Alta y gestión de ASP con estados (activo, suspendido, baja temporal o definitiva).
- Postas (interior, perimetral, móvil, punto crítico) con turnos configurables y número de ASP requeridos por turno.
- Guardias diarias: planificar, confirmar llegada con hora exacta, finalizar, marcar ausente (justificada o no) y cancelar.
- Registro de novedades por guardia con tipo y severidad.
- Filtro **Sin cerrar** en el listado de guardias.
- Auditoría automática de cambios con vista de diferencias.

### Guardias de cuadros

- Cuadros con cuenta de acceso propia (rol `cuadro`).
- Franjas horarias y feriados (con sugerencias automáticas).
- Planes mensuales: borrador → pendiente de aprobación → aprobado o rechazado, con opción de reabrir.
- Generación automática de guardias respetando franjas, feriados y el máximo de guardias por cuadro al mes.
- Ciclo de vida de la guardia: iniciar, finalizar, marcar incumplida o cancelar. Incluye filtro **Sin cerrar**.
- Incidencias registradas por el propio cuadro o por el administrador, con seguimiento.
- Panel del cuadro: sus guardias, su planificación mensual y sus incidencias.

### Reportes

| Módulo | Reportes disponibles |
|--------|----------------------|
| ASP | Cobertura, ausentismo, horas por ASP, incidencias (novedades) y tardanzas. |
| Cuadros | Cumplimiento del plan, guardias por cuadro, incidencias, días sin cubrir e incumplimientos. |

Todos los reportes se exportan a **PDF** y **Excel (.xlsx)** directamente desde el navegador. En los reportes paginados, como el de incidencias de cuadros, la exportación incluye todos los registros del período con los filtros aplicados, no solo la página visible.

---

## Reglas de negocio

### Guardias de ASP

| Estado | Significado | ¿Ocupa cupo? | ¿Editable? |
|--------|-------------|:------------:|:----------:|
| `planificada` | Asignada, el ASP aún no llegó. | Sí | Sí |
| `activa` | Llegada confirmada. | Sí | No |
| `finalizada` | Salida registrada. | Sí | No |
| `ausente` | El ASP no se presentó (justificada o no). Estado definitivo. | Sí | No |
| `cancelada` | Guardia anulada. Estado definitivo. | Sí | No |

- **Cupo por turno:** un turno no admite más guardias por día que sus `asp_requeridos`. Las guardias canceladas y ausentes **también ocupan cupo**, porque son definitivas y se conservan para los reportes.
- **Dotación incompleta:** solo se avisa de turnos que tienen al menos una guardia ese día y aún tienen cupos libres. Un turno sin guardias no genera aviso, porque no todos los turnos funcionan todos los días.
- **Llegada:** se registra la hora exacta indicada por el administrador. La tardanza se calcula sin minutos de tolerancia.
- **Sin cerrar:** una guardia `planificada` o `activa` cuyo turno terminó hace más de **24 horas**. Se tienen en cuenta los turnos que cruzan la medianoche.
- **Cumplimiento y ausentismo:** se calculan sobre las guardias **cerradas** (finalizadas + ausentes), así que siempre suman 100 %. Las guardias aún abiertas se informan aparte como *pendientes no incluidas*. El panel y los reportes usan la misma base.

### Guardias de cuadros

- Solo las guardias de **planes aprobados** cuentan en los indicadores y en las alertas.
- **Sin cerrar:** la misma regla de 24 horas tras el fin de la franja.
- **Cumplimiento del plan:** `finalizadas / (finalizadas + incumplidas)`. Las vencidas sin cerrar no se incluyen y se muestran con un enlace al listado filtrado.
- **Incidencias:** quedan *pendientes de seguimiento* hasta que el administrador las marca como atendidas. Al hacerlo puede añadir las acciones tomadas.

---

## Tecnologías

| Capa | Tecnologías |
|------|-------------|
| **Backend** | FastAPI · SQLAlchemy 2.0 (async) · asyncpg · Pydantic v2 · pydantic-settings · Alembic · PyJWT · bcrypt · slowapi |
| **Frontend** | Vue 3 (Composition API) · Vite · Vuetify 4 (Material Design 3) · Pinia · Vue Router · Axios · jsPDF + jspdf-autotable · SheetJS (xlsx) |
| **Base de datos** | PostgreSQL con migraciones Alembic |
| **Herramientas** | npm · FastAPI CLI · ESLint · oxlint · Prettier |
| **Diseño** | Paleta corporativa azul (`#1565C0`), iconos Material Design Icons, fuente Roboto |

## Cómo está organizado

- **Frontend (`frontend/`)**: aplicación Vue 3. La interfaz está en `src/views/`, el estado de sesión en `src/stores/`, las llamadas a la API en `src/api/` y las rutas/permisos en `src/router/`.
- **Backend (`backend/`)**: API FastAPI bajo `/api/v1`. Las rutas están en `app/routers/`, la lógica de negocio en `app/services/`, los modelos de base de datos en `app/models/` y los esquemas de validación en `app/schemas/`.
- **Base de datos**: PostgreSQL. Los cambios de esquema se manejan con migraciones Alembic (`backend/alembic/`).
- **Autenticación**: inicio de sesión con JWT (access token) y refresh token. El rol real del usuario se valida en la base de datos en cada petición.

---

## Requisitos

| Herramienta | Versión |
|-------------|---------|
| Python | 3.13 o superior (versión usada en CI) |
| PostgreSQL | 13 o superior |
| Node.js | `^20.19.0` o `>=22.12.0` |
| npm | Incluido con Node.js |

---

## Instalación y puesta en marcha

### 1. Clonar el repositorio

```bash
git clone https://github.com/KamiSama0110/Sistema-de-Gestion-De-Postas-SGP.git
cd Sistema-de-Gestion-De-Postas-SGP
```

### 2. Base de datos

Crea un usuario y una base de datos en PostgreSQL (los valores coinciden con `.env.example`):

```sql
CREATE USER sgp_user WITH PASSWORD 'sgp_password';
CREATE DATABASE sgp_db OWNER sgp_user;
```

### 3. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate          # En Windows: venv\Scripts\activate
pip install -r requirements.txt   # Incluye fastapi-cli para el comando "fastapi dev"
```

Configura las variables de entorno. El archivo `.env` debe estar en `backend/`:

```bash
cp .env.example .env
# Edita .env: credenciales de la base de datos, SECRET_KEY (mínimo 32 caracteres)
# y ADMIN_PASSWORD (mínimo 8 caracteres)
```

Aplica las migraciones, crea el administrador y levanta el servidor de desarrollo:

```bash
alembic upgrade head
python crear_admin.py
fastapi dev app/main.py
```

| Recurso | URL |
|---------|-----|
| API | `http://localhost:8000/api/v1` |
| Documentación interactiva (Swagger) | `http://localhost:8000/docs` |
| Documentación (ReDoc) | `http://localhost:8000/redoc` |
| Estado del servicio | `http://localhost:8000/health` |

El administrador inicial **no se crea automáticamente** al arrancar. Después de aplicar migraciones, créalo de forma explícita:

```bash
python crear_admin.py
```

Si ya existe y necesitas sincronizar la contraseña con `ADMIN_PASSWORD` del `.env`:

```bash
python crear_admin.py --reset-password
```

Para un entorno de demostración puedes usar `SEED_DB=true` (el seed crea datos y usuarios de prueba).

### 4. Frontend

En otra terminal:

```bash
cd frontend
npm install
npm run dev
```

La aplicación queda disponible en `http://localhost:5173` y consume la API indicada en `VITE_API_URL` (por defecto `http://localhost:8000/api/v1`).

### 5. Despliegue con Docker

```bash
# Define ADMIN_PASSWORD y SECRET_KEY en tu entorno (o en un .env no versionado).
docker compose up -d --build
docker compose exec backend python crear_admin.py
```

El contenedor aplica las migraciones al arrancar, pero **no crea el administrador**: ejecuta el bootstrap explícito anterior antes de iniciar sesión. Si el admin ya existía y quieres sincronizar la contraseña con `ADMIN_PASSWORD`, usa `docker compose exec backend python crear_admin.py --reset-password`.

---

## Variables de entorno

Archivo `backend/.env`:

| Variable | Valor por defecto | Descripción |
|----------|-------------------|-------------|
| `APP_NAME` | `Sistema de Gestión de Postas` | Nombre de la aplicación. |
| `APP_VERSION` | `1.0.0` | Versión mostrada en la API. |
| `DEBUG` | `false` | Modo depuración. |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | `localhost` / `5432` / `sgp_db` | Conexión a PostgreSQL. |
| `DB_USER` / `DB_PASSWORD` | `sgp_user` / `sgp_password` | Credenciales de PostgreSQL. |
| `DATABASE_URL` | *(vacío)* | URL completa. Si se define, tiene prioridad sobre `DB_*`. Admite `postgres://` y convierte `sslmode=` en `ssl=`. |
| `SECRET_KEY` | *(obligatoria, mín. 32)* | Clave para firmar los JWT. |
| `ALGORITHM` | `HS256` | Algoritmo de firma de los JWT. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Duración de la sesión de acceso. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Duración de la sesión de renovación. |
| `ADMIN_USERNAME` | *(obligatoria)* | Usuario administrador inicial. |
| `ADMIN_PASSWORD` | *(obligatoria, mín. 8)* | Contraseña del administrador inicial. |
| `CORS_ORIGINS` | `http://localhost:5173` | Orígenes permitidos, separados por comas. |
| `SEED_DB` | `false` | Ejecuta el seed al arrancar (útil en entornos de demostración). |
| `MAX_GUARDIAS_CUADRO_POR_MES` | `1` | Máximo de guardias por cuadro en un mes. |

Frontend (opcional, archivo `frontend/.env`):

| Variable | Valor por defecto | Descripción |
|----------|-------------------|-------------|
| `VITE_API_URL` | `http://localhost:8000/api/v1` | URL base de la API. |

---

## Datos de prueba

```bash
cd backend
python seed.py                    # Recrea las tablas y carga el conjunto completo (ASP + cuadros)
python seed.py --cuadros-prueba   # Solo añade 42 cuadros de prueba (CI con prefijo TEST-)
```

El conjunto completo incluye:

- 23 cargos (6 compartidos y 17 exclusivos de cuadros), 51 cuadros (47 activos), 2 franjas y 24 feriados.
- 42 ASP (37 activos), 10 postas y 20 turnos.
- Guardias de ASP de los últimos meses con novedades.
- 7 planes mensuales de cuadros (pasados, actual y siguiente) con guardias generadas e incidencias.

| Usuario | Contraseña | Rol |
|---------|------------|-----|
| `admin` | La definida en `ADMIN_PASSWORD` en `.env` (crear con `python crear_admin.py`) | admin |

> `crear_admin.py` solo crea al administrador; el seed completo crea además las cuentas de prueba `cuadro1` a `cuadro4` con la contraseña `cuadro1234` (no lo uses en producción). En una instalación real, las cuentas de cuadro se crean desde la aplicación (`POST /cuadros/{id}/cuenta`). En producción (`DEBUG=false`) no se permiten contraseñas de demostración para el administrador; en desarrollo (`DEBUG=true`) se permiten solo con advertencia.

---

## Roles y permisos

| Rol | Acceso |
|-----|--------|
| `admin` | Todo el sistema: panel principal, módulo operativo, cuadros, planes, reportes y auditoría. |
| `cuadro` | Solo su panel (`/mis-guardias`, `/mi-planificacion`) y sus propias incidencias. El router lo redirige y el backend responde 403 en el resto. |

El rol se lee de la base de datos en cada petición, no del token.

**Cuentas de cuadro:** el administrador crea primero el cuadro (`POST /cuadros`) y después su cuenta (`POST /cuadros/{id}/cuenta`). La contraseña inicial la asigna el administrador; el cuadro puede cambiarla desde su sesión.

## Seguridad (resumen)

- **Sesión**: al iniciar sesión se entrega un access token (JWT, corta duración) y un refresh token (más larga duración). El access token se usa en memoria en el frontend; el refresh token se guarda en `sessionStorage`.
- **Refresh y cierre de sesión**: el refresh token se rota al renovarse. Al cerrar sesión, el access token queda revocado en la base de datos, por lo que no se puede reutilizar aunque todavía no haya expirado.
- **Contraseñas y secretos**: las contraseñas se guardan con hash (`bcrypt`). `SECRET_KEY` y `ADMIN_PASSWORD` se validan por configuración; en producción (`DEBUG=false`) no se permite usar contraseñas de demostración conocidas.
- **Protecciones extra**: límite de intentos en login/refresh, validación de roles en backend, CORS configurable y cabeceras de seguridad en la API.

### Limitaciones actuales

- Sin notificaciones push.
- Pensado para una sola instancia (no distribuido).
- Sin multi-tenant.
- Sin pruebas automáticas de extremo a extremo en navegador.

---

## API

Todos los endpoints están bajo `/api/v1` y usan autenticación Bearer (JWT). La documentación completa está en `/docs`.

### Autenticación

| Método | Ruta | Rol |
|--------|------|-----|
| POST | `/auth/login` | público (máx. 5 intentos por minuto) |
| POST | `/auth/refresh` | público (máx. 10 por minuto) |
| POST | `/auth/logout` | autenticado |
| GET | `/auth/me` | autenticado |
| PATCH | `/auth/cambiar-contrasena` | autenticado |

### Panel principal

| Método | Ruta | Rol |
|--------|------|-----|
| GET | `/dashboard/resumen` | admin |

Devuelve el estado del día, las alertas, los indicadores, la tendencia y las clasificaciones de ASP y cuadros.

### Operativo (ASP)

| Recurso | Endpoints | Rol |
|---------|-----------|-----|
| Cargos | `GET/POST /cargos`, `GET/PATCH /cargos/{id}`, `PATCH /cargos/{id}/estado` | admin |
| ASP | `GET/POST /asp`, `GET/PATCH /asp/{id}`, `PATCH /asp/{id}/estado` | admin |
| Postas | `GET/POST /postas`, `GET/PATCH /postas/{id}`, `PATCH /postas/{id}/estado`, `POST /postas/{id}/turnos`, `GET /postas/turnos`, `PATCH /postas/turnos/{id}`, `PATCH /postas/turnos/{id}/estado` | admin |
| Guardias | `GET/POST /guardias`, `GET/PATCH /guardias/{id}`, `PATCH /guardias/{id}/confirmar-llegada`, `/finalizar`, `/ausente`, `/cancelar`, `GET/POST /guardias/{id}/novedades` | admin |
| Reportes | `GET /reportes/cobertura`, `/ausentismo`, `/horas-asp`, `/incidencias`, `/tardanzas` | admin |
| Auditoría | `GET /auditoria`, `GET /auditoria/{id}/diff` | admin |

### Guardias de cuadros

| Recurso | Endpoints | Rol |
|---------|-----------|-----|
| Cuadros | `GET/POST /cuadros`, `GET/PATCH /cuadros/{id}`, `PATCH /cuadros/{id}/estado`, `GET/POST /cuadros/{id}/cuenta`, `PATCH /cuadros/{id}/cuenta/password` | admin |
| Franjas | `GET /franjas-cuadro`, `PATCH /franjas-cuadro/{id}` | admin |
| Feriados | `GET/POST /feriados`, `GET/POST /feriados/sugeridos`, `PATCH/DELETE /feriados/{id}` | admin |
| Planes | `GET/POST /planes-guardia-cuadro`, `GET/PATCH/DELETE /planes-guardia-cuadro/{id}`, `POST .../{id}/enviar`, `/aprobar`, `/rechazar`, `/reabrir`, `/generar`, `/guardias`, `GET .../{id}/calendario`, `/candidatos` | admin |
| Guardias de cuadro | `GET /guardias-cuadro`, `PATCH/DELETE /guardias-cuadro/{id}`, `POST /guardias-cuadro/{id}/iniciar`, `/finalizar`, `/incumplir`, `/cancelar`, `/incidencias` | admin |
| Incidencias | `GET /incidencias-cuadro`, `GET/PATCH /incidencias-cuadro/{id}` | admin |
| Reportes | `GET /reportes-cuadros/cumplimiento`, `/guardias-por-cuadro`, `/incidencias`, `/dias-sin-cubrir`, `/incumplimientos` | admin |

### Panel del cuadro

| Método | Ruta | Rol |
|--------|------|-----|
| GET | `/mis-guardias`, `/mis-guardias/{id}`, `/mis-guardias/{id}/incidencias` | cuadro |
| GET | `/mis-guardias/opciones-incidencia` | cuadro |
| POST | `/mis-guardias/{id}/incidencias` | cuadro |
| PATCH | `/mis-incidencias/{id}` | cuadro |
| GET | `/mi-planificacion?anio=&mes=` | cuadro |

### Convenciones

- **Paginación:** los listados aceptan `page` y `size` (máximo 100) y devuelven `{ total, page, size, items }`.
- **Filtro de guardias sin cerrar:** `GET /guardias?sin_cerrar=true` y `GET /guardias-cuadro?sin_cerrar=true` devuelven las guardias planificadas o activas cuyo fin pasó hace más de 24 horas. Se pueden combinar con `estado`.
- **Seguimiento de incidencias:** `PATCH /incidencias-cuadro/{id}` con `requiere_seguimiento: false` marca la incidencia como atendida.
- **Errores:** el campo `detail` es un texto o, en errores de validación, una lista de `{ loc, msg, type }`. Todos los mensajes están en español.

---

## Estructura del proyecto

```
SGP/
├── backend/
│   ├── app/
│   │   ├── core/           # Configuración, base de datos, seguridad (JWT + bcrypt),
│   │   │                   # límite de intentos y mensajes de error en español
│   │   ├── models/         # Modelos ORM: Cargo, ASP, Posta, TurnoPosta, Guardia, Novedad,
│   │   │                   # Usuario, RefreshToken, AuditLog, Cuadro, FranjaCuadro,
│   │   │                   # Feriado, PlanGuardiaCuadro, GuardiaCuadro, IncidenciaCuadro
│   │   ├── schemas/        # Esquemas Pydantic de entrada y salida
│   │   ├── services/       # Lógica de negocio (async)
│   │   ├── routers/        # Endpoints FastAPI montados en /api/v1
│   │   └── utils/          # Utilidades compartidas (validaciones, regla de cierre de 24 h)
│   ├── alembic/            # Migraciones
│   ├── tests/              # Suite de pytest (ver backend/tests/README.md)
│   ├── seed.py             # Datos de prueba
│   ├── pytest.ini
│   ├── requirements.txt
│   └── requirements-dev.txt
└── frontend/
    └── src/
        ├── api/            # Clientes Axios por entidad
        ├── components/     # Gráficos, diálogos de incidencias, resultados de reportes...
        ├── composables/    # useToast
        ├── plugins/        # Vuetify (tema MD3, paleta corporativa, idioma español)
        ├── router/         # Rutas con control de acceso por rol
        ├── stores/         # Pinia (sesión)
        ├── utils/          # Errores, formatos, constantes y exportación a Excel
        └── views/          # Inicio de sesión, panel principal, catálogos, guardias,
                            # cuadros, planes, incidencias, reportes y panel del cuadro
```

---

## Comandos útiles

### Backend (desde `backend/`)

| Comando | Descripción |
|---------|-------------|
| `fastapi dev app/main.py` | Servidor de desarrollo con recarga automática (puerto 8000). |
| `fastapi run app/main.py` | Servidor en modo producción. |
| `alembic upgrade head` | Aplica todas las migraciones. |
| `alembic revision --autogenerate -m "descripción"` | Genera una migración nueva. |
| `alembic downgrade base` | Revierte todas las migraciones. |
| `python seed.py` | Recrea la base de datos con datos de prueba. |
| `python -m pytest` | Corre la suite de pruebas (no necesita PostgreSQL). |

### Frontend (desde `frontend/`)

| Comando | Descripción |
|---------|-------------|
| `npm run dev` | Servidor de desarrollo (puerto 5173). |
| `npm run build` | Compilación para producción en `dist/`. |
| `npm run preview` | Sirve localmente la compilación de producción. |
| `npm run lint` | oxlint y ESLint con corrección automática (modifica archivos). |
| `npm run format` | Formatea el código con Prettier. |

---

## Pruebas

**Backend (pytest + httpx, SQLite en memoria, sin depender de PostgreSQL):** 357 pruebas que cubren autenticación, roles (admin/cuadro), CRUD principales, planes/guardias, reportes, importación, auditoría, configuración y utilidades. La cobertura medida más reciente fue 74.52% (umbral mínimo en CI: 68%).

```bash
cd backend
source .venv/bin/activate
python -m pytest
```

**Frontend (Vitest + Vue Test Utils):** 14 pruebas para el store de autenticación, el interceptor de refresh de Axios, guards del router y componentes clave.

```bash
cd frontend
npm run lint
npm run test
npm run build
```

**Migraciones (CI):** se validan contra PostgreSQL real con `alembic upgrade head`, `downgrade base`, `upgrade head` y `alembic check`.

**Docker (CI):** el workflow construye/levanta el stack y comprueba `/health`, la raíz del frontend y `/login`. Prueba local pendiente por el usuario (sin descargar imágenes).


## Capturas de pantalla

Capturas reales del sistema (con datos de prueba). Archivos en `docs/capturas/`.

| Vista | Captura |
|-------|---------|
| Inicio de sesión | ![Inicio de sesión](docs/capturas/login.png) |
| Panel principal | ![Panel principal](docs/capturas/panel.png) |
| ASP | ![ASP](docs/capturas/asp.png) |
| Guardias | ![Guardias](docs/capturas/guardias.png) |
| Plan mensual de cuadros | ![Plan mensual de cuadros](docs/capturas/plan-mensual-cuadros.png) |
| Importación Excel | ![Importación Excel](docs/capturas/importacion-excel.png) |


## Estado del proyecto

**Versión 1.0.0, en desarrollo activo.**

### Completado

- Módulo operativo de ASP completo: catálogos, guardias, novedades, reportes y auditoría.
- Módulo de guardias de cuadros: planes mensuales con generación automática y flujo de aprobación, ciclo de vida de las guardias, incidencias y panel del cuadro.
- Panel principal unificado con alertas accionables y reglas de cálculo coherentes con los reportes.
- Exportación de reportes a PDF y Excel.
- Interfaz y mensajes de error del backend completamente en español.
- Suite de 357 pruebas automáticas del backend (`pytest` sobre SQLite) y 14 del frontend (`vitest`).

### Limitaciones conocidas

- La lista de sesiones cerradas y el contador de intentos de inicio de sesión se guardan en memoria y se pierden al reiniciar el servidor. Las sesiones de renovación sí se guardan en la base de datos.
- `ADMIN_USERNAME/ADMIN_PASSWORD` no se aplican automáticamente al arrancar: se usan con `python crear_admin.py` (o `--reset-password`) y por el seed de demostración.
- Una guardia de cuadro cancelada sigue ocupando su franja y no se puede reasignar.
- La columna de texto `cuadro.cargo` se mantiene temporalmente junto a `cuadro.cargo_id` por compatibilidad y se eliminará en una versión posterior.

### Notas técnicas

- `alembic.ini` contiene una URL fija que se reemplaza en tiempo de ejecución por `settings.DATABASE_URL_RESOLVED` (ver `alembic/env.py`).
- Las fechas se guardan sin zona horaria (`Date` / `DateTime`). Los turnos que cruzan la medianoche se calculan con utilidades compartidas.
- La auditoría se registra automáticamente mediante un listener de SQLAlchemy. Solo se excluye la tabla `novedad`.
