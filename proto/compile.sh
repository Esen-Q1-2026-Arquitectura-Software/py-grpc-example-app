#!/usr/bin/env bash
# Compiles all .proto files into Python gRPC stubs.
# Run from the repo root:  bash proto/compile.sh
#
# Output (*_pb2.py + *_pb2_grpc.py) is written to proto/generated/
# Each service/gateway Dockerfile copies what it needs from there.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
OUT_DIR="$SCRIPT_DIR/generated"

mkdir -p "$OUT_DIR"

python -m grpc_tools.protoc \
  -I"$SCRIPT_DIR" \
  --python_out="$OUT_DIR" \
  --grpc_python_out="$OUT_DIR" \
  "$SCRIPT_DIR/product.proto" \
  "$SCRIPT_DIR/order.proto" \
  "$SCRIPT_DIR/inventory.proto" \
  "$SCRIPT_DIR/analytics.proto"

# grpc_tools generates relative imports; fix them to be package-relative
# so the stubs work when copied into any service directory.
for f in "$OUT_DIR"/*_pb2_grpc.py; do
  sed -i 's/^import \(.*_pb2\) as/from . import \1 as/' "$f" 2>/dev/null || \
  sed -i '' 's/^import \(.*_pb2\) as/from . import \1 as/' "$f"
done

touch "$OUT_DIR/__init__.py"

echo "✓ Protos compiled → $OUT_DIR"
