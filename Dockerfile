FROM node:22-alpine AS tailwind-build

WORKDIR /build

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY tailwind.config.cjs /build/tailwind.config.cjs
COPY app/templates /build/app/templates
COPY app/static/src /build/app/static/src
RUN mkdir -p /build/app/static/css \
    && npx tailwindcss \
        --config /build/tailwind.config.cjs \
        --input /build/app/static/src/tailwind.css \
        --output /build/app/static/css/tailwind.css \
        --minify

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/tools

WORKDIR /app

COPY app/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY tools/webaudit /app/tools/webaudit
COPY app /app/app
COPY --from=tailwind-build /build/app/static/css/tailwind.css /app/app/static/css/tailwind.css

RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --home-dir /app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/data \
    && chown -R 1000:1000 /app

USER 1000:1000

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
