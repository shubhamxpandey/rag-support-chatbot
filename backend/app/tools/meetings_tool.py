from app.services.crm_client import CRMClient


class MeetingsTool:

    def __init__(self):
        self.crm_client = CRMClient()

    async def search(
        self,
        token: str,
        search: str = "",
        status: str | None = None,
        meeting_type: str | None = None,
        lead_id: int | None = None,
        deal_id: int | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        page: int = 1,
        limit: int = 10,
    ):
        params = {
            "page": page,
            "limit": limit,
        }

        if search:
            params["search"] = search

        if status:
            params["status"] = status

        if meeting_type:
            params["meetingType"] = meeting_type

        if lead_id:
            params["lead_id"] = lead_id

        if deal_id:
            params["deal_id"] = deal_id

        if start_date:
            params["startDate"] = start_date

        if end_date:
            params["endDate"] = end_date

        return await self.crm_client.get(
            "/api/v1/meetings/get-meetings",
            token,
            params=params,
        )