"""LLM client for AI-powered decision trace explanations."""

import json
from typing import Any, Optional

import structlog

from app.config import get_settings
from app.core.exceptions import ExplanationError

logger = structlog.get_logger(__name__)


class LLMClient:
    """Wraps the OpenAI SDK for generating decision trace explanations."""

    def __init__(self):
        self.settings = get_settings()
        self._client = None

    @property
    def client(self):
        """Lazy-initialize the OpenAI client."""
        if self._client is None:
            if not self.settings.openai_api_key:
                raise ExplanationError("OPENAI_API_KEY is not configured")
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def _build_instructions(self, trace: dict[str, Any]) -> str:
        """Build stable high-priority instructions for GPT-5.4."""
        action = str(trace.get("order", {}).get("action", trace.get("action", "hold"))).lower()
        trace_type = str(trace.get("trace_type", "decision")).lower()
        if action == "sell" or trace_type == "exit":
            return """You are a quantitative trading research assistant explaining one exit trace from a systematic trading backtest.

Rules:
- Use only the provided decision trace. Do not invent hidden rules, market context, or missing values.
- Focus on why the position was exited now, not why it was originally entered.
- Explain the causal chain from exit trigger, gate outcomes, stop/target/session-close logic, and fill details to the final sell action.
- Use exact trigger names, exit reasons, and numeric values when they are present.
- If an important detail is missing, say that it is missing instead of guessing.
- Keep the explanation compact, technically precise, and useful to a quantitative researcher.
- Return Markdown only.
- Do not repeat the same point in the summary and bullets.
- Mention realized PnL, slippage, or commission only when they materially affected the exit outcome.
- Do not describe the sell as a fresh bearish entry unless the trace explicitly says that.
- Do not use tables.
- Do not add a concluding paragraph or recap after the bullets.

Output format:
- Use a `## Decision` heading followed by one short paragraph of at most 2 sentences.
- Then use a `## Key Drivers` heading with exactly 3 or 4 concise bullets.
- At least one bullet must identify the direct exit trigger, such as `primary`, `stop_loss`, `session_close`, or another explicit reason."""

        return """You are a quantitative trading research assistant explaining one decision trace from a systematic trading backtest.

Rules:
- Use only the provided decision trace. Do not invent hidden rules, market context, or missing values.
- Explain the causal chain from gate outcomes and indicator values to the final action.
- Use exact gate names and numeric values when they are present.
- If an important detail is missing, say that it is missing instead of guessing.
- Keep the explanation compact, technically precise, and useful to a quantitative researcher.
- Return Markdown only.
- Do not repeat the same point in the summary and bullets.
- If the action was blocked or held because of a failed gate, name that decisive gate first.
- Mention portfolio, risk, or sizing only when they materially changed the outcome.
- Do not use tables.
- Do not add a concluding paragraph or recap after the bullets.

Output format:
- Use a `## Decision` heading followed by one short paragraph of at most 2 sentences.
- Then use a `## Key Drivers` heading with exactly 3 or 4 concise bullets.
- If indicators or portfolio/risk context did not matter, say that explicitly in one bullet instead of inventing extra detail."""

    def _format_gates(self, gates: list[dict[str, Any]]) -> str:
        """Format gate results into a readable string."""
        lines = []
        for gate in gates:
            status = "PASS" if gate.get("passed") else "FAIL"
            name = gate.get("gate_name", "unknown")
            reason = gate.get("reason", "")
            value = gate.get("value")
            threshold = gate.get("threshold")

            line = f"  [{status}] {name}: {reason}"
            if value is not None:
                line += f" (value={value}"
                if threshold is not None:
                    line += f", threshold={threshold}"
                line += ")"
            lines.append(line)
        return "\n".join(lines)

    def _format_indicators(self, indicators: dict[str, float]) -> str:
        """Format indicator values into a readable string."""
        if not indicators:
            return "  (no indicators)"
        return "\n".join(f"  {k}: {v:.6f}" for k, v in indicators.items())

    def _format_portfolio_state(self, state: dict[str, float]) -> str:
        """Format portfolio state into a readable string."""
        if not state:
            return "  (no state)"
        return "\n".join(f"  {k}: {v:,.2f}" for k, v in state.items())

    def _build_input(self, trace: dict[str, Any]) -> str:
        """Build the user input payload from a decision trace."""
        action = trace.get("order", {}).get("action", "hold")
        date = trace.get("date", "unknown")
        symbol = trace.get("symbol", "unknown")

        gates_formatted = self._format_gates(trace.get("gates", []))
        indicators_formatted = self._format_indicators(trace.get("indicators", {}))
        portfolio_formatted = self._format_portfolio_state(trace.get("portfolio_state", {}))

        order = trace.get("order", {})
        order_summary = (
            f"Action: {order.get('action', 'N/A')}, "
            f"Quantity: {order.get('quantity', 'N/A')}, "
            f"Price: {order.get('price', 'N/A')}, "
            f"Fill Price: {order.get('fill_price', 'N/A')}, "
            f"Slippage: {order.get('slippage', 'N/A')}, "
            f"Commission: {order.get('commission', 'N/A')}"
        )

        if order.get("blocked_by"):
            order_summary += f", Blocked By: {order['blocked_by']}"

        metadata_summary = json.dumps(trace.get("metadata", {}), default=str)

        return f"""Decision trace to explain

Symbol: {symbol}
Date: {date}
Final action: {action}
Trace type: {trace.get("trace_type", "decision")}
Bar data: O={trace.get('bar_open', 'N/A')} H={trace.get('bar_high', 'N/A')} L={trace.get('bar_low', 'N/A')} C={trace.get('bar_close', 'N/A')} V={trace.get('bar_volume', 'N/A')}

Indicator values:
{indicators_formatted}

Gate results:
{gates_formatted}

Order decision:
{order_summary}

Portfolio state at the time of decision:
{portfolio_formatted}

Trace metadata:
{metadata_summary}

Task:
Explain why the strategy took the final action for this symbol on this date, with emphasis on gate outcomes, indicators, and any risk or sizing constraints that materially changed the decision."""

    async def explain_decision_trace(self, trace: dict[str, Any]) -> str:
        """
        Build a structured prompt from the trace and call OpenAI.
        Returns a human-readable explanation of why the strategy
        did or did not trade on this date.
        """
        try:
            response = await self.client.responses.create(
                model=self.settings.openai_model,
                instructions=self._build_instructions(trace),
                input=self._build_input(trace),
                reasoning={"effort": self.settings.openai_reasoning_effort},
                text={"verbosity": self.settings.openai_text_verbosity},
                max_output_tokens=self.settings.openai_max_output_tokens,
            )

            explanation = (response.output_text or "").strip()
            if not explanation:
                raise ExplanationError("OpenAI returned no explanation text")

            usage = getattr(response, "usage", None)
            input_tokens = getattr(usage, "input_tokens", None)
            output_tokens = getattr(usage, "output_tokens", None)
            logger.info(
                "explanation_generated",
                symbol=trace.get("symbol"),
                date=str(trace.get("date")),
                model=self.settings.openai_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            return explanation

        except ExplanationError:
            raise
        except Exception as e:
            logger.error("explanation_failed", error=str(e))
            raise ExplanationError(f"Failed to generate explanation: {str(e)}")


_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Get the singleton LLMClient instance."""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
