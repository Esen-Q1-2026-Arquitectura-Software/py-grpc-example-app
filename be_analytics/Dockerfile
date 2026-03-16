# Build context: repo root (so proto/ is accessible)
FROM python:3.12-slim

WORKDIR /app

COPY be_analytics/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY proto/ /proto/
RUN mkdir -p /app/generated && \
    python -m grpc_tools.protoc \
        -I/proto \
        --python_out=/app/generated \
        --grpc_python_out=/app/generated \
        /proto/analytics.proto && \
    sed -i 's/^import \(.*_pb2\) as/from . import \1 as/' /app/generated/*_pb2_grpc.py && \
    touch /app/generated/__init__.py

COPY be_analytics/ .

EXPOSE 50054
CMD ["python", "server.py"]
