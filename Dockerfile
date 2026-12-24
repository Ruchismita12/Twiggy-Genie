FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY scripts scripts
RUN python scripts/download_dataset.py
ENV INTERNAL_MCP_URL=http://127.0.0.1:8000/mcp
EXPOSE 8000
CMD ["sh","-c","export INTERNAL_MCP_URL=http://127.0.0.1:${PORT:-8000}/mcp && exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
