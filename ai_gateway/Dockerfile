FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AI_DATA_DIR=/data \
    AI_LISTEN_HOST=127.0.0.1 \
    AI_LISTEN_PORT=18190

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY app /app/app
COPY SOUL.md /app/SOUL.md

RUN useradd -u 10001 -m -d /home/hexai hexai \
    && mkdir -p /data \
    && chown -R hexai:hexai /data /app

USER hexai
EXPOSE 18190
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18190", "--no-access-log"]
