# Build context is the repo root so both proto/ and be_gateway/ are available.
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first (cached layer)
COPY be_gateway/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Compile .proto files into Python stubs
COPY proto/ /proto/
RUN mkdir -p /app/generated && \
    python -m grpc_tools.protoc \
        -I/proto \
        --python_out=/app/generated \
        --grpc_python_out=/app/generated \
        /proto/product.proto \
        /proto/order.proto \
        /proto/inventory.proto \
        /proto/analytics.proto && \
    # Fix absolute imports → relative so stubs work as a package
    sed -i 's/^import \(.*_pb2\) as/from . import \1 as/' /app/generated/*_pb2_grpc.py && \
    touch /app/generated/__init__.py

# Copy gateway source
COPY be_gateway/ .

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
