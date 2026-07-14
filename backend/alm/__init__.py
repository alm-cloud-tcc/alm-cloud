"""ALM - Asset and Liability Management for EFPC (Defined Benefit plans).

Modular monolith organized following Clean Architecture:

- ``alm.domain``         : enterprise rules and pure financial calculations (no I/O).
- ``alm.application``    : use cases orchestrating domain operations.
- ``alm.infrastructure``: adapters (database, security, reporting, market data).
- ``alm.api``            : FastAPI delivery layer (routers and schemas).
"""

__version__ = "0.1.0"
