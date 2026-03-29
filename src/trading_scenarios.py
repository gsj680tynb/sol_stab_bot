from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
import json
import logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

@dataclass
class Action:
    kind: str
    pair: str
    amountA: Optional[float] = None
    amountB: Optional[float] = None
    amountIn: Optional[float] = None
    minOut: Optional[float] = None
    amountOut: Optional[float] = None

@dataclass
class Scenario:
    id: str
    name: str
    enabled: bool
    actions: List[Action]
    schedule: Dict[str, Any]


def parse_action(a: dict) -> Action:
    return Action(
        kind=a.get("kind"),
        pair=a.get("pair"),
        amountA=a.get("amountA"),
        amountB=a.get("amountB"),
        amountIn=a.get("amountIn"),
        minOut=a.get("minOut"),
        amountOut=a.get("amountOut"),
    )

def parse_scenario(d: dict) -> Scenario:
    actions = [parse_action(x) for x in d.get("actions", [])]
    return Scenario(
        id=d.get("id"),
        name=d.get("name"),
        enabled=d.get("enabled", True),
        actions=actions,
        schedule=d.get("schedule", {}),
    )

def execute_action(action: Action, context: Dict[str, Any]) -> Dict[str, Any]:
    """Dry-run execution: log the intended action and return a summary dict."""
    logger.info("[DRY-RUN] Executing action", action=action)
    return {
        "action_kind": action.kind,
        "pair": action.pair,
        "planned": True,
        "details": {
            "amountIn": action.amountIn,
            "amountA": action.amountA,
            "amountB": action.amountB,
            "minOut": action.minOut,
            "amountOut": action.amountOut,
        },
        "status": "dry-run",
    }

def run_scenario(scenario: Scenario, context: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not scenario.enabled:
        logger.info("Scenario is disabled, skipping", id=scenario.id)
        return []
    logger.info("Running scenario", id=scenario.id, name=scenario.name)
    results: List[Dict[str, Any]] = []
    for act in scenario.actions:
        res = execute_action(act, context)
        results.append(res)
    return results

# Helper to load scenarios from a JSON file path (Phase 1 convenience)
def load_scenarios_from_file(path: str) -> List[Scenario]:
    with open(path, 'r') as f:
        data = json.load(f)
    return [parse_scenario(s) for s in data]
