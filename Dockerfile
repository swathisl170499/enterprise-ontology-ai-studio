FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STUDIO_DB=/data/studio.sqlite
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home studio && mkdir /data && chown studio /data
COPY studio ./studio
COPY web ./web
USER studio
EXPOSE 8000
CMD ["uvicorn","studio.api:app","--host","0.0.0.0","--port","8000"]
