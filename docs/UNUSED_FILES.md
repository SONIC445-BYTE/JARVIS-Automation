# Code that is built but never started

Made on 23 Dec 2026 by following every import from the programs that really start (`jarvis.py`, its launcher, the first-run setup, the Windows service, the phone setup, the picture reader). **100 files, about 14,237 lines, are never reached.** **The 44 files below were removed on 23 Dec 2026, on the owner's yes**, with two tests that only tested them (`test_followup_execution.py`, `test_followup_negative.py`). The full test runs passed without them. To bring one back: `git checkout 4f8c9a01 -- <file>`.

## Removed

44 files, about 8,918 lines. Nothing starts them and most have no tests. Nearly all are pieces of the first design ("brain", "planner", "executor"), whose jobs are done today by the router, the action engine, the skills and the agent loop. Keeping them costs reading time, and an old unsafe path could be connected again by mistake. 

| Part (only the files named below) | Files | Lines | Has tests |
|---|---|---|---|
| `AgentCore/agent_brain` | 1 | 487 | no |
| `AgentCore/intent_parser` | 1 | 441 | no |
| `AgentCore/ui_agent` | 5 | 441 | yes |
| `AgentCore/intent_planner` | 1 | 432 | no |
| `AgentCore/action_executor` | 1 | 428 | no |
| `AgentCore/task_planner` | 1 | 352 | no |
| `AgentCore/policy_manager` | 1 | 338 | no |
| `AgentCore/task_graph` | 1 | 338 | no |
| `AgentCore/session_manager` | 1 | 334 | no |
| `AgentCore/ui_inspector` | 1 | 331 | no |
| `AgentCore/audit_log` | 1 | 307 | no |
| `AgentCore/permission_engine` | 1 | 301 | no |
| `AgentCore/validation_engine` | 1 | 286 | no |
| `AgentCore/self_reflection` | 1 | 283 | no |
| `AgentCore/task_api` | 1 | 281 | no |
| `AgentCore/optimizer` | 1 | 274 | no |
| `AgentCore/feedback_engine` | 1 | 271 | no |
| `AgentCore/conversation_loop` | 1 | 267 | no |
| `AgentCore/pattern_engine` | 1 | 265 | no |
| `AgentCore/element_selector` | 1 | 259 | no |
| `AgentCore/working_memory` | 1 | 256 | no |
| `AgentCore/clarifier` | 1 | 231 | no |
| `AgentCore/turn_manager` | 1 | 228 | no |
| `AgentCore/execution_logger` | 1 | 225 | no |
| `AgentCore/llm_command_parser` | 1 | 225 | no |
| `AgentCore/action_recovery` | 1 | 179 | no |
| `AgentCore/planner_adapter` | 1 | 174 | no |
| `AgentCore/checkpoint` | 1 | 133 | no |
| `Features/clap_d` | 1 | 106 | no |
| `Real_Time/google_big` | 1 | 98 | no |
| `AgentCore/web_search` | 1 | 65 | no |
| `AgentCore/fact_fetcher` | 1 | 63 | no |
| `Real_Time/google_small` | 1 | 55 | no |
| `Features/clap_with_music` | 1 | 49 | no |
| `AgentCore/level6` | 1 | 43 | no |
| `AgentCore/platform_adapters` | 1 | 38 | no |
| `AgentCore/network_guard` | 1 | 15 | no |
| `Features/get_jokes` | 1 | 8 | no |
| `Features/find_my_ip` | 1 | 6 | no |
| `Features/get_advice` | 1 | 5 | no |

Every file by name, so that nothing beside it is removed (`jarvis.py` uses other files of `ui_agent` and `level6`):

