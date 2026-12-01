# Build only on the licensed server; never publish this image.
FROM cena-pro-editor:0.7.0-local
USER root
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*
RUN npm install -g gsap@3.14.2 \
    && install -o node -g node -m 0644 "$(npm root -g)/gsap/dist/gsap.min.js" /home/node/.claude/skills/editor-video/modelo-projeto/assets/gsap.min.js
USER node
# Download the small public speech model during image construction, not from an editing job.
RUN /home/node/.claude/skills/editor-video/.venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('tiny',device='cpu',compute_type='int8',cpu_threads=2)"
ENV HF_HUB_OFFLINE=1 UV_OFFLINE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
WORKDIR /work
