from app.services.crm_client import CRMClient


class PermissionService:

    def __init__(self):
        self.crm_client = CRMClient()

    async def get_my_permissions(self, token: str):
        return await self.crm_client.get(
            "/api/v1/role-permissions/me",
            token,
        )