from fastapi import APIRouter, Request, Response

from app.accounts.auth import OptionalIdentity

router = APIRouter(prefix="/commerce", tags=["体验商城"])


@router.get("/availability")
async def availability(request: Request, response: Response, current: OptionalIdentity) -> dict:
    settings = request.app.state.settings
    account = current[1] if current else None
    demo = (
        settings.environment != "production"
        and settings.commerce_demo_enabled
        and account is not None
        and not account.is_guest
        and (
            account.id in settings.commerce_demo_account_ids
            or (account.is_development_admin and settings.development_admin_enabled)
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return {
        "catalog": settings.commerce_catalog_available,
        "benefits": settings.commerce_benefits_enabled,
        "demo_account_id": str(account.id) if demo else None,
    }
