# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /app

# Install dependencies.
COPY orchestrator/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Generate Python gRPC stubs from the shared proto schema.
COPY proto /proto
RUN python3 -m grpc_tools.protoc \
      -I /proto \
      --python_out=. \
      --grpc_python_out=. \
      /proto/telemetry.proto

# Copy application source.
COPY orchestrator/main.py .

EXPOSE 50051 8080

CMD ["python3", "-u", "main.py"]