- `AgentCore/action_executor.py`
- `AgentCore/action_recovery.py`
- `AgentCore/agent_brain.py`
- `AgentCore/audit_log.py`
- `AgentCore/checkpoint.py`
- `AgentCore/clarifier.py`
- `AgentCore/conversation_loop.py`
- `AgentCore/element_selector.py`
- `AgentCore/execution_logger.py`
- `AgentCore/fact_fetcher.py`
- `AgentCore/feedback_engine.py`
- `AgentCore/intent_parser.py`
- `AgentCore/intent_planner.py`
- `AgentCore/level6/test_generator.py`
- `AgentCore/llm_command_parser.py`
- `AgentCore/network_guard.py`
- `AgentCore/optimizer.py`
- `AgentCore/pattern_engine.py`
- `AgentCore/permission_engine.py`
- `AgentCore/planner_adapter.py`
- `AgentCore/platform_adapters/base_adapter.py`
- `AgentCore/policy_manager.py`
- `AgentCore/self_reflection.py`
- `AgentCore/session_manager.py`
- `AgentCore/task_api.py`
- `AgentCore/task_graph.py`
- `AgentCore/task_planner.py`
- `AgentCore/turn_manager.py`
- `AgentCore/ui_agent/audit_adapters.py`
- `AgentCore/ui_agent/context/ui_context.py`
- `AgentCore/ui_agent/planner/followup_guard.py`
- `AgentCore/ui_agent/selector/fuzzy_matcher.py`
- `AgentCore/ui_agent/selector/selector_dsl.py`
- `AgentCore/ui_inspector.py`
- `AgentCore/validation_engine.py`
- `AgentCore/web_search.py`
- `AgentCore/working_memory.py`
- `Features/clap_d.py`
- `Features/clap_with_music.py`
- `Features/find_my_ip.py`
- `Features/get_advice.py`
- `Features/get_jokes.py`
- `Real_Time/google_big.py`
- `Real_Time/google_small.py`

## Kept

56 files, about 5,319 lines.

| Part | Files | Lines | Why |
|---|---|---|---|
| `AgentCore/privacy_gateway` | 7 | 1612 | Finds patient details in text before anything could leave the PC. Needed the day an online service or a cloud model is connected. |
| `AgentCore/comm_gateway` | 9 | 774 | Older draft of the front door for phone, web and app channels. The phone access of 23 Dec does not use it; join the two when a second channel comes. |
| `AgentCore/code_engine` | 13 | 733 | Parts of the code writer that its main path does not use. Look again when that part is next worked on. |
| `AgentCore/model_scanner` | 4 | 476 | Compares small local AI models on this PC. Useful if the open AI chat is ever turned on. |
| `AgentCore/memory_store` | 1 | 447 | Encrypted storage for what JARVIS remembers. |
| `AgentCore/mode_manager` | 10 | 351 | Quiet, meeting and clinic modes. Part of the later "quiet suggestions" stage. |
| `AgentCore/voice_id` | 1 | 287 | Knowing who is speaking. The plan needs it before hospital writes; the present code was never tested. |
| `WakeService/service_installer` | 1 | 149 | Starting JARVIS with Windows. |
| `AgentCore/session_memory` | 1 | 113 | The part above it for memory across days. |
| `platform_adapters/minimal_adapter_template` | 1 | 67 | Example for writing a new connector. |
| `AgentCore/human_loop` | 1 | 64 | Small and tested. |
| `AgentCore/rollback` | 1 | 56 | Small and tested. |
| `AgentCore/policy` | 1 | 53 | Small and tested. |
| `AgentCore/guards` | 1 | 51 | Small and tested. |
| `AgentCore/safety` | 1 | 39 | Small and tested. |
| `AgentCore/workspace` | 1 | 24 | Small and tested. |
| `AgentCore/monitoring` | 1 | 23 | Small and tested. |
| `platform_adapters/generated` | 1 | 0 | Empty folder for connectors JARVIS writes itself. |

**Limit of this list:** it follows imports written in the code. A file loaded by a name worked out while running would be missed, so before anything is removed the full test runs on Windows must pass without it.
