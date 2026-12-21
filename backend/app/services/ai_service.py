from app.core.config import GEMINI_API_KEY
from app.providers.gemini import GeminiProvider
from app.services.intent_service import IntentService
from app.services.crm_search_service import CRMSearchService
from app.services.meeting_search_service import MeetingSearchService
from app.services.todo_search_service import TodoSearchService
from app.services.dashboard_search_service import DashboardSearchService


class AIService:

    def __init__(self):
        self.provider = GeminiProvider(GEMINI_API_KEY)
        self.intent_service = IntentService()
        self.crm_search_service = CRMSearchService()
        self.meeting_search_service = MeetingSearchService()
        self.todo_search_service = TodoSearchService()
        self.dashboard_search_service = DashboardSearchService()

    async def chat(self, message: str, token: str):

        # Step 1: Detect intent
        intent_data = await self.intent_service.detect(message)

        intent = intent_data.get("intent")

        # --------------------------
        # General Questions
        # --------------------------
        if intent == "general":

            messages = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": message
                        }
                    ]
                }
            ]

            return await self.provider.chat(messages)

        # --------------------------
        # CRM Search - Leads + Deals
        # --------------------------
        if intent == "crm_search":

            search = intent_data.get("search") or ""

            crm_data = await self.crm_search_service.search(
                search,
                token
            )

            prompt = f"""
You are an AI assistant for EchtTech CRM.

The user asked:

{message}

CRM search result:

{crm_data}

Instructions:

- Answer only using the CRM data.
- If no record exists, say no matching record was found.
- If multiple records exist, summarize them.
- Do not invent any information.
- Respond in a professional and concise manner.
"""

            messages = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]

            return await self.provider.chat(messages)

        # --------------------------
        # Meeting Search
        # --------------------------
        if intent == "meeting_search":

            search = intent_data.get("search") or ""

            meeting_data = await self.meeting_search_service.search(
                search,
                token
            )

            prompt = f"""
You are an AI assistant for EchtTech CRM.

The user asked:

{message}

Meeting search result:

{meeting_data}

Instructions:

- Answer only using the meeting data provided.
- If no meetings are found, clearly say that no matching meetings were found.
- If multiple meetings exist, summarize the relevant meetings.
- Include useful information such as meeting title, date, time,
  participants, location, status, lead, or deal when available.
- Do not invent any information.
- Respond in a professional and concise manner.
"""

            messages = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]

            return await self.provider.chat(messages)

        # --------------------------
        # To-Do Search
        # --------------------------
        if intent == "todo_search":

            search = intent_data.get("search") or ""
            status = intent_data.get("status")
            scope = intent_data.get("scope")
            start_date = intent_data.get("startDate")
            end_date = intent_data.get("endDate")

            todo_data = await self.todo_search_service.search(
                search=search,
                token=token,
                status=status,
                scope=scope,
                startDate=start_date,
                endDate=end_date,
            )

            prompt = f"""
You are an AI assistant for EchtTech CRM.

The user asked:

{message}

To-Do search result:

{todo_data}

Instructions:

- Answer only using the To-Do data provided.
- If no task exists, clearly say so.
- If multiple tasks exist, summarize them.
- Mention title, status, priority, assignee and due date whenever available.
- Mention associated lead or deal when available.
- Do not invent any information.
- Be concise and professional.
"""

            messages = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]

            return await self.provider.chat(messages)
        
        
                # --------------------------
        # Dashboard Search
        # --------------------------
        if intent == "dashboard_search":

            metric = intent_data.get("metric")

            dashboard_data = await self.dashboard_search_service.search(
                metric=metric,
                token=token,
            )

            prompt = f"""
You are an AI assistant for EchtTech CRM.

The user asked:

{message}

Dashboard data:

{dashboard_data}

Instructions:

- Answer only using the dashboard data provided.
- Do not invent or assume any information.
- If the requested data is empty, clearly say that no matching data was found.
- Summarize the information in a clear and useful way.
- When numbers or counts are available, mention them clearly.
- Keep the response professional and concise.
"""

            messages = [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]

            return await self.provider.chat(messages)

        # --------------------------
        # Unknown Intent
        # --------------------------
        return {
            "text": "Sorry, I couldn't understand your request."
        }