"""Build a complete world snapshot before publishing it to callers."""

import logging
import os
from pathlib import Path
from time import perf_counter

from .loader import WorldLoader
from .registry import WorldRegistry
from .validator import WorldValidator


logger = logging.getLogger("uvicorn.error")


def initialize_world(world_path: str | Path | None = None) -> WorldRegistry:
    """Load, index and validate the explicit path, WORLD_PATH, or the default world."""
    started = perf_counter()
    path = world_path if world_path is not None else os.getenv("WORLD_PATH")
    loader = WorldLoader(path) if path else WorldLoader()
    logger.info("[WORLD] Initializing world from %s", loader.world_path)
    try:
        logger.info("[WORLD] Loading content definitions...")
        content = loader.load()
        logger.info("[WORLD] Building registry...")
        world = WorldRegistry(content)
        logger.info("[WORLD] Loaded %d definitions: %s", sum(world.counts.values()),
                    ", ".join(f"{category}={count}" for category, count in world.counts.items()))
        logger.info("[WORLD] Validating references...")
        WorldValidator(world).validate()
    except Exception as exc:
        logger.error("[WORLD] Initialization failed after %.1f ms: %s", (perf_counter() - started) * 1000, exc)
        raise
    logger.info("[WORLD] All references valid. Initialization complete in %.1f ms.", (perf_counter() - started) * 1000)
    return world
