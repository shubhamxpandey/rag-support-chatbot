from app.tools.todo_tool import TodoTool


class TodoSearchService:

    def __init__(self):
        self.todo_tool = TodoTool()

    async def search(
        self,
        search: str = "",
        token: str = "",
        status: str | None = None,
        scope: str | None = None,
        startDate: str | None = None,
        endDate: str | None = None,
    ):
        return await self.todo_tool.search(
            search=search,
            token=token,
            status=status,
            scope=scope,
            startDate=startDate,
            endDate=endDate,
        )