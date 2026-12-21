from app.tools.meetings_tool import MeetingsTool


class MeetingSearchService:

    def __init__(self):
        self.meetings_tool = MeetingsTool()

    async def search(self, search: str, token: str):

        return await self.meetings_tool.search(
            token=token,
            search=search,
        )