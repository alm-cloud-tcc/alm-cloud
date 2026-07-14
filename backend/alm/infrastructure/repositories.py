"""Repository adapters over SQLAlchemy sessions.

Repositories isolate persistence details from the application use cases. They
return ORM entities; mapping to domain cash-flow schedules happens in the
application services so the domain stays free of ORM types.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from alm.infrastructure.db.models import (
    AssumptionSet,
    CalculationRun,
    LiabilityCohort,
    Portfolio,
    User,
)


class PortfolioRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, portfolio: Portfolio) -> Portfolio:
        self.session.add(portfolio)
        self.session.commit()
        self.session.refresh(portfolio)
        return portfolio

    def get(self, portfolio_id: int) -> Portfolio | None:
        return self.session.get(Portfolio, portfolio_id)

    def list(self) -> list[Portfolio]:
        return list(self.session.scalars(select(Portfolio).order_by(Portfolio.id)))

    def update(self, portfolio: Portfolio) -> Portfolio:
        self.session.commit()
        self.session.refresh(portfolio)
        return portfolio

    def delete(self, portfolio: Portfolio) -> None:
        self.session.delete(portfolio)
        self.session.commit()


class LiabilityRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, cohort: LiabilityCohort) -> LiabilityCohort:
        self.session.add(cohort)
        self.session.commit()
        self.session.refresh(cohort)
        return cohort

    def get(self, cohort_id: int) -> LiabilityCohort | None:
        return self.session.get(LiabilityCohort, cohort_id)

    def list(self) -> list[LiabilityCohort]:
        return list(self.session.scalars(select(LiabilityCohort).order_by(LiabilityCohort.id)))

    def update(self, cohort: LiabilityCohort) -> LiabilityCohort:
        self.session.commit()
        self.session.refresh(cohort)
        return cohort

    def delete(self, cohort: LiabilityCohort) -> None:
        self.session.delete(cohort)
        self.session.commit()


class AssumptionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, assumption: AssumptionSet) -> AssumptionSet:
        self.session.add(assumption)
        self.session.commit()
        self.session.refresh(assumption)
        return assumption

    def get(self, assumption_id: int) -> AssumptionSet | None:
        return self.session.get(AssumptionSet, assumption_id)

    def list(self) -> list[AssumptionSet]:
        return list(self.session.scalars(select(AssumptionSet).order_by(AssumptionSet.id)))

    def next_version(self, name: str) -> int:
        versions = self.session.scalars(
            select(AssumptionSet.version).where(AssumptionSet.name == name)
        ).all()
        return (max(versions) + 1) if versions else 1

    def delete(self, assumption: AssumptionSet) -> None:
        self.session.delete(assumption)
        self.session.commit()


class CalculationRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, run: CalculationRun) -> CalculationRun:
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)
        return run

    def get(self, run_id: int) -> CalculationRun | None:
        return self.session.get(CalculationRun, run_id)

    def list(self, limit: int | None = None) -> list[CalculationRun]:
        stmt = select(CalculationRun).order_by(CalculationRun.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt))


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, user: User) -> User:
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    def get_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_or_create_google_user(
        self, email: str, full_name: str | None, picture: str | None, default_role: str
    ) -> User:
        """Return the user for ``email``, creating one on first Google sign-in.

        An existing (e.g. locally-created) account with the same e-mail is reused
        and its avatar refreshed; a brand-new account is provisioned with
        ``default_role`` and no local password.
        """
        user = self.get_by_email(email)
        if user is not None:
            if picture and user.picture != picture:
                user.picture = picture
                self.session.commit()
                self.session.refresh(user)
            return user
        user = User(
            email=email,
            hashed_password=None,
            full_name=full_name,
            role=default_role,
            auth_provider="google",
            picture=picture,
        )
        return self.add(user)
