# syntax=docker/dockerfile:1
# Executor do pipeline: recebe o pedido do n8n e roda src/pipeline.py.
# O código NÃO é copiado para a imagem: ele é montado da sua máquina em /projeto (somente leitura),
# então mudanças no código valem na próxima execução sem rebuild. Só é preciso reconstruir
# a imagem quando mudarem as dependências (pyproject.toml / uv.lock).

FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Ambiente virtual FORA da pasta montada: não mexe no .venv do Windows.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /projeto

# Instala só as dependências do projeto, a partir do uv.lock (sem dependências de desenvolvimento)
RUN --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-install-project --no-dev

COPY n8n/executor/servidor.py /opt/executor/servidor.py

RUN useradd --create-home --shell /usr/sbin/nologin executor
USER executor

EXPOSE 8000
CMD ["python", "/opt/executor/servidor.py"]
