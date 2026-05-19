FROM python:3.9-slim

WORKDIR /app

# Install system dependencies for pyswisseph
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first and install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app.py .

# Copy templates folder (index.html is inside)
COPY templates/ templates/

# Set ephemeris path for persistent storage
ENV SE_EPHE_PATH=/data/ephe

# Create ephemeris directory
RUN mkdir -p /data/ephe

# Try to download ephemeris files, but don't fail if they can't be downloaded
# They will be downloaded at runtime if needed
RUN cd /data/ephe && \
    (wget -q -O seas_18.se1 https://www.astro.com/ftp/swisseph/ephe/seas_18.se1 2>/dev/null || echo "Will download at runtime") && \
    (wget -q -O semo_18.se1 https://www.astro.com/ftp/swisseph/ephe/semo_18.se1 2>/dev/null || echo "Will download at runtime") && \
    (wget -q -O sepl_18.se1 https://www.astro.com/ftp/swisseph/ephe/sepl_18.se1 2>/dev/null || echo "Will download at runtime") || true

# Expose the port Hugging Face expects
EXPOSE 7860

# Run with gunicorn
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:7860", "--timeout", "120"]
