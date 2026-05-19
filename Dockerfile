FROM python:3.9-slim

WORKDIR /app

# Install system dependencies for pyswisseph compilation
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app.py .
COPY templates/ templates/

# DO NOT set SE_EPHE_PATH – this forces built-in ephemeris
# Remove any environment variable that points to external files

# Expose port for Hugging Face
EXPOSE 7860

# Run with gunicorn
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:7860", "--timeout", "120"]
