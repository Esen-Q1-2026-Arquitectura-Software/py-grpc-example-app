import grpc
from generated import order_pb2, order_pb2_grpc


class OrderClient:
    def __init__(self, host: str):
        self._channel = grpc.aio.insecure_channel(host)
        self._stub = order_pb2_grpc.OrderServiceStub(self._channel)

    async def place_order(self, product_id: int, quantity: int) -> dict:
        resp = await self._stub.PlaceOrder(
            order_pb2.PlaceOrderRequest(product_id=product_id, quantity=quantity)
        )
        return _to_dict(resp)

    async def get_order(self, order_id: int) -> dict:
        resp = await self._stub.GetOrder(order_pb2.OrderRequest(id=order_id))
        return _to_dict(resp)

    async def list_orders(self) -> dict:
        resp = await self._stub.ListOrders(order_pb2.Empty())
        return {"orders": [_to_dict(o) for o in resp.orders]}

    async def close(self):
        await self._channel.close()


def _to_dict(o) -> dict:
    return {
        "id": o.id,
        "product_id": o.product_id,
        "quantity": o.quantity,
        "total": round(o.total, 2),
        "status": o.status,
    }
