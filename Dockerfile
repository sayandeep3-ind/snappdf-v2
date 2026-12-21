FROM python:3.12-slim

# System libraries needed by OpenCV and PyMuPDF on Linux
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (cached across rebuilds)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend and frontend preserving exact folder layout
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# Run FastAPI from /app/backend on Cloud Run's dynamic $PORT
WORKDIR /app/backend
ENV PYTHONUNBUFFERED=1

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]