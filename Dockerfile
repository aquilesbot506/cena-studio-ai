FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core fontconfig ca-certificates && (apt-get install -y --no-install-recommends fonts-inter || true) && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m studio
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY templates ./templates
COPY static ./static
RUN mkdir -p /data && chown studio:studio /data
USER studio
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
EXPOSE 8080
CMD ["gunicorn","--workers","1","--threads","4","--timeout","1800","--bind","0.0.0.0:8080","app:app"]
