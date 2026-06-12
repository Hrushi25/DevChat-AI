import logging

from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.schemas.github import (
    ImportFileRequest,
    ImportFileResponse,
    ImportFolderRequest,
    ImportFolderResponse,
    IndexRepoRequest,
    MCPToolRequest,
    MCPToolResponse,
    RepoItem,
    RepoListRequest,
    RepoListResponse,
    TreeItem,
    TreeRequest,
    TreeResponse,
)
from app.services.limits.rate_limiter import check_repo_import_limit, record_repo_import
from app.services.mcp.github_mcp import (
    dispatch_mcp_tool,
    github_import_file,
    github_import_folder,
    github_index_repository,
)
from app.services.github.github_service import fetch_repositories, fetch_tree

router = APIRouter(prefix="/api/github")
logger = logging.getLogger(__name__)


@router.post("/repos", response_model=RepoListResponse)
async def list_repos(request: RepoListRequest) -> RepoListResponse:
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")
    try:
        repos = await fetch_repositories(request.token, per_page=request.per_page)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except Exception:
        logger.warning("GitHub repo list failed")
        raise HTTPException(status_code=502, detail="Failed to fetch repositories from GitHub.")
    return RepoListResponse(repositories=[RepoItem(**r) for r in repos])


@router.post("/tree", response_model=TreeResponse)
async def get_tree(request: TreeRequest) -> TreeResponse:
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")
    if not request.owner or not request.repo:
        raise HTTPException(status_code=422, detail="owner and repo are required.")
    try:
        items = await fetch_tree(
            request.token, request.owner, request.repo, request.branch, request.path
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception:
        logger.warning("GitHub tree fetch failed for %s/%s", request.owner, request.repo)
        raise HTTPException(status_code=502, detail="Failed to fetch repository tree from GitHub.")
    return TreeResponse(
        owner=request.owner,
        repo=request.repo,
        branch=request.branch,
        path=request.path,
        items=[TreeItem(**item) for item in items],
    )


@router.post("/import-file", response_model=ImportFileResponse)
async def import_file(request: ImportFileRequest) -> ImportFileResponse:
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")
    if not request.owner or not request.repo or not request.path:
        raise HTTPException(status_code=422, detail="owner, repo, and path are required.")

    try:
        data = await github_import_file(
            token=request.token,
            owner=request.owner,
            repo=request.repo,
            branch=request.branch,
            path=request.path,
            chat_id=request.chat_id,
            user_id=settings.DEV_USER_ID,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        logger.warning(
            "GitHub file import failed for %s/%s/%s",
            request.owner, request.repo, request.path,
        )
        raise HTTPException(status_code=502, detail="Failed to fetch file from GitHub.")

    return ImportFileResponse(**data)


@router.post("/import-folder", response_model=ImportFolderResponse)
async def import_folder(request: ImportFolderRequest) -> ImportFolderResponse:
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")
    if not request.owner or not request.repo:
        raise HTTPException(status_code=422, detail="owner and repo are required.")

    import_check = await check_repo_import_limit(settings.DEV_USER_ID)
    if not import_check["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "limit_type": import_check.get("limit_type", "daily_repo_imports"),
                "message": import_check.get("message", "Daily repo import limit exceeded"),
            },
        )
    await record_repo_import(settings.DEV_USER_ID, "/api/github/import-folder")

    try:
        result = await github_import_folder(
            token=request.token,
            owner=request.owner,
            repo=request.repo,
            branch=request.branch,
            path=request.path,
            chat_id=request.chat_id,
            user_id=settings.DEV_USER_ID,
            max_files=request.max_files,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        logger.warning(
            "GitHub folder import failed for %s/%s path=%r",
            request.owner, request.repo, request.path,
        )
        raise HTTPException(status_code=502, detail="Failed to import folder from GitHub.")

    return ImportFolderResponse(**result)


@router.post("/index-repo", response_model=ImportFolderResponse)
async def index_repo(request: IndexRepoRequest) -> ImportFolderResponse:
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")
    if not request.owner or not request.repo:
        raise HTTPException(status_code=422, detail="owner and repo are required.")

    import_check = await check_repo_import_limit(settings.DEV_USER_ID)
    if not import_check["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "limit_type": import_check.get("limit_type", "daily_repo_imports"),
                "message": import_check.get("message", "Daily repo import limit exceeded"),
            },
        )
    await record_repo_import(settings.DEV_USER_ID, "/api/github/index-repo")

    try:
        result = await github_index_repository(
            token=request.token,
            owner=request.owner,
            repo=request.repo,
            branch=request.branch,
            chat_id=request.chat_id,
            user_id=settings.DEV_USER_ID,
            max_files=request.max_files,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        logger.warning(
            "GitHub repo index failed for %s/%s", request.owner, request.repo
        )
        raise HTTPException(status_code=502, detail="Failed to index repository from GitHub.")

    return ImportFolderResponse(**result)


@router.post("/mcp/tool", response_model=MCPToolResponse)
async def mcp_tool(request: MCPToolRequest) -> MCPToolResponse:
    """
    Generic MCP-style tool dispatch endpoint.

    Validates the tool name, routes to the correct function, and returns a
    clean response. The token is consumed server-side and never echoed back.
    """
    if not request.token:
        raise HTTPException(status_code=422, detail="GitHub token is required.")

    result = await dispatch_mcp_tool(
        tool_name=request.tool_name,
        token=request.token,
        args=request.args,
        user_id=settings.DEV_USER_ID,
    )

    if not result["success"] and "Unknown tool" in (result["error"] or ""):
        raise HTTPException(status_code=400, detail=result["error"])

    return MCPToolResponse(**result)
