FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user (compatible with Hugging Face Spaces UID 1000)
RUN useradd -m -u 1000 user

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Allow non-root user to cache TrustMark weights inside site-packages
RUN mkdir -p /usr/local/lib/python3.11/site-packages/trustmark/models \
    && chown -R user:user /usr/local/lib/python3.11/site-packages/trustmark/models /app

COPY --chown=user:user . .

USER user
ENV HOME=/home/user \
    TORCH_HOME=/home/user/.cache/torch \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1 \
    PORT=8000

EXPOSE 8000 7860

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
