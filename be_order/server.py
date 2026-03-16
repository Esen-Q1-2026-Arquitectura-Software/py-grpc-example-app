"""
OrderService — gRPC server on :50052
Patterns: Unary (PlaceOrder, GetOrder, ListOrders)
DB tables touched: orders, products (read price), inventory (reserved++), analytics_events
"""

import json
import os
import time
from concurrent import futures

import grpc
from generated import order_pb2, order_pb2_grpc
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
    id = Column(Integer, primary_key=True)
    name = Column(String(255))
    price = Column(Float)
    stock = Column(Integer)


class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, nullable=False)
    quantity = Column(Integer, nullable=False)
    total = Column(Float, nullable=False)
    status = Column(String(50), nullable=False, default="pending")


class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, nullable=False, unique=True)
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
            print(f"[order] DB not ready ({attempt + 1}/30): {exc}")
            time.sleep(2)
    raise RuntimeError("Could not connect to database")


engine = _wait_for_db(DATABASE_URL)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)


def _log_event(session, event_type: str, payload: dict) -> None:
    session.add(
        AnalyticsEvent(
            event_type=event_type,
            payload=json.dumps(payload),
            timestamp=int(time.time() * 1000),
        )
    )


# ── Servicer ──────────────────────────────────────────────────────────────────
class OrderServicer(order_pb2_grpc.OrderServiceServicer):

    # 1. Unary — place a new order
    def PlaceOrder(self, request, context):
        with SessionLocal() as s:
            product = s.get(Product, request.product_id)
            if not product:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(f"Product {request.product_id} not found")
                return order_pb2.OrderResponse()

            total = round(product.price * request.quantity, 2)
            order = Order(
                product_id=request.product_id,
                quantity=request.quantity,
                total=total,
                status="pending",
            )
            s.add(order)
            s.flush()
            oid = order.id

            # Increment inventory.reserved to reflect pending order
            inv = s.query(Inventory).filter_by(product_id=request.product_id).first()
            if inv:
                inv.reserved += request.quantity

            _log_event(
                s,
                "order_placed",
                {
                    "id": oid,
                    "product_id": request.product_id,
                    "quantity": request.quantity,
                    "total": total,
                },
            )
            s.commit()

        return order_pb2.OrderResponse(
            id=oid,
            product_id=request.product_id,
            quantity=request.quantity,
            total=total,
            status="pending",
        )

    # 1. Unary — get one order
    def GetOrder(self, request, context):
        with SessionLocal() as s:
            o = s.get(Order, request.id)
            if not o:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(f"Order {request.id} not found")
                return order_pb2.OrderResponse()
            return order_pb2.OrderResponse(
                id=o.id,
                product_id=o.product_id,
                quantity=o.quantity,
                total=o.total,
                status=o.status,
            )

    # 1. Unary — list all orders
    def ListOrders(self, request, context):
        with SessionLocal() as s:
            rows = s.query(Order).all()
            return order_pb2.OrderList(
                orders=[
                    order_pb2.OrderResponse(
                        id=o.id,
                        product_id=o.product_id,
                        quantity=o.quantity,
                        total=o.total,
                        status=o.status,
                    )
                    for o in rows
                ]
            )


# ── Entry point ───────────────────────────────────────────────────────────────
def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    order_pb2_grpc.add_OrderServiceServicer_to_server(OrderServicer(), server)
    server.add_insecure_port("[::]:50052")
    server.start()
    print("OrderService listening on :50052")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
