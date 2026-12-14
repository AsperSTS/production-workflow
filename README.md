# Production Workflow

Aplicación web para gestionar el día a día de un equipo de producción: quién está en qué puesto, qué tan calificado está, qué se evaluó y qué quedó pendiente. Reemplaza hojas de cálculo compartidas por un registro único, auditable y con reglas que se validan solas.

![Asistencia del día](screenshots/02-asistencia-del-dia.png)

## Qué hace

| Módulo | Para qué sirve |
|---|---|
| **Asistencia del día** | Cubo por colaborador, cuadrante y turno, con marcas de color y hallazgos automáticos (sin tutor, sin calificación, puesto sin cubrir). |
| **Matriz de habilidades** | Nivel de cada persona por puesto. Valida quién puede ser titular y quién puede capacitar. |
| **Metas** | Seguimiento semanal de objetivos con estados y contramedida por meta. |
| **Evaluación de rutina y 5S** | Listas de revisión diarias con totales calculados y alta de contramedidas. |
| **Contramedidas y avisos** | Acciones correctivas numeradas y avisos de cambio con responsable. |
| **Auditoría** | Bitácora de solo anexar: nada se borra ni se reescribe. |
| **Tablero de control** | Presencia, metas y 5S por mes, con lo urgente primero. |

<p>
  <img src="screenshots/04-matriz-de-habilidades.png" width="49%" alt="Matriz de habilidades">
  <img src="screenshots/11-tablero-de-control.png" width="49%" alt="Tablero de control">
</p>
<p>
  <img src="screenshots/05-metas.png" width="49%" alt="Metas">
  <img src="screenshots/08-contramedidas.png" width="49%" alt="Contramedidas">
</p>

## Stack

- **API:** FastAPI, SQLAlchemy Core, Alembic, PostgreSQL.
- **Frontend:** React 19, Vite, TanStack Router y Query, Base UI, Tailwind.
- **Contrato:** OpenAPI → tipos TypeScript y esquemas Zod generados; una prueba falla si la API cambia sin exportarlo.
- **Seguridad:** PIN con hash, bloqueo por intentos, permisos por tablero y bitácora protegida desde la base de datos.
- **Despliegue:** Docker.

## Probarlo en un minuto

El modo muestras abre la interfaz completa con datos sintéticos, sin base de datos ni sesión. Requiere [pnpm](https://pnpm.io).

```bash
cd frontend
pnpm install --frozen-lockfile --ignore-scripts
pnpm dev
```

Abre <http://127.0.0.1:5173/muestras>. Los cambios viven en memoria y se pierden al recargar.

## Instalación completa

```bash
cp .env.example .env && docker compose up -d        # PostgreSQL
cd api && mamba env create -f environment.yml       # Python 3.13
conda activate tableros-web
alembic upgrade head
pytest                                              # crea y borra sus propias bases
uvicorn tableros.api.app:app --reload               # API en :8000, docs en /api/docs
```

En otra terminal: `cd frontend && pnpm dev` (reenvía `/api` a `:8000`). Para producción, `pnpm build` y FastAPI sirve el frontend compilado desde el mismo proceso.

## Estructura

```
api/        FastAPI, dominio (core/), rutas (api/), migraciones y pruebas
frontend/   React: pantallas, componentes, cliente tipado y modo muestras
infra/      Roles de Postgres y respaldos
seguridad/  Reglas de Semgrep
```

## Licencia

[PolyForm Noncommercial 1.0.0](LICENSE). Puedes leerlo, usarlo y modificarlo sin fines comerciales. Para uso comercial o venta, pide autorización al autor.

Todos los nombres, grupos y datos del repositorio son sintéticos.
