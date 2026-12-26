from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, SecretStr, model_validator

from app.accounts.routes import Account, Store as Accounts
from app.accounts.store import ADMIN_ROLES
from app.admin.access_store import PERMISSION_CATALOG, Permission
from app.core.secrets import application_cipher
from app.sites.embeddings import embedding_settings
from app.sites.model_settings import ModelSettings, Provider
from app.support.knowledge import KnowledgeUnavailable
from app.support.routes import prevent_caching

router = APIRouter(prefix="/admin", tags=["platform administration"], dependencies=[Depends(prevent_caching)])


def require_admin(account: Account):
    if account["role"] not in ADMIN_ROLES:
        raise HTTPException(403, "An administrator account is required.")
    return account


def require_super_admin(account: Account):
    if account["role"] != "super_admin":
        raise HTTPException(403, "A Super Admin account is required.")
    return account


def require_permission(permission: Permission):
    def guard(request: Request, account: Annotated[dict, Depends(require_admin)]):
        if permission not in request.app.state.access_store.effective(account["role"]):
            raise HTTPException(403, "Your role does not grant this permission.")
        return account

    return guard


Admin = Annotated[dict, Depends(require_admin)]
ModelReader = Annotated[dict, Depends(require_permission("models.read"))]
ModelEditor = Annotated[dict, Depends(require_permission("models.write"))]
StatsReader = Annotated[dict, Depends(require_permission("stats.read"))]
CredentialsManager = Annotated[dict, Depends(require_permission("credentials.manage"))]
SuperAdmin = Annotated[dict, Depends(require_super_admin)]
AccountId = Annotated[int, Path(gt=0, le=2**63 - 1)]
ACCOUNT_PAGE_SIZE = 25


class RoleChange(BaseModel):
    role: Literal["user", "admin"]


class CredentialInput(BaseModel):
    key: SecretStr


class PermissionUpdate(BaseModel):
    permissions: set[Permission]

    @model_validator(mode="after")
    def model_edit_requires_read(self):
        if "models.write" in self.permissions and "models.read" not in self.permissions:
            raise ValueError("Changing models also requires viewing model settings.")
        return self


@router.get("/access")
def access(request: Request, admin: Admin):
    return {"role": admin["role"], "permissions": request.app.state.access_store.effective(admin["role"])}


@router.get("/permissions")
def get_permissions(request: Request, admin: SuperAdmin):
    return {"catalog": PERMISSION_CATALOG, "permissions": request.app.state.access_store.admin_permissions()}


@router.put("/permissions")
def set_permissions(body: PermissionUpdate, request: Request, admin: SuperAdmin):
    request.app.state.access_store.replace_admin_permissions(sorted(body.permissions))
    return {"permissions": sorted(body.permissions)}


@router.get("/settings")
def get_settings(request: Request, admin: ModelReader):
    embedding = embedding_settings()
    credentials = request.app.state.provider_credentials
    providers = credentials.statuses()
    configured = (
        next(item["configured"] for item in providers if item["provider"] == embedding.provider)
        if embedding.provider in {"gemini", "openai"} else embedding.configured
    )
    return {
        **request.app.state.model_settings_store.get().model_dump(),
        "role": admin["role"],
        "providers": providers,
        "embedding": {
            "provider": embedding.provider, "model": embedding.model,
            "dimensions": embedding.dimensions, "configured": configured,
        },
    }


@router.put("/settings")
def update_settings(body: ModelSettings, request: Request, admin: ModelEditor):
    request.app.state.model_settings_store.save(body, admin["id"])
    return body


@router.get("/credentials")
def credentials(request: Request, admin: CredentialsManager):
    return {
        "providers": request.app.state.provider_credentials.statuses(),
        "storage_configured": application_cipher() is not None,
    }


@router.put("/credentials/{provider}", status_code=204)
def save_credential(provider: Provider, body: CredentialInput, request: Request, admin: CredentialsManager):
    key = body.key.get_secret_value().strip()
    if not 8 <= len(key) <= 4096 or any(character.isspace() for character in key):
        raise HTTPException(422, "Enter a valid provider API key.")
    try:
        request.app.state.provider_credentials.save(provider, key, admin["id"])
    except KnowledgeUnavailable as error:
        raise HTTPException(503, str(error)) from None


@router.delete("/credentials/{provider}", status_code=204)
def remove_credential(provider: Provider, request: Request, admin: CredentialsManager):
    request.app.state.provider_credentials.remove(provider)


@router.get("/stats")
def get_stats(request: Request, admin: StatsReader, days: Annotated[int, Query(ge=1, le=90)] = 30):
    return {
        **request.app.state.site_store.platform_totals(),
        **request.app.state.chat_store.platform_stats(days),
    }


@router.get("/accounts")
def list_accounts(store: Accounts, admin: SuperAdmin, offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0):
    rows = store.list_accounts(offset, ACCOUNT_PAGE_SIZE + 1)
    return {"accounts": rows[:ACCOUNT_PAGE_SIZE], "has_more": len(rows) > ACCOUNT_PAGE_SIZE}


@router.patch("/accounts/{account_id}/role")
def change_role(account_id: AccountId, body: RoleChange, store: Accounts, admin: SuperAdmin):
    status, account = store.change_managed_role(admin["id"], account_id, body.role)
    if status == "forbidden":
        raise HTTPException(403, "A Super Admin account is required.")
    if status == "protected":
        raise HTTPException(409, "Super Admin roles can only be changed from a trusted terminal.")
    if status == "missing":
        raise HTTPException(404, "Account not found.")
    return account
