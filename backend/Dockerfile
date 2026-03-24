FROM --platform=linux/amd64 python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app

# Install Python dependencies (all packages have pre-built wheels for linux/amd64)
COPY pyproject.toml .
RUN pip install --no-cache-dir -e "."

COPY . .

# Create data directories
RUN mkdir -p /app/data/market /app/data/results /app/data/snapshots

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
