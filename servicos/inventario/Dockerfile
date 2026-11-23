FROM python:3.12-slim

RUN useradd --create-home --uid 10001 helpdesk && mkdir /dados && chown helpdesk /dados

WORKDIR /app
COPY requirements.txt .
COPY servicos/inventario/requirements.txt requirements-inventario.txt
RUN pip install --no-cache-dir -r requirements.txt -r requirements-inventario.txt

COPY app/__init__.py app/config.py app/database.py app/erros.py app/seguranca_http.py ./app/
COPY app/auth/__init__.py app/auth/identidade.py app/auth/tokens.py ./app/auth/
COPY app/inventario/__init__.py app/inventario/api.py app/inventario/esquemas.py app/inventario/modelos.py app/inventario/repositorio.py app/inventario/servico.py ./app/inventario/
COPY servicos/inventario/main.py ./main.py

USER helpdesk
ENV DATABASE_URL=sqlite:////dados/inventario.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
