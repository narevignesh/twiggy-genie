"""Evaluation helper REST API routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.api.dependencies import get_db
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_evaluation_token

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post(
    "/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_200_OK,
)
def issue_evaluation_token(
    payload: EvalTokenRequest,
    db: Database = Depends(get_db),
):
    """Create a fresh evaluation user profile and return a Bearer JWT usable for REST & MCP."""
    return create_evaluation_token(payload, db=db)
