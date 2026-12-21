from app.tools.leads_tool import LeadsTool
from app.tools.deals_tool import DealsTool


class CRMSearchService:

    def __init__(self):
        self.leads_tool = LeadsTool()
        self.deals_tool = DealsTool()

    async def search(self, search: str, token: str):

        leads = await self.leads_tool.search(
            search,
            token
        )

        deals = await self.deals_tool.search(
            search,
            token
        )

        return {
            "search": search,
            "leads": leads,
            "deals": deals,
        }