import grpc
from generated import inventory_pb2, inventory_pb2_grpc


class InventoryClient:
    def __init__(self, host: str):
        self._channel = grpc.aio.insecure_channel(host)
        self._stub = inventory_pb2_grpc.InventoryServiceStub(self._channel)

    async def get_inventory(self, product_id: int) -> dict:
        resp = await self._stub.GetInventory(
            inventory_pb2.InventoryRequest(product_id=product_id)
        )
        return _to_dict(resp)

    async def update_stock(self, product_id: int, stock: int) -> dict:
        resp = await self._stub.UpdateStock(
            inventory_pb2.UpdateStockRequest(product_id=product_id, stock=stock)
        )
        return _to_dict(resp)

    async def list_inventory(self) -> dict:
        resp = await self._stub.ListInventory(inventory_pb2.Empty())
        return {"inventory": [_to_dict(i) for i in resp.inventory]}

    async def close(self):
        await self._channel.close()


def _to_dict(i) -> dict:
    return {
        "product_id": i.product_id,
        "product_name": i.product_name,
        "stock": i.stock,
        "reserved": i.reserved,
    }
