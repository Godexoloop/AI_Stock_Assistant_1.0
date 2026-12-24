"""FastAPI adapter package for Stock Lab."""

from stock_lab.api.app import app, create_app
from stock_lab.api.routes import router

__all__ = ["app", "create_app", "router"]
