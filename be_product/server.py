"""
ProductService — gRPC server on :50051
Patterns: Unary (GetProduct, ListProducts, CreateProduct) + Client Streaming (BulkCreateProducts)
DB tables touched: products, inventory, analytics_events
"""

import json
import os
import time
from concurrent import futures

import grpc
from generated import product_pb2, product_pb2_grpc
from sqlalchemy import (
    BigInteger,
    Column,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL", "mysql+pymysql://ecom:ecom@mysql:3306/ecommerce"
)


# ── ORM models ────────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    price = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False, default=0)


class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, nullable=False, unique=True)
    product_name = Column(String(255), nullable=False)
    stock = Column(Integer, nullable=False, default=0)
    reserved = Column(Integer, nullable=False, default=0)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(100), nullable=False)
    payload = Column(Text, nullable=False)
    timestamp = Column(BigInteger, nullable=False)


# ── DB bootstrap ──────────────────────────────────────────────────────────────
def _wait_for_db(url: str):
    for attempt in range(30):
        try:
            eng = create_engine(url)
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            return eng
        except Exception as exc:
            print(f"[product] DB not ready ({attempt + 1}/30): {exc}")
            time.sleep(2)
    raise RuntimeError("Could not connect to database")


engine = _wait_for_db(DATABASE_URL)
Base.metadata.create_all(engine)  # idempotent: IF NOT EXISTS
SessionLocal = sessionmaker(bind=engine)


# ── Analytics helper ──────────────────────────────────────────────────────────
def _log_event(session, event_type: str, payload: dict) -> None:
    session.add(
        AnalyticsEvent(
            event_type=event_type,
            payload=json.dumps(payload),
            timestamp=int(time.time() * 1000),
        )
    )


# ── Servicer ──────────────────────────────────────────────────────────────────
class ProductServicer(product_pb2_grpc.ProductServiceServicer):

    # 1. Unary — get one product
    def GetProduct(self, request, context):
        with SessionLocal() as s:
            p = s.get(Product, request.id)
            if not p:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(f"Product {request.id} not found")
                return product_pb2.ProductResponse()
            return product_pb2.ProductResponse(
                id=p.id, name=p.name, price=p.price, stock=p.stock
            )

    # 1. Unary — list all products
    def ListProducts(self, request, context):
        with SessionLocal() as s:
            rows = s.query(Product).all()
            return product_pb2.ProductList(
                products=[
                    product_pb2.ProductResponse(
                        id=p.id, name=p.name, price=p.price, stock=p.stock
                    )
                    for p in rows
                ]
            )

    # 1. Unary — create one product
    def CreateProduct(self, request, context):
        with SessionLocal() as s:
            p = Product(name=request.name, price=request.price, stock=request.stock)
            s.add(p)
            s.flush()  # get auto-generated id
            pid = p.id
            s.add(
                Inventory(
                    product_id=pid,
                    product_name=p.name,
                    stock=p.stock,
                    reserved=0,
                )
            )
            _log_event(
                s,
                "new_product",
                {
                    "id": pid,
                    "name": p.name,
                    "price": round(p.price, 2),
                },
            )
            s.commit()
        return product_pb2.ProductResponse(
            id=pid,
            name=request.name,
            price=request.price,
            stock=request.stock,
        )

    # 3. Client Streaming — bulk insert (one connection, N messages → one reply)
    def BulkCreateProducts(self, request_iterator, context):
        created, errors = 0, []
        with SessionLocal() as s:
            for req in request_iterator:
                try:
                    p = Product(name=req.name, price=req.price, stock=req.stock)
                    s.add(p)
                    s.flush()
                    s.add(
                        Inventory(
                            product_id=p.id,
                            product_name=p.name,
                            stock=p.stock,
                            reserved=0,
                        )
                    )
                    created += 1
                except Exception as exc:
                    errors.append(str(exc))
            if created:
                _log_event(s, "bulk_create", {"created_count": created})
            s.commit()
        return product_pb2.BulkResult(created_count=created, errors=errors)


# ── Entry point ───────────────────────────────────────────────────────────────
def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    product_pb2_grpc.add_ProductServiceServicer_to_server(ProductServicer(), server)
    server.add_insecure_port("[::]:50051")
    server.start()
    print("ProductService listening on :50051")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
