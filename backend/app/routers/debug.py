from fastapi import APIRouter

from ..cache import cache_info
from ..services import api_queue, request_queue

router = APIRouter()


@router.get("")
async def debug_info():
    """Return limited operational status without internal diagnostic details."""
    return {
        "cache_info": cache_info(),
        "api_queue_size": api_queue.get_queue_status()["queue_size"],
        "request_queue_size": request_queue.request_queue.get_status()["queue_size"],
    }


@router.get("/queue-status")
async def queue_status():
    """Return limited queue and cache health information."""
    return {
        "cache_info": cache_info(),
        "api_queue_size": api_queue.get_queue_status()["queue_size"],
        "request_queue_size": request_queue.request_queue.get_status()["queue_size"],
    }


@router.get("/cache-stats")
async def cache_stats():
    """Returns detailed cache statistics"""
    return cache_info()


@router.get("/cache-age")
async def cache_age():
    """Return supported dataset names without exposing cache metadata."""
    datasets = {
        name: {}
        for name in (
            "org",
            "repos",
            "raw_repos",
            "contributors",
            "member_wide_stats",
            "activity",
            "commit_activity",
        )
    }

    return {"datasets": datasets}
