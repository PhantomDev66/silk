"""Flow engine for automated web interactions defined in YAML."""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from silk.context import Context

logger = logging.getLogger(__name__)


# --- Models for YAML schema validation ---

class AssertRule(BaseModel):
    selector: str | None = None
    count: str | int | None = None  # e.g., "> 0", "== 1", 5
    text: str | None = None  # regex or plain text
    contains: str | None = None


class FillStep(BaseModel):
    selector: str
    value: str


class FlowStep(BaseModel):
    fetch: str | None = None
    fill: FillStep | None = None
    click: str | None = None
    assert_rules: list[AssertRule] | None = Field(default=None, alias="assert")


class FlowDefinition(BaseModel):
    name: str
    context: str = "chrome"
    steps: list[FlowStep]


class FlowResult(BaseModel):
    success: bool
    duration_s: float
    error_message: str | None = None
    step_results: list[dict[str, Any]] = Field(default_factory=list)


# --- Execution Engine ---

class FlowEngine:
    """Executes declarative user flows defined in YAML."""

    def __init__(self, definition: FlowDefinition):
        self.definition = definition

    @classmethod
    def from_yaml(cls, path_or_str: str | Path) -> "FlowEngine":
        """Load a flow from a YAML file or string."""
        if isinstance(path_or_str, Path) or (isinstance(path_or_str, str) and path_or_str.endswith(".yaml")):
            content = Path(path_or_str).read_text()
        else:
            content = str(path_or_str)
            
        data = yaml.safe_load(content)
        definition = FlowDefinition.model_validate(data)
        return cls(definition)

    async def run(self) -> FlowResult:
        """Run the flow sequence."""
        start_time = time.monotonic()
        step_results = []
        
        async with Context(profile=self.definition.context) as ctx:
            for i, step in enumerate(self.definition.steps):
                step_start = time.monotonic()
                try:
                    await self._execute_step(ctx, step)
                    step_duration = time.monotonic() - step_start
                    step_results.append({
                        "index": i,
                        "success": True,
                        "duration_s": step_duration,
                        "action": self._get_action_name(step)
                    })
                except Exception as e:
                    step_duration = time.monotonic() - step_start
                    step_results.append({
                        "index": i,
                        "success": False,
                        "duration_s": step_duration,
                        "action": self._get_action_name(step),
                        "error": str(e)
                    })
                    return FlowResult(
                        success=False,
                        duration_s=time.monotonic() - start_time,
                        error_message=f"Step {i+1} failed: {e}",
                        step_results=step_results
                    )

        return FlowResult(
            success=True,
            duration_s=time.monotonic() - start_time,
            step_results=step_results
        )

    async def _execute_step(self, ctx: Context, step: FlowStep) -> None:
        """Execute a single flow step."""
        if step.fetch:
            # Simple GET
            await ctx.fetch(step.fetch)
            
        elif step.fill:
            # In v0.2, JS interactions are mocked/stubs until Layer 3 (Browser pool) is ready
            # We can parse the last page and attempt a POST if it's a form, but for now we log it.
            logger.info(f"Fill requested for {step.fill.selector} with {step.fill.value}")
            # Placeholder for actual DOM interaction
            
        elif step.click:
            # Same as fill — placeholder for v0.4 JS click
            logger.info(f"Click requested for {step.click}")
            
        if step.assert_rules:
            await self._run_assertions(ctx, step.assert_rules)
            
    async def _run_assertions(self, ctx: Context, rules: list[AssertRule]) -> None:
        """Run assertions against the current page state."""
        # For v0.1/v0.2, assertions check the markdown or raw HTML of the last response
        if not ctx.session.history:
            raise ValueError("Cannot run assertions: No pages fetched yet.")
            
        last_response = ctx.session.history[-1]
        
        for rule in rules:
            if rule.contains:
                if rule.contains not in last_response.text:
                    raise AssertionError(f"Text '{rule.contains}' not found in page.")
            
            # More complex assertions (selectors, counts, regex) require the HTML parser (selectolax)
            # Implemented fully in future iterations when the DOM tree is kept in state.

    def _get_action_name(self, step: FlowStep) -> str:
        """Get a human-readable name for the step action."""
        if step.fetch: return f"fetch {step.fetch}"
        if step.fill: return f"fill {step.fill.selector}"
        if step.click: return f"click {step.click}"
        if step.assert_rules: return "assert"
        return "unknown"
