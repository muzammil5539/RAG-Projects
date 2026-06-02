"""Unit tests for Phase 4: summarization_service routing, cost, markdown formatting."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from doc_summarizer.db.models import Chunk, Summary, SummaryStrategy
from doc_summarizer.schemas import SummarySchema
from doc_summarizer.services.summarization_service import (
    _REFINE_MAX,
    _STUFF_MAX,
    _MAP_REDUCE_MAX,
    _cost_per_token,
    _estimate_cost,
    _resolve_strategy,
    _routing_reason,
    _to_markdown,
)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_summary(
    strategy: str = "auto",
    model_primary: str = "gpt-4o-mini",
    model_final: str = "gpt-4o",
    length: str = "medium",
    params: dict | None = None,
) -> Summary:
    s = Summary.__new__(Summary)
    s.id = uuid.uuid4()
    s.document_id = uuid.uuid4()
    s.user_id = uuid.uuid4()
    s.strategy = strategy
    s.model_primary = model_primary
    s.model_final = model_final
    s.length = length
    s.params = params or {}
    return s


def _make_chunks(n: int, tokens_each: int = 500) -> list[Chunk]:
    chunks = []
    for i in range(n):
        c = Chunk.__new__(Chunk)
        c.id = uuid.uuid4()
        c.document_id = uuid.uuid4()
        c.user_id = uuid.uuid4()
        c.ordinal = i
        c.text = f"chunk {i} " * (tokens_each // 2)
        c.token_count = tokens_each
        chunks.append(c)
    return chunks


# ── Strategy routing ──────────────────────────────────────────────────────────


class TestResolveStrategy:
    def test_explicit_strategy_not_overridden(self):
        for strat in ("stuff", "map_reduce", "refine", "recursive"):
            result = _resolve_strategy(SummaryStrategy(strat), total_tokens=999_999)
            assert result == SummaryStrategy(strat)

    def test_auto_selects_stuff_for_small_doc(self):
        assert _resolve_strategy(SummaryStrategy.AUTO, _STUFF_MAX) == SummaryStrategy.STUFF

    def test_auto_selects_map_reduce_for_medium_doc(self):
        tokens = _STUFF_MAX + 1
        assert _resolve_strategy(SummaryStrategy.AUTO, tokens) == SummaryStrategy.MAP_REDUCE

    def test_auto_selects_map_reduce_at_boundary(self):
        assert _resolve_strategy(SummaryStrategy.AUTO, _MAP_REDUCE_MAX) == SummaryStrategy.MAP_REDUCE

    def test_auto_selects_refine_for_larger_doc(self):
        tokens = _MAP_REDUCE_MAX + 1
        assert _resolve_strategy(SummaryStrategy.AUTO, tokens) == SummaryStrategy.REFINE

    def test_auto_selects_refine_at_boundary(self):
        assert _resolve_strategy(SummaryStrategy.AUTO, _REFINE_MAX) == SummaryStrategy.REFINE

    def test_auto_selects_recursive_for_very_large_doc(self):
        tokens = _REFINE_MAX + 1
        assert _resolve_strategy(SummaryStrategy.AUTO, tokens) == SummaryStrategy.RECURSIVE

    def test_auto_zero_tokens_selects_stuff(self):
        assert _resolve_strategy(SummaryStrategy.AUTO, 0) == SummaryStrategy.STUFF


# ── Routing reason messages ───────────────────────────────────────────────────


class TestRoutingReason:
    def test_auto_mentions_token_count(self):
        reason = _routing_reason(SummaryStrategy.AUTO, SummaryStrategy.STUFF, 1500)
        assert "1500" in reason
        assert "stuff" in reason.lower()

    def test_explicit_override_mentions_user(self):
        reason = _routing_reason(
            SummaryStrategy.MAP_REDUCE, SummaryStrategy.MAP_REDUCE, 500
        )
        assert "map_reduce" in reason.lower()
        assert "explicitly" in reason.lower() or "user" in reason.lower()


# ── Cost calculation ──────────────────────────────────────────────────────────


class TestCostPerToken:
    def test_gpt4o_mini_input_cheaper_than_gpt4o(self):
        mini = _cost_per_token("gpt-4o-mini", "input")
        full = _cost_per_token("gpt-4o", "input")
        assert mini < full

    def test_output_more_expensive_than_input(self):
        for model in ("gpt-4o-mini", "gpt-4o"):
            assert _cost_per_token(model, "output") > _cost_per_token(model, "input")

    def test_unknown_model_falls_back_to_mini(self):
        unknown = _cost_per_token("unknown-model-xyz", "input")
        mini = _cost_per_token("gpt-4o-mini", "input")
        assert unknown == mini


class TestEstimateCost:
    def test_stuff_cheaper_than_map_reduce_same_tokens(self):
        tokens = 2000
        model = "gpt-4o-mini"
        stuff = _estimate_cost(SummaryStrategy.STUFF, tokens, model)
        mr = _estimate_cost(SummaryStrategy.MAP_REDUCE, tokens, model)
        assert stuff < mr

    def test_cost_scales_with_tokens(self):
        model = "gpt-4o-mini"
        cost_1k = _estimate_cost(SummaryStrategy.STUFF, 1000, model)
        cost_2k = _estimate_cost(SummaryStrategy.STUFF, 2000, model)
        assert cost_2k == pytest.approx(cost_1k * 2)

    def test_non_negative(self):
        assert _estimate_cost(SummaryStrategy.REFINE, 0, "gpt-4o-mini") >= 0.0


# ── Markdown formatting ───────────────────────────────────────────────────────


class TestToMarkdown:
    def _schema(self, **kwargs) -> SummarySchema:
        defaults = dict(
            tldr="Short summary.",
            key_points=["Point A", "Point B"],
            action_items=[],
            entities=[],
            citations=[],
        )
        defaults.update(kwargs)
        return SummarySchema(**defaults)

    def test_contains_tldr(self):
        md = _to_markdown(self._schema(tldr="The document is about X."))
        assert "The document is about X." in md

    def test_key_points_rendered_as_bullets(self):
        md = _to_markdown(self._schema(key_points=["Alpha", "Beta"]))
        assert "- Alpha" in md
        assert "- Beta" in md

    def test_action_items_section_absent_when_empty(self):
        md = _to_markdown(self._schema(action_items=[]))
        assert "Action Items" not in md

    def test_action_items_present_when_provided(self):
        md = _to_markdown(self._schema(action_items=["Do this", "Do that"]))
        assert "Action Items" in md
        assert "- Do this" in md

    def test_entities_section_present_when_provided(self):
        md = _to_markdown(self._schema(entities=["Alice", "Acme Corp"]))
        assert "Entities" in md
        assert "- Alice" in md

    def test_summary_heading_always_present(self):
        md = _to_markdown(self._schema())
        assert "## Summary" in md


# ── run_summary integration (all LLM calls mocked) ───────────────────────────


class TestRunSummary:
    def _mock_schema(self) -> SummarySchema:
        return SummarySchema(
            tldr="Mocked TL;DR.",
            key_points=["Point 1"],
            action_items=[],
            entities=[],
            citations=[],
        )

    @pytest.mark.asyncio
    async def test_stuff_strategy_returns_required_keys(self):
        from doc_summarizer.services import summarization_service

        summary = _make_summary(strategy="stuff")
        chunks = _make_chunks(2, tokens_each=100)
        mock_schema = self._mock_schema()

        with (
            patch.object(
                summarization_service,
                "_build_llm",
                return_value=MagicMock(
                    with_structured_output=MagicMock(
                        return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                    ),
                    with_fallbacks=MagicMock(
                        return_value=MagicMock(
                            with_structured_output=MagicMock(
                                return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                            )
                        )
                    ),
                ),
            ),
            patch("doc_summarizer.services.summarization_service.get_openai_callback") as mock_cb,
        ):
            mock_cb.return_value.__enter__ = MagicMock(return_value=MagicMock(
                prompt_tokens=100, completion_tokens=50
            ))
            mock_cb.return_value.__exit__ = MagicMock(return_value=False)

            result = await summarization_service.run_summary(summary=summary, chunks=chunks)

        for key in ("routing_decision", "content_md", "structured", "token_in", "token_out", "cost_usd", "latency_ms"):
            assert key in result

    @pytest.mark.asyncio
    async def test_routing_decision_reflects_explicit_strategy(self):
        from doc_summarizer.services import summarization_service

        summary = _make_summary(strategy="map_reduce")
        chunks = _make_chunks(3, tokens_each=200)
        mock_schema = self._mock_schema()

        with (
            patch.object(
                summarization_service, "_build_llm",
                return_value=MagicMock(
                    with_structured_output=MagicMock(
                        return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                    ),
                    with_fallbacks=MagicMock(return_value=MagicMock(
                        with_structured_output=MagicMock(
                            return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                        )
                    )),
                    abatch=AsyncMock(return_value=["summary 1", "summary 2", "summary 3"]),
                ),
            ),
            patch("doc_summarizer.services.summarization_service.get_openai_callback") as mock_cb,
        ):
            mock_cb.return_value.__enter__ = MagicMock(return_value=MagicMock(
                prompt_tokens=200, completion_tokens=80
            ))
            mock_cb.return_value.__exit__ = MagicMock(return_value=False)

            result = await summarization_service.run_summary(summary=summary, chunks=chunks)

        assert result["routing_decision"]["chosen_strategy"] == "map_reduce"
        assert "user_override=map_reduce" in result["routing_decision"]["overrides_applied"]

    @pytest.mark.asyncio
    async def test_content_md_is_non_empty_string(self):
        from doc_summarizer.services import summarization_service

        summary = _make_summary(strategy="stuff")
        chunks = _make_chunks(1, tokens_each=50)
        mock_schema = self._mock_schema()

        with (
            patch.object(
                summarization_service, "_build_llm",
                return_value=MagicMock(
                    with_structured_output=MagicMock(
                        return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                    ),
                    with_fallbacks=MagicMock(return_value=MagicMock(
                        with_structured_output=MagicMock(
                            return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                        )
                    )),
                ),
            ),
            patch("doc_summarizer.services.summarization_service.get_openai_callback") as mock_cb,
        ):
            mock_cb.return_value.__enter__ = MagicMock(return_value=MagicMock(
                prompt_tokens=50, completion_tokens=20
            ))
            mock_cb.return_value.__exit__ = MagicMock(return_value=False)

            result = await summarization_service.run_summary(summary=summary, chunks=chunks)

        assert isinstance(result["content_md"], str)
        assert len(result["content_md"]) > 0

    @pytest.mark.asyncio
    async def test_latency_ms_non_negative(self):
        from doc_summarizer.services import summarization_service

        summary = _make_summary(strategy="stuff")
        chunks = _make_chunks(1, tokens_each=50)
        mock_schema = self._mock_schema()

        with (
            patch.object(
                summarization_service, "_build_llm",
                return_value=MagicMock(
                    with_structured_output=MagicMock(
                        return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                    ),
                    with_fallbacks=MagicMock(return_value=MagicMock(
                        with_structured_output=MagicMock(
                            return_value=AsyncMock(ainvoke=AsyncMock(return_value=mock_schema))
                        )
                    )),
                ),
            ),
            patch("doc_summarizer.services.summarization_service.get_openai_callback") as mock_cb,
        ):
            mock_cb.return_value.__enter__ = MagicMock(return_value=MagicMock(
                prompt_tokens=50, completion_tokens=20
            ))
            mock_cb.return_value.__exit__ = MagicMock(return_value=False)

            result = await summarization_service.run_summary(summary=summary, chunks=chunks)

        assert result["latency_ms"] >= 0
