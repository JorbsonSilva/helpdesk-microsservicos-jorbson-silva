FROM python:3.12-slim

RUN useradd --create-home --uid 10001 helpdesk && mkdir /dados && chown helpdesk /dados

WORKDIR /app
COPY requirements.txt .
COPY servicos/chamados/requirements.txt requirements-chamados.txt
RUN pip install --no-cache-dir -r requirements.txt -r requirements-chamados.txt

COPY app/__init__.py app/config.py app/database.py app/erros.py app/seguranca_http.py ./app/
COPY app/auth/__init__.py app/auth/identidade.py app/auth/tokens.py ./app/auth/
COPY app/chamados/__init__.py app/chamados/api.py app/chamados/esquemas.py app/chamados/modelos.py app/chamados/repositorio.py app/chamados/servico.py ./app/chamados/
COPY app/notificacoes/__init__.py app/notificacoes/esquemas.py app/notificacoes/modelos.py app/notificacoes/servico.py ./app/notificacoes/
COPY servicos/chamados/main.py ./main.py

USER helpdesk
ENV DATABASE_URL=sqlite:////dados/chamados.db \
    CHAMADOS_ISOLADO=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
