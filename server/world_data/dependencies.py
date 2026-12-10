from fastapi import HTTPException, Request

from .registry import WorldRegistry


def get_world(request: Request) -> WorldRegistry:
    """Supply the validated registry owned by the current application."""
    world = getattr(request.app.state, "world", None)
    if world is None:
        raise HTTPException(status_code=503, detail="World unavailable")
    return world
