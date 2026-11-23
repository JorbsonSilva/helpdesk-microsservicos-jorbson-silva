FROM python:3.12-slim

RUN useradd --create-home --uid 10001 helpdesk
WORKDIR /app
COPY servicos/gateway/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/__init__.py app/config.py app/seguranca_http.py ./app/
COPY app/web ./web
COPY servicos/gateway/main.py ./main.py

USER helpdesk
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
