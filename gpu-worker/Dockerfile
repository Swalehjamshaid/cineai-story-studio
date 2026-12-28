FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/workspace/hf-cache
WORKDIR /workspace
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg git ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt
COPY main.py .
RUN mkdir -p /workspace/outputs /workspace/hf-cache
EXPOSE 8000
CMD ["uvicorn", "main:APP", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
