from typing import AsyncIterator

import grpc
from generated import analytics_pb2, analytics_pb2_grpc


class AnalyticsClient:
    def __init__(self, host: str):
        self._channel = grpc.aio.insecure_channel(host)
        self._stub = analytics_pb2_grpc.AnalyticsServiceStub(self._channel)

    async def watch_dashboard(self, filter: str = "all") -> AsyncIterator:
        request = analytics_pb2.DashboardRequest(filter=filter)
        async for event in self._stub.WatchDashboard(request):
            yield event

    async def close(self):
        await self._channel.close()
