FROM node:24-bookworm-slim AS node-runtime

FROM python:3.14-slim-bookworm

COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node-runtime /usr/local/lib/node_modules /usr/local/lib/node_modules

RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js \
    /usr/local/bin/npm

RUN apt-get update && apt-get install -y \
    --no-install-recommends \
    ffmpeg \
    libcairo2 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.lock.txt .

RUN pip install --no-cache-dir -r requirements.lock.txt

COPY bridges/whatsapp/package*.json ./bridges/whatsapp/

RUN cd bridges/whatsapp && npm ci --omit=dev

COPY . .

RUN groupadd --system openconnect \
    && useradd --system --gid openconnect \
       --create-home openconnect \
    && mkdir -p /app/data \
       /app/bridges/whatsapp/customer_sessions \
    && chown -R openconnect:openconnect /app \
    && chmod 700 /app/data \
       /app/bridges/whatsapp/customer_sessions

USER openconnect

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

CMD ["python", "-m", "app.main", "--help"]
