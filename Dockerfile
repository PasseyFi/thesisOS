FROM node:22-slim AS frontend

WORKDIR /app/frontend
RUN corepack enable && corepack prepare pnpm@9.15.9 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend ./
ARG VITE_PB_URL=http://localhost:8090
ENV VITE_PB_URL=$VITE_PB_URL
RUN pnpm build

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV STORAGE_BACKEND=pocketbase
ENV HOSTED_MODE=true
ENV POCKETBASE_URL=http://pocketbase:8090

COPY pyproject.toml README.md ./
COPY backend ./backend
COPY data ./data
COPY --from=frontend /app/frontend/dist ./frontend/dist

RUN pip install --no-cache-dir -e .

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
