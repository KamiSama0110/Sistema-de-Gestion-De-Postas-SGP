# Pruebas del backend

Suite automática que cubre la API completa (autenticación, catálogos, guardias,
planes de cuadro, incidencias, panel, reportes, auditoría) más las utilidades
compartidas. No necesita PostgreSQL ni el servidor levantado: todo corre contra
un SQLite temporal.

## Puesta en marcha

```bash
cd backend
pip install -r requirements-dev.txt   # incluye requirements.txt + pytest, httpx y aiosqlite
python -m pytest                      # toda la suite (~30 s)
```

Comandos habituales:

| Comando | Qué hace |
|---------|----------|
| `python -m pytest` | Toda la suite. |
| `python -m pytest tests/test_api_guardias.py` | Un módulo concreto. |
| `python -m pytest -k "cargo and duplicado"` | Filtra por nombre de prueba. |
| `python -m pytest -x` | Se detiene en el primer fallo. |
| `python -m pytest -q --tb=short` | Salida compacta con traza corta. |
| `python -m pytest -v` | Nombre de cada prueba. |

La configuración por defecto vive en `backend/pytest.ini` (`testpaths`,
`pythonpath` y filtros de avisos), así que `pytest` funciona igual desde
`backend/` que desde la raíz del repositorio.

## Cómo está montado

```
backend/tests/
├── conftest.py              # entorno, motor SQLite, fixtures de BD y de sesión
├── fabricas.py              # helpers que crean datos por la propia API
├── utilidades.py            # dobles en memoria (FakeSession) para pruebas unitarias
├── test_utils.py            # validadores y regla de cierre (sin BD)
├── test_importacion*.py     # importación desde Excel (unitarias)
├── test_api_importacion.py  # importación desde Excel (extremo a extremo)
└── test_api_*.py            # un módulo por área funcional de la API
```

Cada prueba de API recibe su propia base de datos: el fixture `motor` crea un
archivo SQLite en `tmp_path` con todo el esquema (`Base.metadata.create_all`) y
lo destruye al terminar. Nada se comparte entre pruebas, así que el orden de
ejecución no importa.

### Fixtures disponibles

| Fixture | Devuelve |
|---------|----------|
| `motor` | Motor `sqlite+aiosqlite` con el esquema creado. |
| `bd` | Acceso directo a la BD: `bd.agregar(obj)`, `bd.contar(Modelo, campo=valor)`, `bd.ejecutar(fn_async)`. |
| `cliente` | `TestClient` de la app apuntando a la BD de la prueba (sin token). |
| `admin` | Usuario administrador (`admin`). |
| `cabeceras` | Cabeceras con un token de administrador válido. |
| `cliente_admin` | `cliente` con las cabeceras del administrador ya puestas. |
| `hash_admin` | Hash bcrypt de la contraseña del admin, calculado una sola vez por sesión. |
| `escenario_basico` | Cargo + posta con turno + ASP + cuadro. |
| `crear_escenario` | Función `crear_escenario(fecha)` que monta un plan de cuadro con una guardia y una cuenta de cuadro. |
| `db` | `FakeSession` para las pruebas unitarias de importación. |

### Fábricas

`fabricas.py` centraliza los datos de ejemplo para que las pruebas se lean como
una historia: `crear_cargo`, `crear_posta`, `crear_asp`, `crear_cuadro`,
`crear_franja`, `crear_plan`, `turno`, `fecha_futura`. Los CI de ejemplo son
válidos de verdad (fecha de nacimiento y paridad del séptimo dígito):

| Constante | CI | Nacimiento | Sexo |
|-----------|----|------------|------|
| `CI_FEMENINO` | `90010132345` | 1990-01-01 | femenino |
| `CI_FEMENINO_2` | `85020232345` | 1985-02-02 | femenino |
| `CI_MASCULINO` | `88031522345` | 1988-03-15 | masculino |

## Detalles que conviene conocer

- **SQLite en archivo, no en memoria.** El motor usa `NullPool`, así que
  `sqlite+aiosqlite://` (en memoria) daría una base vacía en cada conexión.
  Por eso `conftest.py` usa un archivo dentro de `tmp_path`.
- **`franja_cuadro.dias_semana`.** En PostgreSQL es `ARRAY(Integer)`; SQLite no
  soporta ese tipo. `conftest.py` cambia el tipo del metadata a `JSON` solo para
  las pruebas. Es la única diferencia entre el esquema de prueba y el real.
