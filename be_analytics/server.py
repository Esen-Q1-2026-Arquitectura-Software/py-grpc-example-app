"""
AnalyticsService — gRPC server on :50054
Patterns:
  2. Server Streaming  — WatchDashboard (polls analytics_events, yields new rows forever)
  4. Bidirectional     — TrackOrders    (echoes order events as status updates)
DB tables touched: analytics_events (read + heartbeat write)
"""

import json
import os
import threading
import time
from concurrent import futures

import grpc
from generated import analytics_pb2, analytics_pb2_grpc
from sqlalchemy import BigInteger, Column, Integer, String, Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL", "mysql+pymysql://ecom:ecom@mysql:3306/ecommerce"
)


# ── ORM models ────────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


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
            print(f"[analytics] DB not ready ({attempt + 1}/30): {exc}")
            time.sleep(2)
    raise RuntimeError("Could not connect to database")


engine = _wait_for_db(DATABASE_URL)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)


# ── Heartbeat background thread ───────────────────────────────────────────────
# Generates a "heartbeat" event every 5 s so the live dashboard always has data.
def _heartbeat_loop() -> None:
    while True:
        try:
            with SessionLocal() as s:
                s.add(
                    AnalyticsEvent(
                        event_type="heartbeat",
                        payload=json.dumps({"status": "system_ok"}),
                        timestamp=int(time.time() * 1000),
                    )
                )
                s.commit()
        except Exception as exc:
            print(f"[analytics] heartbeat error: {exc}")
        time.sleep(5)


threading.Thread(target=_heartbeat_loop, daemon=True).start()


# ── Servicer ──────────────────────────────────────────────────────────────────
# Predefined order lifecycle for the bidirectional demo
_ORDER_LIFECYCLE = [
    ("processing", 0.25),
    ("payment_confirmed", 0.50),
    ("shipped", 0.75),
    ("delivered", 1.00),
]


class AnalyticsServicer(analytics_pb2_grpc.AnalyticsServiceServicer):

    # 2. Server Streaming — poll DB, yield new events as they arrive
    def WatchDashboard(self, request, context):
        last_id = 0
        while context.is_active():
            try:
                with SessionLocal() as s:
                    events = (
                        s.query(AnalyticsEvent)
                        .filter(AnalyticsEvent.id > last_id)
                        .order_by(AnalyticsEvent.id)
                        .all()
                    )
                    for ev in events:
                        last_id = ev.id
                        yield analytics_pb2.DashboardEvent(
                            event_type=ev.event_type,
                            payload=ev.payload,
                            timestamp=ev.timestamp,
                        )
            except Exception as exc:
                print(f"[analytics] WatchDashboard error: {exc}")
            time.sleep(1)

    # 4. Bidirectional Streaming — for each inbound OrderEvent, stream back
    #    a series of OrderStatus updates simulating the order lifecycle.
    def TrackOrders(self, request_iterator, context):
        for event in request_iterator:
            for status, progress in _ORDER_LIFECYCLE:
                yield analytics_pb2.OrderStatus(
                    order_id=event.order_id,
                    status=status,
                    progress=progress,
                )
                time.sleep(0.2)  # brief pause between status steps


# ── Entry point ───────────────────────────────────────────────────────────────
def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    analytics_pb2_grpc.add_AnalyticsServiceServicer_to_server(
        AnalyticsServicer(), server
    )
    server.add_insecure_port("[::]:50054")
    server.start()
    print("AnalyticsService listening on :50054")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
