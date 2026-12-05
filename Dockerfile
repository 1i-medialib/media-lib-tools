FROM python:3.12-slim

# Prevent Python from writing .pyc files and buffer stdout/stderr
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

WORKDIR /app

# Install system build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy only required application code into container
COPY entrypoint.sh /app/entrypoint.sh
COPY api /app/api
COPY music /app/music
COPY utilities /app/utilities
COPY import-filesystem.py clean-medialib.py /app/
RUN chmod +x /app/entrypoint.sh

# Expose REST API port
EXPOSE 8000

# Set entrypoint to wait for DB connection before starting server
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-config", "/app/api/log_config.json"]