- **Sin `pytest-asyncio`.** Las pruebas son síncronas; cuando hace falta tocar
  la BD directamente, `BaseDeDatos` envuelve el bloque en `asyncio.run`.
- **`bcrypt` es lento a propósito** (12 rondas). El hash del admin se calcula una
  vez por sesión (`hash_admin`) para no pagar ese coste en cada prueba.
- **Variables de entorno.** `conftest.py` define `SECRET_KEY`, `ADMIN_USERNAME`,
  `ADMIN_PASSWORD` y un `DATABASE_URL` de PostgreSQL ficticio antes de importar
  la app: `app/core/config.py` valida la configuración al cargarse y
  `app/core/database.py` crea el motor con `pool_size`, que SQLite no acepta.
  Ese motor nunca se conecta en las pruebas.
- **Arranque anulado.** El `lifespan` de la app crearía el administrador inicial
  contra PostgreSQL; en las pruebas se sustituye `crear_admin_inicial` por una
  función vacía y el limitador de peticiones se desactiva.
- **Auditoría real.** Los registros de auditoría los escribe un listener de
  SQLAlchemy, así que `test_api_auditoria.py` verifica de paso que ese mecanismo
  sigue enganchado a las operaciones de la API.

## Qué cubre cada módulo

| Archivo | Área |
|---------|------|
| `test_api_base.py` | Arranque, health check, 401 sin token, listados básicos. |
| `test_api_auth.py` | Login, refresh con rotación, logout, cambio de contraseña, roles y bloqueo de cuentas. |
| `test_api_cargos.py` | Catálogo de cargos: normalización, duplicados, ámbitos, búsqueda, paginación, renombrado. |
| `test_api_postas.py` | Postas y turnos: validaciones, cruce de medianoche, estados, duplicados. |
| `test_api_asp.py` | ASP: CI cubano, teléfono, edad, cargos por ámbito, transiciones de estado. |
| `test_api_cuadros.py` | Cuadros, cuentas de acceso y filtros del listado. |
| `test_api_guardias.py` | Ciclo de vida de guardias ASP: llegada, novedades, finalización, ausencias, cancelación. |
| `test_api_guardias_cuadro.py` | Ciclo de vida de guardias de cuadro, panel del cuadro e incidencias. |
| `test_api_feriados_franjas.py` | Feriados y franjas horarias de cuadro. |
| `test_api_planes.py` | Planes mensuales: generación, asignación, calendario, aprobación y rechazo. |
| `test_api_dashboard.py` | Resumen del panel: contadores, guardias del día, tendencia y alertas. |
| `test_api_reportes.py` | Reportes de ASP y de cuadros: contrato, periodos y validaciones de rango. |
| `test_api_auditoria.py` | Listado, filtros, paginación y diff de la auditoría. |
| `test_api_importacion.py` | Importación desde Excel de punta a punta. |
| `test_importacion.py`, `test_importacion_catalogos.py` | Reglas de la importación con dobles en memoria. |
| `test_utils.py` | Validadores, normalización de textos/teléfonos/CI y regla de cierre de 24 h. |

## Añadir una prueba nueva

1. Elige el módulo `test_api_<área>.py` (o crea uno si el área es nueva).
2. Usa `cliente_admin` para el camino feliz y `cliente` cuando pruebes permisos.
3. Prepara datos con `escenario_basico`, `crear_escenario` o las fábricas; si
   necesitas algo que no tiene endpoint (franjas, usuarios), usa `bd.agregar`.
4. Comprueba siempre el `status_code` con el texto de la respuesta en el
   assert, para que un fallo diga qué pasó: `assert r.status_code == 201, r.text`.
5. Los mensajes de error se comprueban por fragmento (`"máximo permitido" in
   detalle`), no por la cadena completa: así el test sigue siendo útil si se
   pule la redacción.

## Antes de dar por buena una tanda de cambios

```bash
cd backend  && python -m pytest
cd frontend && npm run build && npx oxlint src && npx eslint src
```

## Limitaciones

- La suite valida el comportamiento sobre SQLite, no sobre PostgreSQL. Las
  diferencias que pueden escaparse son de tipos nativos (`ARRAY`, `JSONB`) y de
  restricciones a nivel de motor; los `CHECK` y las claves foráneas sí se
  comprueban porque están declarados en el metadata.
- No hay pruebas de rendimiento ni de concurrencia.
- El frontend no tiene pruebas automatizadas: se valida con `npm run build`,
  `oxlint` y `eslint`. Es la siguiente mejora natural de la suite.
