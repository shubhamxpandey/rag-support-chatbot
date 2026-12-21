from app.services.crm_client import CRMClient


class DashboardTool:

    def __init__(self):
        self.crm_client = CRMClient()

    async def lead_metrics(self, token: str):
        return await self.crm_client.get(
            "/api/v1/dashboard/lead-metrics",
            token,
        )

    async def deal_metrics(self, token: str):
        return await self.crm_client.get(
            "/api/v1/dashboard/deal-metrics",
            token,
        )

    async def analytics(self, token: str):
        return await self.crm_client.get(
            "/api/v1/dashboard/analytics",
            token,
        )

    async def recent_leads(self, token: str):
        return await self.crm_client.get(
            "/api/v1/dashboard/recent-leads",
            token,
        )

    async def recent_activity(self, token: str):
        return await self.crm_client.get(
            "/api/v1/dashboard/recent-activity",
            token,
        )