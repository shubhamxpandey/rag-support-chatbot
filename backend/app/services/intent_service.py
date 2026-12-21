import json

from app.core.config import GEMINI_API_KEY
from app.providers.gemini import GeminiProvider


class IntentService:

    def __init__(self):
        self.provider = GeminiProvider(
            api_key=GEMINI_API_KEY
        )

    async def detect(self, message: str):

        prompt = f"""
You are an intent classifier for an internal CRM chatbot.

Classify the user's message into exactly ONE of these intents:

1. general
   - Greetings
   - Introduction
   - General questions
   - Casual conversation
   - Questions unrelated to CRM records

2. crm_search
   - User wants to find a Lead
   - User wants to find a Deal
   - User asks where a person/company/project exists
   - User asks about CRM records
   - User provides a person's name, company name, project name,
     work order number, contact name, etc. and wants to find it
   - This intent is for Leads and Deals

3. meeting_search
   - User wants to find meetings
   - User asks about scheduled meetings
   - User asks about upcoming meetings
   - User asks for meetings on a particular date
   - User asks for meetings with a person
   - User asks for meetings related to a lead or deal
   - User asks about meeting title, location, participants,
     meeting status, or meeting type

4. todo_search
   - User wants to find a To-Do
   - User asks about pending tasks
   - User asks about completed tasks
   - User asks about in-progress tasks
   - User asks about assigned tasks
   - User asks about their own tasks
   - User asks about due today, tomorrow, next week
   - User asks about overdue tasks
   - User asks about a To-Do using title, assignee, lead, deal, etc.

5. dashboard_search
   - User asks about dashboard information
   - User asks about lead metrics
   - User asks about deal metrics
   - User asks about analytics
   - User asks for recent leads
   - User asks about recent CRM activity

For todo_search, extract these fields when applicable:

- search:
  Specific title, person name, company name, project name, etc.
  Use null if there is no specific search term.

- status:
  Use exactly one of:
  PENDING
  COMPLETED
  IN_PROGRESS

  Use null if no status is requested.

- scope:
  Use "my" when the user asks for their own To-Dos.
  Otherwise use null.

- startDate:
  Use only when the user asks for a specific starting date.
  Otherwise use null.

- endDate:
  Use only when the user asks for a specific ending date.
  Otherwise use null.


For dashboard_search, extract exactly ONE "metric" value.

Allowed dashboard metric values are ONLY:

- lead_metrics
- deal_metrics
- analytics
- recent_leads
- recent_activity

Dashboard metric rules:

- If the user asks for lead metrics, use:
  "lead_metrics"

- If the user asks for deal metrics, use:
  "deal_metrics"

- If the user asks for dashboard analytics, lead/deal analytics,
  or analytics, use:
  "analytics"

- If the user asks for recent leads, latest leads,
  or recently added leads, use:
  "recent_leads"

- If the user asks for recent activity, latest CRM activity,
  or recent lead/deal activity, use:
  "recent_activity"

IMPORTANT:

- If the user explicitly asks about a meeting or meetings,
  use "meeting_search".

- If the user asks where a person/company/project exists in the CRM
  without specifically asking about meetings,
  use "crm_search".

- If the user asks about Leads or Deals records,
  use "crm_search".

- If the user asks about To-Dos, tasks, pending tasks,
  completed tasks, assigned tasks, or their own tasks,
  use "todo_search".

- If the user asks about dashboard metrics or dashboard information,
  use "dashboard_search".

- Do not classify a general greeting or introduction as CRM search.

- Do not add explanations outside the JSON.

Return ONLY valid JSON.

Valid response formats:

General:

{{
    "intent": "general",
    "search": null
}}

CRM search:

{{
    "intent": "crm_search",
    "search": "Manish Gupta"
}}

Meeting search:

{{
    "intent": "meeting_search",
    "search": "Manish Gupta"
}}

To-Do search:

{{
    "intent": "todo_search",
    "search": null,
    "status": "PENDING",
    "scope": null,
    "startDate": null,
    "endDate": null
}}

Dashboard search:

{{
    "intent": "dashboard_search",
    "metric": "lead_metrics"
}}

User message:
{message}
"""

        response = await self.provider.chat(
            [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]
        )

        text = response["text"].strip()

        # Remove markdown code fences if Gemini returns them
        if text.startswith("```"):
            text = text.replace("```json", "")
            text = text.replace("```", "")
            text = text.strip()

        return json.loads(text)