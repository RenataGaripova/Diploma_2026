# SmartStock: one image with the Angular app and the Django API on one origin.

# ---- 1. Angular build ---------------------------------------------------
FROM node:24-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npx ng build --configuration production

# ---- 2. Django ----------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SMARTSTOCK_ENV_ID=prod \
    PORT=8000
RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app:app . .
COPY --chown=app:app --from=frontend /frontend/dist/sklad-ui/browser ./frontend/dist/sklad-ui/browser
# translations and static files are built into the image (no shell on the host);
# placeholder values: settings need them at import time, real ones come at run time
RUN SMARTSTOCK_SECRET_KEY=build-only SMARTSTOCK_ADMIN_SITE_URL=admin/ \
    SMARTSTOCK_DATABASE_URL=postgresql://build@localhost/build \
    sh -c "python manage.py compilemessages --ignore=frontend \
        && python manage.py collectstatic --noinput" \
    && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["sh", "scripts/start.sh"]
