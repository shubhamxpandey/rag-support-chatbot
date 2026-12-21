from app.services.crm_client import CRMClient


class TodoTool:

    def __init__(self):
        self.crm_client = CRMClient()

    async def search(
        self,
        search: str = "",
        token: str = "",
        status: str | None = None,
        scope: str | None = None,
        startDate: str | None = None,
        endDate: str | None = None,
    ):

        params = {
            "page": 1,
            "limit": 10,
        }

        if search:
            params["search"] = search

        if status:
            params["status"] = status

        if scope:
            params["scope"] = scope

        if startDate:
            params["startDate"] = startDate

        if endDate:
            params["endDate"] = endDate

        return await self.crm_client.get(
            "/api/v1/todos/get-todos",
            token,
            params=params,
        )