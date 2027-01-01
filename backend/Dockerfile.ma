FROM python:3.12.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/workspace
WORKDIR /workspace/backend
COPY requirements.txt requirements-vector.txt ./
RUN pip install --no-cache-dir -r requirements-vector.txt
COPY app ./app
RUN mkdir -p /data/audit && chown 10001 /data/audit
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
