from app.tools.dashboard_tool import DashboardTool


class DashboardSearchService:

    def __init__(self):
        self.dashboard_tool = DashboardTool()

    async def search(
        self,
        metric: str,
        token: str,
    ):
        if metric == "lead_metrics":
            return await self.dashboard_tool.lead_metrics(token)

        if metric == "deal_metrics":
            return await self.dashboard_tool.deal_metrics(token)

        if metric == "analytics":
            return await self.dashboard_tool.analytics(token)

        if metric == "recent_leads":
            return await self.dashboard_tool.recent_leads(token)

        if metric == "recent_activity":
            return await self.dashboard_tool.recent_activity(token)

        return {
            "error": "Unsupported dashboard metric"
        }