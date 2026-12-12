FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

RUN useradd --create-home --uid 1000 app

COPY requirements.txt .
# requirements.txt is a hash-locked file; pip enforces the hashes automatically.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY . .
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
