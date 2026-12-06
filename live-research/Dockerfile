FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir Pillow==11.3.0
WORKDIR /app
COPY live_research.py .
RUN useradd -m -u 10001 science
USER science
CMD ["python", "live_research.py", "--mode", "offline", "--seconds", "12"]
