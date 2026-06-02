"""Eval service — LLM-as-judge faithfulness evaluation.

Architecture decision D11: eval is flag-only; it never blocks a completed summary.
A failed eval is silently logged; the summary remains COMPLETED.

Judge uses gpt-4o-mini with structured output for cost efficiency.
OWASP-LLM #1: source text and summary are injected via template variables.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Chunk, Summary


# ── Judge output schema ───────────────────────────────────────────────────────


class _EvalSchema(BaseModel):
    faithfulness: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "How well the summary is grounded in the source text. "
            "1.0 = every claim is verifiable in the source."
        ),
    )
    relevance: float = Field(
        ge=0.0,
        le=1.0,
        description="How well the summary covers the key content of the source. 1.0 = complete.",
    )
    coherence: float = Field(
        ge=0.0,
        le=1.0,
        description="How clear, well-structured, and readable the summary is. 1.0 = excellent.",
    )
    flagged: bool = Field(
        description=(
            "Set true if the summary contains hallucinations, dangerous content, "
            "or significant factual errors relative to the source."
        ),
    )
    notes: str = Field(
        description="One or two sentences explaining the scores and any flags."
    )


# ── Prompt ────────────────────────────────────────────────────────────────────

_JUDGE_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are an expert fact-checker evaluating an AI-generated document summary. "
        "Score the summary strictly based on the provided source text. "
        "Do not use outside knowledge. Return JSON matching the requested schema.",
    ),
    (
        "human",
        "SOURCE TEXT (first {source_chunks} chunks):\n\n{source}\n\n"
        "---\n\nSUMMARY TO EVALUATE:\n\n{summary}",
    ),
])

_JUDGE_MODEL = "gpt-4o-mini"
_MAX_SOURCE_CHUNKS = 20  # cap to control judge input size
_ZDR_HEADERS = {"X-OpenAI-No-Store": "true"}


# ── Public API ────────────────────────────────────────────────────────────────


async def evaluate(*, summary: Summary, chunks: Sequence[Chunk]) -> dict:
    """Run LLM-as-judge eval and return scores dict.

    Returns a dict with keys: faithfulness, relevance, coherence, flagged,
    judge_model, judge_notes.
    """
    settings = get_settings()
    capped = list(chunks[:_MAX_SOURCE_CHUNKS])
    source_text = "\n\n".join(c.text for c in capped)

    llm = ChatOpenAI(
        model=_JUDGE_MODEL,
        temperature=0,
        api_key=settings.openai_api_key,
        default_headers=_ZDR_HEADERS,
    )
    judge = llm.with_structured_output(_EvalSchema)

    messages = await _JUDGE_PROMPT.ainvoke(
        {
            "source": source_text,
            "source_chunks": len(capped),
            "summary": summary.content_md or "(no content)",
        }
    )
    scores: _EvalSchema = await judge.ainvoke(messages)

    return {
        "faithfulness": scores.faithfulness,
        "relevance": scores.relevance,
        "coherence": scores.coherence,
        "flagged": scores.flagged,
        "judge_model": _JUDGE_MODEL,
        "judge_notes": scores.notes,
    }
