import json
import os
import time
from contextlib import asynccontextmanager

import grpc
import httpx
from clients.analytics_client import AnalyticsClient
from clients.inventory_client import InventoryClient
from clients.order_client import OrderClient
from clients.product_client import ProductClient
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

# ── Service hosts (override via env in Docker) ────────────────────────────────
PRODUCT_HOST = os.getenv("PRODUCT_HOST", "be_product:50051")
ORDER_HOST = os.getenv("ORDER_HOST", "be_order:50052")
INVENTORY_HOST = os.getenv("INVENTORY_HOST", "be_inventory:50053")
ANALYTICS_HOST = os.getenv("ANALYTICS_HOST", "be_analytics:50054")

# ── Lifespan: open/close gRPC channels once ───────────────────────────────────
_clients: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _clients["product"] = ProductClient(PRODUCT_HOST)
    _clients["order"] = OrderClient(ORDER_HOST)
    _clients["inventory"] = InventoryClient(INVENTORY_HOST)
    _clients["analytics"] = AnalyticsClient(ANALYTICS_HOST)
    yield
    for c in _clients.values():
        await c.close()


app = FastAPI(title="gRPC E-Commerce Gateway", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Client accessors ──────────────────────────────────────────────────────────
def _product() -> ProductClient:
    return _clients["product"]


def _order() -> OrderClient:
    return _clients["order"]


def _inventory() -> InventoryClient:
    return _clients["inventory"]


def _analytics() -> AnalyticsClient:
    return _clients["analytics"]


# ── Request bodies ─────────────────────────────────────────────────────────────
class CreateProductBody(BaseModel):
    name: str
    price: float
    stock: int


class BulkCreateBody(BaseModel):
    products: list[CreateProductBody]


class PlaceOrderBody(BaseModel):
    product_id: int
    quantity: int


class UpdateStockBody(BaseModel):
    stock: int


# ── Error helper ──────────────────────────────────────────────────────────────
def _grpc_error(e: grpc.RpcError) -> HTTPException:
    code = e.code()
    if code == grpc.StatusCode.NOT_FOUND:
        return HTTPException(status_code=404, detail=e.details())
    if code == grpc.StatusCode.INVALID_ARGUMENT:
        return HTTPException(status_code=400, detail=e.details())
    return HTTPException(status_code=502, detail=f"gRPC error: {e.details()}")


# ── Products ──────────────────────────────────────────────────────────────────
@app.get("/products")
async def list_products():
    try:
        return await _product().list_products()
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.get("/products/{product_id}")
async def get_product(product_id: int):
    try:
        return await _product().get_product(product_id)
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.post("/products", status_code=201)
async def create_product(body: CreateProductBody):
    try:
        return await _product().create_product(body.name, body.price, body.stock)
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.post("/products/bulk", status_code=201)
async def bulk_create_products(body: BulkCreateBody):
    try:
        items = [(p.name, p.price, p.stock) for p in body.products]
        return await _product().bulk_create(items)
    except grpc.RpcError as e:
        raise _grpc_error(e)


# ── Orders ────────────────────────────────────────────────────────────────────
@app.get("/orders")
async def list_orders():
    try:
        return await _order().list_orders()
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.get("/orders/{order_id}")
async def get_order(order_id: int):
    try:
        return await _order().get_order(order_id)
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.post("/orders", status_code=201)
async def place_order(body: PlaceOrderBody):
    try:
        return await _order().place_order(body.product_id, body.quantity)
    except grpc.RpcError as e:
        raise _grpc_error(e)


# ── Inventory ─────────────────────────────────────────────────────────────────
@app.get("/inventory")
async def list_inventory():
    try:
        return await _inventory().list_inventory()
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.get("/inventory/{product_id}")
async def get_inventory(product_id: int):
    try:
        return await _inventory().get_inventory(product_id)
    except grpc.RpcError as e:
        raise _grpc_error(e)


@app.put("/inventory/{product_id}")
async def update_stock(product_id: int, body: UpdateStockBody):
    try:
        return await _inventory().update_stock(product_id, body.stock)
    except grpc.RpcError as e:
        raise _grpc_error(e)


# ── Live Dashboard — SSE bridging gRPC server stream ─────────────────────────
@app.get("/stream/dashboard")
async def stream_dashboard():
    async def event_generator():
        try:
            async for event in _analytics().watch_dashboard(filter="all"):
                yield {
                    "data": json.dumps(
                        {
                            "event_type": event.event_type,
                            "payload": event.payload,
                            "timestamp": event.timestamp,
                        }
                    )
                }
        except grpc.RpcError:
            # Stream ended or service unavailable — SSE client will reconnect
            return

    return EventSourceResponse(event_generator())


# ── Benchmark — REST (httpx → self) vs gRPC (direct) ─────────────────────────
@app.get("/benchmark")
async def benchmark(n: int = 20):
    """Runs N calls via gRPC and N calls via REST, returns avg latency for each."""
    # gRPC: direct call to product service
    grpc_times: list[float] = []
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            await _product().get_product(1)
        except grpc.RpcError:
            pass
        grpc_times.append((time.perf_counter() - t0) * 1000)

    # REST: httpx call through this gateway's own HTTP stack
    rest_times: list[float] = []
    async with httpx.AsyncClient() as client:
        for _ in range(n):
            t0 = time.perf_counter()
            try:
                await client.get("http://localhost:8000/products/1")
            except httpx.HTTPError:
                pass
            rest_times.append((time.perf_counter() - t0) * 1000)

    return {
        "n": n,
        "grpc_avg_ms": round(sum(grpc_times) / len(grpc_times), 3),
        "rest_avg_ms": round(sum(rest_times) / len(rest_times), 3),
    }
