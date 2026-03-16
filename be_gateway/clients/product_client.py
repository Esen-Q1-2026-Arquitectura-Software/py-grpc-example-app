import grpc
from generated import product_pb2, product_pb2_grpc


class ProductClient:
    def __init__(self, host: str):
        self._channel = grpc.aio.insecure_channel(host)
        self._stub = product_pb2_grpc.ProductServiceStub(self._channel)

    async def get_product(self, product_id: int) -> dict:
        resp = await self._stub.GetProduct(product_pb2.ProductRequest(id=product_id))
        return _to_dict(resp)

    async def list_products(self) -> dict:
        resp = await self._stub.ListProducts(product_pb2.Empty())
        return {"products": [_to_dict(p) for p in resp.products]}

    async def create_product(self, name: str, price: float, stock: int) -> dict:
        resp = await self._stub.CreateProduct(
            product_pb2.CreateProductRequest(name=name, price=price, stock=stock)
        )
        return _to_dict(resp)

    async def bulk_create(self, items: list[tuple]) -> dict:
        async def request_iter():
            for name, price, stock in items:
                yield product_pb2.CreateProductRequest(
                    name=name, price=price, stock=stock
                )

        resp = await self._stub.BulkCreateProducts(request_iter())
        return {"created_count": resp.created_count, "errors": list(resp.errors)}

    async def close(self):
        await self._channel.close()


def _to_dict(p) -> dict:
    return {"id": p.id, "name": p.name, "price": round(p.price, 2), "stock": p.stock}
