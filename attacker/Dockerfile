# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir pyyaml==6.0.2

COPY attack.py .

CMD ["python3", "-u", "attack.py"]
