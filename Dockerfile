# Dockerfile
FROM python:3.11-slim

# Install system dependencies required for psycopg2 compilation if needed
RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies securely
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code and config
COPY src/ src/
COPY .env .

# Expose backend port
EXPOSE 8001

# Start the uvicorn server via the modular entrypoint
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8001"]
