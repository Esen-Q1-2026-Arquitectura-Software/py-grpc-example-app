"""
InventoryService — gRPC server on :50053
Patterns: Unary (GetInventory, UpdateStock, ListInventory)
DB tables touched: inventory, analytics_events
"""

import json
import os
import time
from concurrent import futures

import grpc
from generated import inventory_pb2, inventory_pb2_grpc
from sqlalchemy import BigInteger, Column, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL", "mysql+pymysql://ecom:ecom@mysql:3306/ecommerce"
)


# ── ORM models ────────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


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
            print(f"[inventory] DB not ready ({attempt + 1}/30): {exc}")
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
class InventoryServicer(inventory_pb2_grpc.InventoryServiceServicer):

    # 1. Unary — check stock for one product
    def GetInventory(self, request, context):
        with SessionLocal() as s:
            inv = s.query(Inventory).filter_by(product_id=request.product_id).first()
            if not inv:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(
                    f"Inventory for product {request.product_id} not found"
                )
                return inventory_pb2.InventoryResponse()
            return inventory_pb2.InventoryResponse(
                product_id=inv.product_id,
                product_name=inv.product_name,
                stock=inv.stock,
                reserved=inv.reserved,
            )

    # 1. Unary — set stock for one product
    def UpdateStock(self, request, context):
        with SessionLocal() as s:
            inv = s.query(Inventory).filter_by(product_id=request.product_id).first()
            if not inv:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(
                    f"Inventory for product {request.product_id} not found"
                )
                return inventory_pb2.InventoryResponse()

            old_stock = inv.stock
            inv.stock = request.stock

            _log_event(
                s,
                "stock_updated",
                {
                    "product_id": request.product_id,
                    "old_stock": old_stock,
                    "new_stock": request.stock,
                },
            )
            if request.stock < 10:
                _log_event(
                    s,
                    "stock_low",
                    {
                        "product_id": request.product_id,
                        "stock": request.stock,
                    },
                )
            s.commit()

            return inventory_pb2.InventoryResponse(
                product_id=inv.product_id,
                product_name=inv.product_name,
                stock=inv.stock,
                reserved=inv.reserved,
            )

    # 1. Unary — list all inventory entries
    def ListInventory(self, request, context):
        with SessionLocal() as s:
            rows = s.query(Inventory).all()
            return inventory_pb2.InventoryList(
                inventory=[
                    inventory_pb2.InventoryResponse(
                        product_id=i.product_id,
                        product_name=i.product_name,
                        stock=i.stock,
                        reserved=i.reserved,
                    )
                    for i in rows
                ]
            )


# ── Entry point ───────────────────────────────────────────────────────────────
def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    inventory_pb2_grpc.add_InventoryServiceServicer_to_server(
        InventoryServicer(), server
    )
    server.add_insecure_port("[::]:50053")
    server.start()
    print("InventoryService listening on :50053")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
