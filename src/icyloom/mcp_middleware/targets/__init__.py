#!/usr/bin/env python3
"""Icy-Loom multi-agent MCP installer/detector.

Reads the ``targets/`` directory (one JSON file per agent) and:
  1. Lists all registered agents.
  2. Detects which agents are already configured on the host.
  3. Writes/updates each agent's MCP configuration in the registry.

Usage:
    python -m icyloom.mcp_middleware.targets --list
    python -m icyloom.mcp_middleware.targets --configure
    python -m icyloom.mcp_middleware.targets --detect
"""

from __future__ import annotations

import json
import os
import sys
import subprocess
from pathlib import Path

# Resolve the targets directory relative to this module's package.
_HERE = Path(__file__).resolve().parent.parent.parent  # .../icyloom
_TARGETS_DIR = _HERE / "src" / "icyloom" / "mcp_middleware" / "targets"
_REGISTRY_PATH = _HERE / "src" / "icyloom" / "icysqlitedb"  # will use db

CONFIG_SCHEMA = {
    "type": "object",
    "properties": {
        "server_name": {"type": "string"},
        "transport": {"enum": ["stdio", "sse", "websocket"]},
        "commands": {"type": "object"},
        "tools": {"type": "array", "items": {"type": "string"}},
        "capabilities": {"type": "array", "items": {"type": "string"}},
        "detector_config": {"type": "object"},
    },
    "required": ["server_name", "transport", "commands"],
}


def list_agents() -> list[dict]:
    """Return a list of agent configs found in targets/."""
    if not _TARGETS_DIR.is_dir():
        return []
    agents = []
    for f in sorted(_TARGETS_DIR.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if CONFIG_SCHEMA.get("properties", {}).get("server_name"):  # simple guard
                data["_source_file"] = f.name
                agents.append(data)
        except (json.JSONDecodeError, KeyError):
            # Skip malformed files but log
            pass
    return agents


def detect_agent(tool_name: str) -> bool:
    """Check if a given agent's tool is available on the system."""
    try:
        result = subprocess.run(
            ["which", tool_name], capture_output=True, text=True
        )
        return result.returncode == 0
    except Exception:
        return False


def detect_all() -> list[dict]:
    """Detect which agents are installed on this system."""
    agents = list_agents()
    for agent in agents:
        tools = agent.get("mcp_config", {}).get("tools", [])
        agent["_installed"] = any(detect_agent(t) for t in tools)
        # also check installer commands as fallback
        cmds = agent.get("mcp_config", {}).get("commands", {})
        for cmd_name in cmds:
            if detect_agent(cmd_name):
                agent["_installed"] = True
    return agents


def write_mcp_config(agent: dict, target_path: Path | None = None) -> Path:
    """Write the agent's MCP config to the registry/database.

    In this simple implementation we write a JSON file under
    ``src/icyloom/mcp_middleware/registry/agent_configs/``.
    """
    if target_path is None:
        target_path = (
            _HERE
            / "src"
            / "icyloom"
            / "mcp_middleware"
            / "agent_configs"
            / f"{agent['agent'].lower().replace(' ', '-')}.json"
        )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep only the MCP-relevant fields
    mcp_data = {
        "server_name": agent["mcp_config"]["server_name"],
        "transport": agent["mcp_config"]["transport"],
        "commands": agent["mcp_config"]["commands"],
        "tools": agent["mcp_config"].get("tools", []),
        "capabilities": agent["mcp_config"].get("capabilities", []),
        "detector_config": agent.get("detector_config", {}),
    }
    target_path.write_text(
        json.dumps(mcp_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return target_path


def configure_all() -> dict:
    """Detect and write MCP config for all known agents."""
    agents = detect_all()
    results = {"listed": len(agents), "configured": 0, "skipped": 0, "errors": []}

    for agent in agents:
        try:
            written = write_mcp_config(agent)
            results["configured"] += 1
            print(f"  ✓ Configured {agent['agent']} -> {written}")
        except Exception as exc:  # pylint: disable=broad-except
            results["errors"].append(f"{agent['agent']}: {exc}")
            results["skipped"] += 1
            print(f"  ✗ Failed {agent['agent']}: {exc}")

    return results


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m icyloom.mcp_middleware.targets --list | --configure | --detect")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "--list":
        agents = list_agents()
        if not agents:
            print("No agents found in targets/")
            sys.exit(0)
        for a in agents:
            installed = a.get("_installed", False)
            print(f"  {a['agent']} (source: {a.get('_source_file')}, installed={installed})")

    elif cmd == "--configure":
        results = configure_all()
        print(f"\nSummary: {results['listed']} listed, {results['configured']} configured, "
              f"{results['skipped']} skipped, {len(results['errors'])} errors")

    elif cmd == "--detect":
        agents = detect_all()
        if not agents:
            print("No agents to detect")
            sys.exit(0)
        for a in agents:
            print(f"  {a['agent']}: installed={a.get('_installed', False)}")

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()