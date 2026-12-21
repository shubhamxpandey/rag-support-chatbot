from app.services.crm_client import CRMClient


class LeadsTool:

    def __init__(self):
        self.crm_client = CRMClient()

    async def search(self, search: str, token: str):
        return await self.crm_client.get(
            "/api/v1/leads/get-leads",
            token,
            params={
                "page": 1,
                "limit": 10,
                "search": search,
            },
        )