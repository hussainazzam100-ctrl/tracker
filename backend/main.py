import asyncio
import contextlib
import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import router
from .services import refresh


@contextlib.asynccontextmanager
async def lifespan(app):
    task = None if os.getenv("MAW_NO_FETCH") else asyncio.create_task(refresh.loop())
    yield
    if task:
        task.cancel()


app = FastAPI(title="Maldives Atmospheric Watch", lifespan=lifespan)
app.include_router(router)
app.mount("/", StaticFiles(directory=config.FRONTEND, html=True), name="frontend")
