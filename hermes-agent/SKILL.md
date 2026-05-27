---
name: hermes-agent
description: Hermes-inspired local autonomous agent core. Recreates essential architecture from NousResearch/hermes-agent (persistent memory that grows with projects/skills, safe tool execution with file_safety guards, dynamic skill/tool addition, local-first operation) as a clean, original Python framework. Designed for integration into personal AI setups, home servers, Raspberry Pi agents, or alongside OpenClaw-style local agents. Prioritizes security hardening, modularity, and "agent that grows with you". Activate for building/running custom local agents, prototyping autonomous workflows, or extending Grok skill ecosystem with persistent agent state. LLM-agnostic — plug in your preferred backend (Ollama, Grok API, etc.).
visibility:
  disable-model-invocation: false
  user-invocable: true
  risk_level: medium
  justification: "Agent executes tools including shell and file ops with safety layers; user must review/approve dangerous actions. Not for untrusted environments without supervision."
deterministic_flags:
  repeatable_operations_extracted: |
    File safety validation, memory load/save (JSON), core tool registration, and path guards are deterministic and extracted to hermes_agent.py and file_safety.py for zero-token reuse.
  ai_judgment_only:
    - "LLM-driven planning, tool selection, new skill code generation, and high-level reasoning steps"
composability:
  duplication_notes: "Core patterns align with hermes-agent-rebase-helper security priorities and coding-engineer agent patterns. No duplication of automation-core or aether; this is the agent runtime layer."
  extraction_recommendation: "If agent loop or tool patterns appear in 3+ future skills, extract shared agent-core module."
last_audited: "2026-05-27"
changelog_link: "references/changelog.md"
---

# Hermes Agent (Lite/Core Recreation)

This skill provides a self-contained, original implementation of core Hermes agent concepts using clean Python code. It is **not** a clone or derivative of the upstream repo but a re-creation focused on the most valuable parts for local, personal, and Grok-integrated use cases: growing memory, safe-by-design tools, and the ability to extend itself.

## Architecture Overview
- **HermesAgent**: Main class managing memory, tool registry, and execution loop.
- **FileSafety**: Hardened guards (inspired by upstream file_safety.py patterns) — deny lists for secrets, path traversal prevention, approval prompts for risky ops.
- **Memory**: JSON-backed persistence for projects, learned skills, conversation summaries, custom tools. Grows automatically.
- **Tools**: Extensible registry. Core tools included; meta-tool for proposing new tools/skills (LLM generates code stub).
- **LLM Integration**: Abstract — you supply a `chat_fn(messages, tools_schema) -> dict` that returns tool calls or final answer. Works with any OpenAI-compatible endpoint or local model.
- **Safety First**: Every file/shell op validated. Dangerous commands require explicit user approval in interactive mode.

## Quick Start (Standalone)
```bash
cd /home/workdir/.grok/skills/hermes-agent
python hermes_agent.py --interactive
```
Follow prompts. In interactive mode the agent demonstrates tool use and memory growth. For full power, implement the LLM callback (see examples/).

## Using as a Grok Skill / Library
```python
from hermes_agent import HermesAgent, FileSafety

agent = HermesAgent(home_dir="~/.my-hermes")
agent.register_tool(...)  # add your own

# Example with stub LLM (replace with real call to Grok/Ollama)
def my_llm(messages, tools=None):
    # TODO: Call your LLM here. Return {"role": "assistant", "content": "..."} or tool call format
    return {"role": "assistant", "content": "I would call a tool here in real use."}

result = agent.run("Help me organize my local projects and remember my NCCU-area family schedule preferences", llm_fn=my_llm)
print(result)
```

## Core Components
- `hermes_agent.py`: Full agent implementation + CLI.
- `file_safety.py`: Reusable security module (can be imported by other skills needing hardened file ops).
- `examples/`: Example LLM wiring (Ollama, xAI Grok API) and sample agent sessions.
- `references/`: Extended docs, schemas, security checklist.

## Security & Best Practices
- Never run un-reviewed on production systems with real secrets.
- The deny lists in FileSafety cover common sensitive patterns (`.env`, `tokens/`, `*.pem`, `mcp-tokens`, webhook secrets, control-plane paths). Customize in `file_safety.py`.
- All shell execution goes through safe wrapper; prefer allow-list approach for commands.
- For autonomous use, combine with `ecosystem-monitor-alerts` or `automation-core` for health checks.
- This recreation deliberately stays smaller and more focused than full Hermes to remain maintainable and auditable.

## Extending the Agent ("It Grows With You")
Use the built-in `propose_new_tool` meta-tool. Describe what you want the new tool to do; the agent (via your LLM) will output a ready-to-paste Python function + registration code. You can then approve and `register_tool` it permanently into the agent's memory.

## Recommended Composition
- Pair with `coding-engineer` + `objective-reviewer` + `audit-fix` when iterating on agent code or new tools.
- Use `google-drive-reorganizer` or `semantic-drive-intelligence` for memory-augmented file agents.
- For production local deployment: Run under Railway or systemd with Google Fiber home server as user has explored.

## Limitations of v0.1 (This Recreation)
- No built-in MCP server catalog or multi-platform installers (those are upstream Hermes strengths).
- No native Discord/Telegram reachability (add via custom tools if needed).
- LLM reasoning quality depends entirely on the backend you connect.
- Full production hardening (sandboxing, resource limits) left to user environment (Docker, Firejail, etc.).

Run `python hermes_agent.py --help` for CLI options. Read the source in `hermes_agent.py` and `file_safety.py` for implementation details and extension points. All code is original and designed for easy auditing and customization.

**Next step after loading this skill**: Try the interactive demo, then wire your preferred LLM and start giving the agent real local tasks (project organization, schedule memory, custom automation). It will remember and grow.
