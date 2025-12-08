FROM apache/airflow:2.9.1

USER root

# Install system-level dependencies (optional)
RUN apt-get update && apt-get install -y --no-install-recommends \
    && apt-get clean

USER airflow

# Copy requirements.txt
COPY requirements.txt /requirements.txt

# Install Python dependencies
RUN pip install --no-cache-dir -r /requirements.txt
