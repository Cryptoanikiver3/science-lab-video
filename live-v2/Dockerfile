FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir Pillow==12.3.0
WORKDIR /app
COPY live.py cloud_check.py av_check.py kick_preflight.py public_test.py approved.mp3 ./
RUN useradd -m -u 10001 science
USER science
CMD ["python", "live.py", "--mode", "check"]
