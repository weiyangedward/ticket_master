FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Playwright browsers are pre-installed in this base image
# but we still run install to ensure the version matches
RUN playwright install chromium

COPY . .

# Create data directory for SQLite persistence
RUN mkdir -p data

CMD ["python", "main.py", "run"]
