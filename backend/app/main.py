from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.accounts.routes import router as account_router
from app.accounts.store import AccountStore
from app.admin.access_store import AccessStore
from app.admin.routes import router as admin_router
from app.core.config import CORS_ORIGINS
from app.core.database import open_databases
from app.sites.chat_store import ChatStore
from app.sites.documents import DocumentStore
from app.sites.model_settings import ModelSettingsStore
from app.sites.provider_credentials import ProviderCredentials
from app.sites.routes import router as sites_router
from app.sites.store import SiteStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    with open_databases() as (postgres, mongo, chat_database):
        app.state.account_store = AccountStore(postgres)
        app.state.site_store = SiteStore(postgres)
        app.state.access_store = AccessStore(postgres)
        app.state.provider_credentials = ProviderCredentials(postgres)
        app.state.model_settings_store = ModelSettingsStore(postgres)
        app.state.document_store = DocumentStore(postgres)
        app.state.chat_store = ChatStore(mongo, chat_database)
        app.state.chat_store.initialize()
        yield


app = FastAPI(lifespan=lifespan, title="Website Assistant API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(account_router)
app.include_router(admin_router)
app.include_router(sites_router)


@app.get("/health")
def health_check():
    return {"status": "success", "message": "Website Assistant API is running"}
