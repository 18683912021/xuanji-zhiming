from sqlalchemy import or_

from app.accounts.models import Account
from app.core.config import Settings


def eligible_accounts(settings: Settings):
    filters = [
        Account.is_development_admin.is_(False),
        or_(Account.username.is_not(None), Account.email.is_not(None), Account.wechat_open_id.is_not(None)),
    ]
    excluded = set(settings.commerce_demo_account_ids) | set(settings.participation_excluded_account_ids)
    if excluded:
        filters.append(Account.id.not_in(sorted(excluded)))
    return filters
