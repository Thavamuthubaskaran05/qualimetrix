# Build context is the repo root (see docker-compose.yml) so we can pull in
# the generator's fault-plan module without duplicating it.
FROM python:3.12-slim

WORKDIR /app

COPY source-api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY source-api/ ./
COPY generator/faults.py ./faults.py

EXPOSE 8100

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8100"]
