# AgentCore/platform_adapters/

Holds `base_adapter.py` (the base class of the older "UI agent" adapter
system in `AgentCore/ui_agent/`) and is the folder
`AgentCore/learning_system/adapter_generator.py` writes newly generated
adapters into.

Until the v3.22 cleanup it also held 160 per-platform folders (Netflix,
Tinder, Robinhood, ...) produced by a generator script. They built fake URLs
and were never wired into JARVIS's live voice path. The 11 that had real
logic were ported to the top-level `platform_adapters/` in Phase 2d (see
`docs/adapter_audit.md`); the rest were deleted. All are recoverable from git
history (last present at commit 2c07176b).

The live app connectors are in the top-level `platform_adapters/`.
