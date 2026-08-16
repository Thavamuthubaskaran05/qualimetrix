FROM python:3.12-slim

WORKDIR /app
COPY generator/ ./

ENTRYPOINT ["python", "generate.py"]
CMD ["--seed", "42", "--out", "/data"]
