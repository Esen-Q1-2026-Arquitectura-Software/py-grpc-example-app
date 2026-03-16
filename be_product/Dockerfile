# Build context: repo root (so proto/ is accessible)
FROM python:3.12-slim

WORKDIR /app

COPY be_product/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Compile only the proto this service needs
COPY proto/ /proto/
RUN mkdir -p /app/generated && \
    python -m grpc_tools.protoc \
        -I/proto \
        --python_out=/app/generated \
        --grpc_python_out=/app/generated \
        /proto/product.proto && \
    sed -i 's/^import \(.*_pb2\) as/from . import \1 as/' /app/generated/*_pb2_grpc.py && \
    touch /app/generated/__init__.py

COPY be_product/ .

EXPOSE 50051
CMD ["python", "server.py"]
