FROM python:3.12-slim

WORKDIR /app

# Create non-root user (UID 1000) required by Hugging Face Spaces
RUN useradd -m -u 1000 user

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY --chown=user:user backend ./backend
COPY --chown=user:user frontend ./frontend

USER user
WORKDIR /app/backend

ENV PORT=7860
EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
