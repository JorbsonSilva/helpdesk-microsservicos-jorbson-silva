FROM python:3.12-slim

RUN useradd --create-home --uid 10001 helpdesk && mkdir /dados && chown helpdesk /dados

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/__init__.py app/config.py app/database.py app/erros.py app/seguranca_http.py ./app/
COPY app/auth ./app/auth
COPY app/usuarios ./app/usuarios
COPY servicos/usuarios/main.py ./main.py

USER helpdesk
ENV DATABASE_URL=sqlite:////dados/usuarios.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
