from app.services.crm_client import CRMClient


class DealsTool:

    def __init__(self):
        self.crm_client = CRMClient()

    async def search(self, search: str, token: str):
        return await self.crm_client.get(
            "/api/v1/deals/get-deals",
            token,
            params={
                "page": 1,
                "limit": 10,
                "search": search,
            },
        )