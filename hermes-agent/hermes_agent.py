#!/usr/bin/env python3
"""
Hermes Agent Lite — Original recreation of core Hermes concepts.
A local-first, memory-persistent, safe-by-design autonomous agent framework.
Designed to grow with the user through dynamic tool addition and project memory.

This is original code, not derived from upstream. It prioritizes the patterns
highlighted in hermes-agent-rebase-helper (file safety, security) and
coding-engineer best practices (modularity, review gates, LLM-agnostic design).

Run: python hermes_agent.py --interactive
Or import as library.
"""

from __future__ import annotations
import json
import os
import subprocess
import sys
import shlex
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import argparse

from file_safety import FileSafety


# =============================================================================
# HERMES AGENT CORE
# =============================================================================

class HermesAgent:
    """
    The agent that grows with you.
    - Persistent memory (projects, skills, summaries)
    - Extensible tool registry with safety
    - Meta-tool for self-extension
    - LLM-agnostic design
    """

    def __init__(self, home_dir: str = "~/.hermes", llm_fn: Optional[Callable] = None):
        self.home = Path(home_dir).expanduser()
        self.home.mkdir(parents=True, exist_ok=True)
        self.memory_file = self.home / "memory.json"
        self.safety = FileSafety(self.home)
        self.llm_fn = llm_fn  # User-supplied: def llm_fn(messages, tools_schema=None) -> dict
        self.tools: Dict[str, Dict[str, Any]] = {}
        self.memory: Dict[str, Any] = {
            "created": datetime.now().isoformat(),
            "projects": [],
            "learned_skills": [],
            "conversation_summaries": [],
            "custom_tools": {},
            "preferences": {"location": "Raleigh-Durham NC area", "family_focus": True}
        }
        self._load_memory()
        self._register_core_tools()

    def _load_memory(self):
        if self.memory_file.exists():
            try:
                with open(self.memory_file, "r") as f:
                    loaded = json.load(f)
                    self.memory.update(loaded)
            except Exception as e:
                print(f"[WARN] Could not load memory: {e}. Starting fresh.")

    def _save_memory(self):
        try:
            with open(self.memory_file, "w") as f:
                json.dump(self.memory, f, indent=2, default=str)
        except Exception as e:
            print(f"[ERROR] Failed to save memory: {e}")

    def _register_core_tools(self):
        """Register the essential built-in tools."""
        self.register_tool(
            name="safe_shell",
            func=self._tool_safe_shell,
            description="Execute a shell command safely. Only allowlisted or explicitly approved commands run.",
            schema={"command": {"type": "str", "description": "The shell command to run"}}
        )
        self.register_tool(
            name="safe_read_file",
            func=self._tool_safe_read,
            description="Read a text file with safety checks (blocks sensitive paths).",
            schema={"path": {"type": "str", "description": "Absolute or relative path to file"}}
        )
        self.register_tool(
            name="safe_write_file",
            func=self._tool_safe_write,
            description="Write content to a file with safety checks and overwrite confirmation.",
            schema={
                "path": {"type": "str"},
                "content": {"type": "str"},
                "overwrite": {"type": "bool", "default": False}
            }
        )
        self.register_tool(
            name="list_dir",
            func=self._tool_list_dir,
            description="List directory contents safely.",
            schema={"path": {"type": "str", "description": "Directory path (defaults to home)"}}
        )
        self.register_tool(
            name="propose_new_tool",
            func=self._tool_propose_new_tool,
            description="Describe a new capability. The agent will generate Python code for a new tool you can register. This is how the agent grows.",
            schema={"description": {"type": "str", "description": "What should the new tool do? Be specific."}}
        )
        self.register_tool(
            name="remember_project",
            func=self._tool_remember_project,
            description="Store information about a project or task so the agent remembers it across sessions.",
            schema={"name": {"type": "str"}, "details": {"type": "str"}}
        )

    def register_tool(self, name: str, func: Callable, description: str, schema: Dict):
        """Add or override a tool. Tools are stored in memory for persistence."""
        self.tools[name] = {
            "func": func,
            "description": description,
            "schema": schema
        }
        # Persist custom tools metadata
        if name not in ["safe_shell", "safe_read_file", "safe_write_file", "list_dir", "propose_new_tool", "remember_project"]:
            self.memory.setdefault("custom_tools", {})[name] = {
                "description": description,
                "schema": schema
            }
            self._save_memory()

    def get_tools_schema(self) -> List[Dict]:
        """Return tool schemas in a format suitable for LLM tool-calling."""
        return [
            {
                "name": name,
                "description": t["description"],
                "parameters": {"type": "object", "properties": t["schema"]}
            }
            for name, t in self.tools.items()
        ]

    # --- Tool Implementations ---

    def _tool_safe_shell(self, command: str) -> str:
        safe, reason = self.safety.is_safe_shell_command(command)
        if not safe:
            if self.safety.request_approval("Run shell command", f"{command}\nReason for caution: {reason}"):
                pass
            else:
                return f"[BLOCKED] Command not approved: {reason}"
        try:
            result = subprocess.run(
                shlex.split(command), 
                capture_output=True, 
                text=True, 
                timeout=30,
                cwd=self.home
            )
            output = result.stdout + result.stderr
            return output[:2000] if output else "[No output]"
        except Exception as e:
            return f"[ERROR] {str(e)}"

    def _tool_safe_read(self, path: str) -> str:
        try:
            p = self.safety.validate_path(path, "read")
            if not p.exists():
                return f"[ERROR] File not found: {p}"
            if p.stat().st_size > 1_000_000:
                return "[ERROR] File too large (>1MB). Use head or grep instead."
            return p.read_text(encoding="utf-8", errors="replace")[:5000]
        except PermissionError as e:
            return f"[SAFETY DENY] {e}"
        except Exception as e:
            return f"[ERROR] {e}"

    def _tool_safe_write(self, path: str, content: str, overwrite: bool = False) -> str:
        try:
            p = self.safety.validate_path(path, "write")
            if p.exists() and not overwrite:
                if not self.safety.request_approval("Overwrite file", str(p)):
                    return "[CANCELLED] Overwrite not approved."
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return f"[SUCCESS] Wrote {len(content)} chars to {p}"
        except PermissionError as e:
            return f"[SAFETY DENY] {e}"
        except Exception as e:
            return f"[ERROR] {e}"

    def _tool_list_dir(self, path: str = "") -> str:
        try:
            target = Path(path).expanduser() if path else self.home
            target = self.safety.validate_path(str(target), "read")
            if not target.is_dir():
                return f"[ERROR] Not a directory: {target}"
            items = []
            for item in sorted(target.iterdir())[:50]:
                prefix = "[DIR] " if item.is_dir() else "[FILE] "
                items.append(prefix + item.name)
            return "\n".join(items) or "[Empty directory]"
        except Exception as e:
            return f"[ERROR] {e}"

    def _tool_propose_new_tool(self, description: str) -> str:
        """Meta-tool: Uses LLM (if available) to generate a new tool implementation."""
        if not self.llm_fn:
            return ("[INFO] No LLM connected. Example new tool code would be generated here.\n"
                    "In real use, connect an LLM that can write Python and I will propose "
                    "a complete @register_tool compatible function.")

        prompt = f"""You are an expert Python engineer helping extend a Hermes-style agent.
Generate a complete, safe, self-contained Python function for a new tool based on this request:
"{description}"

Requirements:
- Function name should be snake_case starting with _tool_
- Accept **kwargs or explicit parameters matching a simple schema
- Return a string result (success message or data)
- Include basic error handling
- Be security-conscious (no blind execution unless using existing safe_shell)
- Output ONLY the function code + a short registration example. No extra explanation.

Example structure:
def _tool_my_new_thing(self, arg1: str) -> str:
    ...
"""
        try:
            # Simple single-turn call
            response = self.llm_fn([{"role": "user", "content": prompt}])
            code = response.get("content", str(response))
            return f"[PROPOSED NEW TOOL]\n{code}\n\nTo activate: Copy the function into your code and call agent.register_tool(...)"
        except Exception as e:
            return f"[ERROR generating proposal] {e}. Try again with a more specific description."

    def _tool_remember_project(self, name: str, details: str) -> str:
        proj = {"name": name, "details": details, "timestamp": datetime.now().isoformat()}
        self.memory.setdefault("projects", []).append(proj)
        self._save_memory()
        return f"[MEMORY] Project '{name}' saved. Agent will remember this across sessions."

    # --- Main Agent Loop & Interface ---

    def run(self, user_input: str, llm_fn: Optional[Callable] = None) -> str:
        """
        High-level entry point. In full agent mode this would do:
        1. Add user message to context
        2. LLM decides to use tool(s) or answer directly
        3. Execute approved tools
        4. Summarize / remember / respond
        """
        if llm_fn:
            self.llm_fn = llm_fn

        # For this lite version we provide a transparent demo loop.
        # In production you would implement a full ReAct / tool-calling loop here.
        print(f"\n[Hermes] Received task: {user_input}")
        print("[Hermes] (Lite mode — full ReAct loop would use LLM to pick tools iteratively)")

        # Simple heuristic demo: if user mentions file/project/memory, suggest tools
        suggestions = []
        lowered = user_input.lower()
        if any(k in lowered for k in ["file", "read", "write", "directory"]):
            suggestions.append("safe_read_file or list_dir or safe_write_file")
        if any(k in lowered for k in ["run", "shell", "command", "execute"]):
            suggestions.append("safe_shell")
        if any(k in lowered for k in ["remember", "project", "save", "memory"]):
            suggestions.append("remember_project")
        if "new tool" in lowered or "add capability" in lowered:
            suggestions.append("propose_new_tool")

        if suggestions:
            print(f"[Hermes] Suggested tools: {', '.join(suggestions)}")
            print("In a full LLM-powered run, the model would automatically call the right tool(s).")
            print("For now, you can call them directly via agent.safe_shell(...) etc. or implement the LLM step.")

        # Always offer to remember the task
        self.memory.setdefault("conversation_summaries", []).append({
            "timestamp": datetime.now().isoformat(),
            "input": user_input[:200]
        })
        if len(self.memory["conversation_summaries"]) > 20:
            self.memory["conversation_summaries"] = self.memory["conversation_summaries"][-20:]
        self._save_memory()

        return ("[Hermes] Task noted and memory updated. "
                "Connect a real LLM via the llm_fn parameter for autonomous tool selection and multi-step reasoning. "
                "Try the interactive demo for a guided experience.")

    def interactive(self):
        """Simple REPL for testing the agent and its safety/tools."""
        print("=== Hermes Agent Lite — Interactive Mode ===")
        print("Type natural language tasks or 'tools' to list available tools.")
        print("Type 'quit' or 'exit' to leave. Memory persists in ~/.hermes/memory.json")
        print("Example: 'Remember my family schedule project near NCCU'")
        print()

        while True:
            try:
                user = input("You> ").strip()
                if not user or user.lower() in ("quit", "exit", "q"):
                    print("Hermes> Goodbye. Your memory and custom tools have been saved.")
                    break
                if user.lower() == "tools":
                    for name, t in self.tools.items():
                        print(f"  • {name}: {t['description']}")
                    continue
                if user.lower().startswith("run "):
                    # Direct tool execution for demo
                    parts = shlex.split(user[4:])
                    tool_name = parts[0]
                    if tool_name in self.tools:
                        args = {}
                        # naive parsing for demo; real version uses LLM structured output
                        for i in range(1, len(parts), 2):
                            if i+1 < len(parts):
                                args[parts[i].lstrip("-")] = parts[i+1]
                        result = self.tools[tool_name]["func"](**args)
                        print(f"Hermes> {result}")
                    else:
                        print(f"Hermes> Unknown tool: {tool_name}")
                    continue

                # Default: treat as high-level task
                response = self.run(user)
                print(f"Hermes> {response}")

                # Bonus: auto-suggest using propose_new_tool for growth-oriented requests
                if "create" in user.lower() or "build" in user.lower() or "new" in user.lower():
                    print("\n[Hermes] Growth opportunity detected. Would you like me to propose a new tool for this?")
            except KeyboardInterrupt:
                print("\nHermes> Interrupted. Memory saved.")
                break
            except Exception as e:
                print(f"[ERROR] {e}")


def main():
    parser = argparse.ArgumentParser(description="Hermes Agent Lite — local autonomous agent")
    parser.add_argument("--interactive", "-i", action="store_true", help="Launch interactive REPL demo")
    parser.add_argument("--home", default="~/.hermes", help="Agent home directory for memory and safety root")
    args = parser.parse_args()

    agent = HermesAgent(home_dir=args.home)

    if args.interactive:
        agent.interactive()
    else:
        print("Hermes Agent Lite initialized.")
        print(f"Memory location: {agent.memory_file}")
        print("Available tools:", list(agent.tools.keys()))
        print("\nRun with --interactive for demo mode, or import and use programmatically with your LLM.")


if __name__ == "__main__":
    main()
