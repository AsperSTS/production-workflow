# Imagen de producción de Production Workflow: la API y el frontend ya compilado.
#
# Una sola imagen a propósito. FastAPI sirve `frontend/dist` en la raíz y la
# API bajo `/api`, así que no hace falta un servidor de estáticos aparte ni
# una configuración de CORS: todo es el mismo origen, que es lo que permite la
# cookie `SameSite=Strict` de la sesión.
#
# Las dos imágenes base van fijadas por versión Y por digest, igual que
# postgres en compose.yaml: si alguien reemplazara la etiqueta, esto no la
# descargaría. Revisadas en .claude/skills/REVISION.md.

# ----------------------------------------------------------------- frontend
FROM node:24.22.1-trixie-slim@sha256:43b9ba1142b8dcf33fa8f922ca1be85714adc444e0586c7cf7726daaeabc1bea AS frontend

WORKDIR /origen

# pnpm sale de corepack, con la versión que fija package.json: nada de npm.
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN corepack enable && corepack prepare --activate

# `--frozen-lockfile` falla si el lock no cuadra con package.json, que es lo
# que impide que una compilación traiga una versión que nadie revisó.
RUN pnpm install --frozen-lockfile --ignore-scripts

COPY frontend/ ./
RUN pnpm build


# ---------------------------------------------------------------------- api
FROM python:3.13.17-slim-trixie@sha256:fe14fd57a4c0361110eaa0c284112b189750bcb43fb04bb5d1ee7b7744027ccf

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=America/Mexico_City

WORKDIR /app

# All transitive versions and wheel hashes are locked; no source build scripts.
# The external BuildKit cache accelerates clean builds without entering the image.
COPY api/requirements-linux.lock ./
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --require-hashes --only-binary=:all: -r requirements-linux.lock

COPY api/ ./api/
COPY --from=frontend /origen/dist ./frontend/dist

# Sin root: si alguien se saliera del proceso, no es dueño de nada.
RUN useradd --create-home --uid 10001 tableros \
    && chown -R tableros:tableros /app
USER tableros

EXPOSE 8000

# `/api/salud` responde solo si además llega a la base: un contenedor que
# arranca pero no ve Postgres no debe darse por sano.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/salud', timeout=4).status == 200 else 1)"

# Un worker por núcleo lo decide el despliegue; dos es el arranque razonable
# para un grupo de tableros. El proxy de planta pone HTTPS por delante.
CMD ["python", "-m", "uvicorn", "tableros.api.app:app", \
     "--app-dir", "api", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
