from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def root() -> dict[str, str]:
    return {"message": "Devtalk AI Backend is running", "status": "ok"}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "devtalk-ai-backend"}
