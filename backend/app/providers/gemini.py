from google import genai

from app.providers.base import BaseLLMProvider


class GeminiProvider(BaseLLMProvider):

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)

    async def chat(
        self,
        messages,
        tools=None,
    ):
        response = self.client.models.generate_content(
            model="gemini-3.5-flash",
            contents=messages,
        )

        return {
            "text": response.text,
        }