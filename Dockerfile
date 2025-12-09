FROM apache/airflow:2.9.1

USER root

# Install system-level dependencies (optional)
RUN apt-get update && apt-get install -y --no-install-recommends \
    && apt-get clean

# Switch to airflow user BEFORE pip install (Airflow requirement)
USER airflow

# Install awscli into airflow user’s local bin
RUN pip install --upgrade pip && \
    pip install awscli

# Switch back to root to make aws CLI available system-wide
USER root

# Symlink aws CLI into /usr/local/bin so it's available in PATH
RUN ln -s /home/airflow/.local/bin/aws /usr/local/bin/aws

# Switch back to airflow user
USER airflow

# Copy and install Python requirements (includes boto3)
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
