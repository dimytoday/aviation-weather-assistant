"""User service — thin wrapper over the user repository."""

from app.infrastructure.db.models import User
from app.infrastructure.db.repositories.user_repository import UserRepository


class UserService:
    def __init__(self, user_repository: UserRepository) -> None:
        self._users = user_repository

    async def get_or_create(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
    ) -> User:
        return await self._users.get_or_create(telegram_id, username, first_name)
