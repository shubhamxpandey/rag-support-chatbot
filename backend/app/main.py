from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.core.config import CORS_ORIGINS
from app.core.security import security
from app.services.ai_service import AIService
from app.sites.routes import router as sites_router
from app.sites.store import SiteStore
from app.support.routes import init_support, router as support_router
from app.tools.todo_tool import TodoTool


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.support_store = init_support()
    app.state.site_store = SiteStore(app.state.support_store)
    app.state.site_store.initialize()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="EchtTech CRM AI Chatbot",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(support_router)
app.include_router(sites_router)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@app.get("/health")
def health_check():
    return {
        "status": "success",
        "message": "CRM Chatbot Service is running",
    }


@app.post("/test-ai")
async def test_ai(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    token = credentials.credentials

    ai_service = AIService()

    result = await ai_service.chat(
        request.message,
        token,
    )

    return result



@app.get("/test-todos")
async def test_todos(
    search: str = Query(..., min_length=1),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    token = credentials.credentials

    todo_tool = TodoTool()

    result = await todo_tool.search(
        search=search,
        token=token,
    )

    return result