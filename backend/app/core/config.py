import os

from dotenv import load_dotenv


load_dotenv()


CRM_BACKEND_URL = os.getenv(
    "CRM_BACKEND_URL",
    "http://localhost:5000",
)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173",
    ).split(",")
    if origin.strip()
]

# print("Gemini API key loaded:", bool(GEMINI_API_KEY))
# print(
#     "Gemini API key prefix:",
#     GEMINI_API_KEY[:8] if GEMINI_API_KEY else None
# )