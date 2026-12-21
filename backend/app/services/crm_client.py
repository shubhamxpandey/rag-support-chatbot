import httpx

from app.core.config import CRM_BACKEND_URL


class CRMClient:

    async def get(
        self,
        endpoint: str,
        token: str,
        params: dict | None = None,
    ):
        url = f"{CRM_BACKEND_URL}{endpoint}"

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

        async with httpx.AsyncClient() as client:
            response = await client.get(
                url,
                headers=headers,
                params=params,
                timeout=30.0,
            )

        return {
            "status_code": response.status_code,
            "data": response.json(),
        }