# Recipe for the "shipping box" that holds the Books API.
# Build:  docker build -t books-api .
# Run:    docker run --rm -p 8000:8000 --env-file .env books-api

# 1. Start from a small ready-made Linux that already has Python 3.12.
FROM python:3.12-slim

# 2. Python settings: no .pyc clutter, and print logs immediately (not buffered).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 3. Install packages FIRST. This layer is cached, so changing your code later
#    does not re-download every package.
COPY requirements.txt .
RUN pip install -r requirements.txt

# 4. Copy only what the app needs at runtime (see .dockerignore for what stays out).
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY scripts ./scripts
COPY data ./data

# 5. Do not run as root. If someone breaks into the app, they get a powerless user.
RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# 6. Docker asks this every 30s; /health is the liveness check we built.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

# 7. Start the server. 0.0.0.0 = listen to the outside of the box, not just inside it.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
