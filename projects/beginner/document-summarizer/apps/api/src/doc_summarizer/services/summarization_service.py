"""Summarization service — four LangChain strategies + AUTO routing.

AUTO strategy selection by total document token count:
  ≤  3 000 → stuff        (single LLM call)
  ≤ 20 000 → map_reduce   (parallel map + reduce)
  ≤ 50 000 → refine       (iterative refinement)
  >  50 000 → recursive   (two-level map_reduce)

OWASP-LLM #1: all user content is injected via ChatPromptTemplate variables,
never via f-string or format(), preventing prompt injection.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from langchain_anthropic import ChatAnthropic
from langchain_community.callbacks import get_openai_callback
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Chunk, Summary, SummaryStrategy
from doc_summarizer.schemas import RoutingDecision, SummarySchema

# ── Routing thresholds ────────────────────────────────────────────────────────

_STUFF_MAX = 3_000
_MAP_REDUCE_MAX = 20_000
_REFINE_MAX = 50_000

# ── Cost table  (USD per 1 M tokens) ─────────────────────────────────────────

_INPUT_COST_PER_1M: dict[str, float] = {
    "gpt-4o-mini": 0.15,
    "gpt-4o": 2.50,
}
_OUTPUT_COST_PER_1M: dict[str, float] = {
    "gpt-4o-mini": 0.60,
    "gpt-4o": 10.00,
}

# ── Prompt templates ──────────────────────────────────────────────────────────

_MAP_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert document analyst. "
     "Write a concise intermediate summary of the following excerpt. "
     "Preserve key facts, entities, and figures. Be brief."),
    ("human", "Excerpt:\n\n{text}"),
])

_REDUCE_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert document analyst. "
     "Combine the following intermediate summaries into a final structured summary. "
     "Length preference: {length}. Focus area: {focus}. "
     "Return JSON matching the requested schema."),
    ("human", "Intermediate summaries:\n\n{combined}"),
])

_STUFF_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert document analyst. "
     "Produce a comprehensive structured summary of the document below. "
     "Length preference: {length}. Focus area: {focus}. "
     "Return JSON matching the requested schema."),
    ("human", "Document:\n\n{text}"),
])

_REFINE_INITIAL_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert document analyst. "
     "Write an initial summary from the first excerpt of a document."),
    ("human", "First excerpt:\n\n{text}"),
])

_REFINE_STEP_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You have an existing partial summary of a document. "
     "Extend and refine it using the new excerpt below. "
     "Keep the output concise; do not repeat information already captured."),
    ("human", "Existing summary:\n{existing}\n\nNew excerpt:\n\n{text}"),
])

_REFINE_FINAL_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are an expert document analyst. "
     "Convert the refined summary into a final structured output. "
     "Length preference: {length}. Focus area: {focus}. "
     "Return JSON matching the requested schema."),
    ("human", "Refined summary:\n\n{refined}"),
])


# ── Public API ────────────────────────────────────────────────────────────────


async def run_summary(*, summary: Summary, chunks: Sequence[Chunk]) -> dict:
    """Run the summarization pipeline.

    Returns a dict of fields to set on the Summary ORM row.
    """
    settings = get_settings()
    total_tokens = sum(c.token_count for c in chunks)
    effective = _resolve_strategy(SummaryStrategy(summary.strategy), total_tokens)

    routing = RoutingDecision(
        chosen_strategy=effective.value,
        reason=_routing_reason(SummaryStrategy(summary.strategy), effective, total_tokens),
        estimated_cost_usd=_estimate_cost(effective, total_tokens, summary.model_primary),
        total_tokens=total_tokens,
        overrides_applied=(
            []
            if SummaryStrategy(summary.strategy) == SummaryStrategy.AUTO
            else [f"user_override={summary.strategy}"]
        ),
    )

    length = summary.length or "medium"
    focus = (summary.params or {}).get("focus") or "general content"

    intermediate_llm = _build_llm(summary.model_primary, settings)
    final_llm = _build_llm(summary.model_final, settings)
    final_structured = final_llm.with_structured_output(SummarySchema)

    t0 = time.monotonic()

    with get_openai_callback() as cb:
        if effective == SummaryStrategy.STUFF:
            structured = await _run_stuff(chunks, final_structured, length, focus)
        elif effective == SummaryStrategy.MAP_REDUCE:
            structured = await _run_map_reduce(
                chunks, intermediate_llm, final_structured, length, focus
            )
        elif effective == SummaryStrategy.REFINE:
            structured = await _run_refine(
                chunks, intermediate_llm, final_structured, length, focus
            )
        else:
            structured = await _run_recursive(
                chunks, intermediate_llm, final_structured, length, focus
            )

    latency_ms = int((time.monotonic() - t0) * 1000)
    token_in = cb.prompt_tokens
    token_out = cb.completion_tokens
    cost_usd = (
        token_in * _cost_per_token(summary.model_primary, "input")
        + token_out * _cost_per_token(summary.model_final, "output")
    )

    return {
        "routing_decision": routing.model_dump(),
        "content_md": _to_markdown(structured),
        "structured": structured.model_dump(),
        "token_in": token_in,
        "token_out": token_out,
        "cost_usd": cost_usd,
        "latency_ms": latency_ms,
    }


# ── Strategy implementations ──────────────────────────────────────────────────


async def _run_stuff(
    chunks: Sequence[Chunk],
    final_structured,
    length: str,
    focus: str,
) -> SummarySchema:
    text = "\n\n".join(c.text for c in chunks)
    messages = await _STUFF_PROMPT.ainvoke({"text": text, "length": length, "focus": focus})
    return await final_structured.ainvoke(messages)


async def _run_map_reduce(
    chunks: Sequence[Chunk],
    intermediate_llm,
    final_structured,
    length: str,
    focus: str,
) -> SummarySchema:
    map_chain = _MAP_PROMPT | intermediate_llm | StrOutputParser()
    chunk_summaries: list[str] = await map_chain.abatch(
        [{"text": c.text} for c in chunks], config={"max_concurrency": 5}
    )
    combined = "\n\n---\n\n".join(chunk_summaries)
    messages = await _REDUCE_PROMPT.ainvoke(
        {"combined": combined, "length": length, "focus": focus}
    )
    return await final_structured.ainvoke(messages)


async def _run_refine(
    chunks: Sequence[Chunk],
    intermediate_llm,
    final_structured,
    length: str,
    focus: str,
) -> SummarySchema:
    str_parser = StrOutputParser()
    initial_chain = _REFINE_INITIAL_PROMPT | intermediate_llm | str_parser
    refine_chain = _REFINE_STEP_PROMPT | intermediate_llm | str_parser

    running = await initial_chain.ainvoke({"text": chunks[0].text})
    for chunk in chunks[1:]:
        running = await refine_chain.ainvoke({"existing": running, "text": chunk.text})

    messages = await _REFINE_FINAL_PROMPT.ainvoke(
        {"refined": running, "length": length, "focus": focus}
    )
    return await final_structured.ainvoke(messages)


async def _run_recursive(
    chunks: Sequence[Chunk],
    intermediate_llm,
    final_structured,
    length: str,
    focus: str,
) -> SummarySchema:
    """Two-level map_reduce: summarize chunks in batches, then reduce batch summaries."""
    _BATCH = 10
    map_chain = _MAP_PROMPT | intermediate_llm | StrOutputParser()

    # Level 1: chunk → summary
    first_pass: list[str] = await map_chain.abatch(
        [{"text": c.text} for c in chunks], config={"max_concurrency": 5}
    )

    # Level 2: batch the level-1 summaries and summarize again
    batched_texts = [
        "\n\n".join(first_pass[i : i + _BATCH])
        for i in range(0, len(first_pass), _BATCH)
    ]
    second_pass: list[str] = await map_chain.abatch(
        [{"text": t} for t in batched_texts], config={"max_concurrency": 5}
    )

    combined = "\n\n---\n\n".join(second_pass)
    messages = await _REDUCE_PROMPT.ainvoke(
        {"combined": combined, "length": length, "focus": focus}
    )
    return await final_structured.ainvoke(messages)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _resolve_strategy(strategy: SummaryStrategy, total_tokens: int) -> SummaryStrategy:
    if strategy != SummaryStrategy.AUTO:
        return strategy
    if total_tokens <= _STUFF_MAX:
        return SummaryStrategy.STUFF
    if total_tokens <= _MAP_REDUCE_MAX:
        return SummaryStrategy.MAP_REDUCE
    if total_tokens <= _REFINE_MAX:
        return SummaryStrategy.REFINE
    return SummaryStrategy.RECURSIVE


def _routing_reason(
    requested: SummaryStrategy, effective: SummaryStrategy, total_tokens: int
) -> str:
    if requested != SummaryStrategy.AUTO:
        return f"User explicitly requested {requested.value}."
    return (
        f"AUTO routing selected {effective.value} "
        f"based on {total_tokens} total document tokens."
    )


def _estimate_cost(
    strategy: SummaryStrategy, total_tokens: int, model_primary: str
) -> float:
    # Conservative estimate: 1× input tokens for stuff; 1.5× for multi-pass strategies
    multiplier = 1.0 if strategy == SummaryStrategy.STUFF else 1.5
    return total_tokens * multiplier * _cost_per_token(model_primary, "input")


def _cost_per_token(model: str, direction: str) -> float:
    table = _INPUT_COST_PER_1M if direction == "input" else _OUTPUT_COST_PER_1M
    return table.get(model, table["gpt-4o-mini"]) / 1_000_000


_ZDR_OPENAI_HEADERS = {"X-OpenAI-No-Store": "true"}
_ZDR_ANTHROPIC_HEADERS = {"anthropic-no-store": "true"}


def _build_llm(model: str, settings) -> ChatOpenAI:
    primary = ChatOpenAI(
        model=model,
        temperature=0,
        api_key=settings.openai_api_key,
        default_headers=_ZDR_OPENAI_HEADERS,
    )
    if settings.anthropic_api_key:
        fallback = ChatAnthropic(
            model="claude-haiku-4-5-20251001",
            api_key=settings.anthropic_api_key,
            default_headers=_ZDR_ANTHROPIC_HEADERS,
        )
        return primary.with_fallbacks([fallback])  # type: ignore[return-value]
    return primary


def _to_markdown(schema: SummarySchema) -> str:
    lines: list[str] = [f"## Summary\n\n{schema.tldr}"]

    if schema.key_points:
        lines.append("\n## Key Points\n")
        lines.extend(f"- {p}" for p in schema.key_points)

    if schema.action_items:
        lines.append("\n## Action Items\n")
        lines.extend(f"- {a}" for a in schema.action_items)

    if schema.entities:
        lines.append("\n## Entities Mentioned\n")
        lines.extend(f"- {e}" for e in schema.entities)

    return "\n".join(lines)
