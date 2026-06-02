"""Models endpoint — frontend dropdown source of truth (locked decision D2)."""

from __future__ import annotations

from fastapi import APIRouter

from doc_summarizer.schemas import ModelOption, ModelsResponse

router = APIRouter(prefix="/models", tags=["models"])

_PRIMARY = [
    ModelOption(id="gpt-4o-mini", label="GPT-4o mini (default · fast · cheap)", provider="openai"),
    ModelOption(id="gpt-4o", label="GPT-4o (high quality)", provider="openai"),
    ModelOption(id="claude-3-5-haiku-20241022", label="Claude 3.5 Haiku", provider="anthropic"),
    ModelOption(id="claude-3-7-sonnet-20250219", label="Claude 3.7 Sonnet", provider="anthropic"),
]

_FINAL = [
    ModelOption(id="gpt-4o", label="GPT-4o (default for synthesis)", provider="openai"),
    ModelOption(id="gpt-4o-mini", label="GPT-4o mini", provider="openai"),
    ModelOption(id="claude-3-7-sonnet-20250219", label="Claude 3.7 Sonnet", provider="anthropic"),
]


@router.get("", response_model=ModelsResponse)
async def list_models() -> ModelsResponse:
    return ModelsResponse(primary=_PRIMARY, final_step=_FINAL)
