"""
Intent Router - Action vs Conversation Classification
=======================================================
Routes commands to appropriate handlers.

Sprint 6: Conversational Intelligence
"""

import re
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from types import SimpleNamespace


_POLITE = r"(?:(?:please|can you|could you|would you|jarvis|hey|ok|okay|now)[\s,]+)*"
_PLAY = re.compile(_POLITE + r"play\s+(\S.*)", re.IGNORECASE | re.DOTALL)
_PLAY_WHERE = re.compile(r"(\S.*?)\s+(?:on|in|from|using|with|through|via)\s+(?:my\s+)?((?:(?!\b(?:on|in|from|using|with|through|via)\b).)+)$",
                         re.IGNORECASE | re.DOTALL)
_CLOSE_A_TAB = re.compile(_POLITE + r"(?:close|quit|exit|shut)\b.*\btabs?\b")
_CLOSE_ONE_TAB = re.compile(_POLITE + r"close (?:(?:this|the|that|my|current|open|one|a)\s+)*(?:(?:google )?chrome\s+|browser\s+)?tab"
                            r"(?:\s+(?:in|on|of)\s+(.+?))?(?:\s+please)?")


class IntentType(Enum):
    """Types of user intent."""
    ACTION = "action"           # Execute something (open, send, search)
    QUESTION = "question"       # Ask for information
    CHAT = "chat"              # Casual conversation
    CONFIRM = "confirm"        # Yes/no response
    ABORT = "abort"            # Cancel/stop
    FOLLOWUP = "followup"      # Related to previous command
    UNKNOWN = "unknown"


@dataclass
class RoutedIntent:
    """Result of intent classification."""
    intent_type: IntentType
    confidence: float
    original_text: str
    processed_text: str
    handler: str  # "action", "llm", "canned"
    extracted_entities: Dict = None
    
    def __post_init__(self):
        if self.extracted_entities is None:
            self.extracted_entities = {}


class IntentRouter:
    """
    Routes user input to appropriate handler.
    
    Classification:
    - ACTION: Goes to UI executor / automation
    - QUESTION: Goes to LLM
    - CHAT: Goes to LLM
    - CONFIRM/ABORT: Handled directly
    - FOLLOWUP: Uses context
    """
    
    # Action keywords (high priority)
    ACTION_PATTERNS = [
        r"^open\s+",
        r"^close\s+",
        r"^launch\s+",
        r"^start\s+",
        r"^run\s+",
        # D13: bare "^search\s+(?:for\s+)?" used to match unconditionally,
        # so any "search for X" won -- checked before QUESTION_PATTERNS --
        # regardless of what followed. Confirmed live:
        # "search for the definition of recursion and explain it" and
        # "search for python tutorials" both misrouted to action, with no
        # named platform for resolution_gate to have caught first.
        # Restricted to phrasings with an explicit action-continuation
        # verb ("...and open/click/visit/go to..."), which is the actual
        # signal a bare "search for X" is ambiguous about -- a plain
        # search-and-tell-me-about-it request now falls through to the
        # question/chat patterns below (handler="llm") instead of
        # silently winning here first.
        r"^search\s+(?:for\s+)?.+?\s+and\s+(?:open|click|visit|go\s+to)\b",
        r"^go\s+to\s+",
        r"^navigate\s+to\s+",
        r"^send\s+",
        r"^upload\s+",
        r"^download\s+",
        r"^play\s+",
        r"^stop\s+",
        r"^pause\s+",
        r"^type\s+",
        r"^click\s+",
        r"^scroll\s+",
        r"^minimize\s+",
        r"^maximize\s+",
        r"^shut\s*down",
        r"^restart\s+",
        r"^set\s+.+\s+to\s+",
        r"^turn\s+(?:on|off)\s+",
    ]

    # Subset of ACTION_PATTERNS that names an app to launch/stop by name.
    # When ResolutionGate can't find ANY recognized platform for text
    # matching this (see GateOutcome.PLATFORM_UNKNOWN in classify()
    # below), it gets an honest "I don't know that app" here. (It used to reach
    # a raw Windows command; that path is gone, review H1.)
    #
    # Deliberately just open/close, NOT the full open/close/launch/
    # start/run ACTION_PATTERNS subset an earlier draft of this pattern
    # used: "launch"/"start"/"run" collide with real, higher-priority
    # phrasings checked later in classify() -- CODE_PATTERNS'
    # "run (the) tests/checks" and RHINAL_START_CASE_PATTERNS' "start a
    # new case: ...", both confirmed misrouted to this handler instead
    # during this fix's own test run before being narrowed. open/close
    # have no such collision anywhere in this file's other pattern lists.
    PLATFORM_UNKNOWN_LAUNCH_PATTERN = r"^(?:open|close)\s+(.+)$"

    # Question indicators
    QUESTION_PATTERNS = [
        r"^what\s+(?:is|are|was|were)",
        r"^who\s+(?:is|are|was|were)",
        r"^where\s+(?:is|are|was|were)",
        r"^when\s+(?:is|are|was|were|did|do)",
        r"^why\s+(?:is|are|was|were|did|do)",
        r"^how\s+(?:do|does|did|is|are|can|could|would)",
        r"^can\s+you\s+explain",
        r"^explain\s+",
        r"^tell\s+me\s+about",
        r"^describe\s+",
        r"\?$",  # Ends with question mark
    ]
    
    # Confirmation patterns
    CONFIRM_PATTERNS = [
        r"^yes\b",
        r"^yeah\b",
        r"^yep\b",
        r"^correct\b",
        r"^right\b",
        r"^ok\b",
        r"^okay\b",
        r"^sure\b",
        r"^do\s+it\b",
        r"^go\s+ahead\b",
        r"^confirm\b",
    ]
    
    # Abort patterns
    ABORT_PATTERNS = [
        r"^no\b",
        r"^nope\b",
        r"^cancel\b",
        r"^stop\b",
        r"^abort\b",
        r"^never\s*mind\b",
        r"^forget\s+it\b",
        r"^don'?t\b",
    ]
    
    # Followup patterns
    FOLLOWUP_PATTERNS = [
        r"^(?:and\s+)?(?:then|also|next)\s+",
        r"^do\s+(?:it|that)\s+again",
        r"^(?:one\s+)?more\s+time",
        r"^repeat\s+(?:that|it)",
        r"^again\b",
        r"^same\s+thing",
        r"^why\s+did\s+you",
        r"^what\s+did\s+you",
    ]
    
    
    # Coding Patterns (Sprint: Two-Tier Coding Engine)
    #
    # Each pattern tolerates an optional article ("a"/"an"/"the") and a
    # single filler word (e.g. "python") between the trigger verb and the
    # target noun, since real phrasing is rarely "write script" -- it's
    # "write a python script that ...". See Phase 1 of the JARVIS
    # diagnosis brief: the old anchored patterns missed most natural
    # coding requests, including the phrasings used in its own DoD.
    _FILLER = r"(?:a\s+|an\s+|the\s+)?(?:\w+\s+)?"
    CODE_PATTERNS = [
        rf"^create\s+{_FILLER}(?:file|module|class|function|script)\b",
        r"^refactor\s+",
        rf"^add\s+{_FILLER}(?:function|method|class|import)\b",
        rf"^fix\s+{_FILLER}(?:bug|error|issue)\b",
        r"^implement\s+",
        rf"^write\s+{_FILLER}(?:test|code|script|function|module|class)\b",
        r"^run\s+(?:the\s+)?(?:tests|checks)\b",
        rf"^propose\s+{_FILLER}(?:patch|change)\b",
        rf"^build\s+{_FILLER}(?:script|app|function|program|tool)\b",
        rf"^generate\s+{_FILLER}(?:script|function|code|program|class|module)\b",
    ]

    # RHINAL capture patterns (RHINAL MCP integration). Each has exactly
    # one capture group: everything after the trigger phrase, which
    # becomes the text handed to rhinal_capture. Checked with re.search
    # + .group(1), not the boolean-only _matches_any helper the other
    # pattern lists use, since the extracted content is needed, not just
    # a match/no-match signal. Verified no collision with the existing
    # pattern lists: "remember"/"capture"/"vault"/"log this"/"note this
    # down" don't appear in ACTION_PATTERNS, CODE_PATTERNS, or
    # QUESTION_PATTERNS above.
    RHINAL_CAPTURE_PATTERNS = [
        r"^remember\s+(?:that|this)\s*[:,]?\s*(.*)$",
        r"^capture\s+(?:this|that)\s+thought\s*[:,]?\s*(.*)$",
        r"^save\s+(?:this|that)\s+to\s+(?:my\s+)?(?:rhinal\s+)?vault\s*[:,]?\s*(.*)$",
        # "decision"/"idea" removed from here (RHINAL 13-tool wiring phase):
        # rhinal_decision_log/rhinal_idea_to_spec are now dedicated tools
        # with their own mode-framed distillation, and are strictly more
        # correct than routing those two phrasings through plain capture
        # with no mode at all. Checked before this list in classify() so
        # they take priority; see RHINAL_DECISION_LOG_PATTERNS/
        # RHINAL_IDEA_TO_SPEC_PATTERNS below. "thought" stays here --
        # there is no dedicated tool for a bare thought beyond rhinal_capture
        # itself.
        r"^log\s+(?:this|that)\s+thought\s*[:,]?\s*(.*)$",
        r"^note\s+(?:this|that)\s+down\s*[:,]?\s*(.*)$",
        r"^add\s+(?:this|that)\s+to\s+(?:my\s+)?(?:rhinal\s+)?vault\s*[:,]?\s*(.*)$",
    ]

    # ------------------------------------------------------------------
    # RHINAL 13-tool wiring phase. One pattern list per tool, same single-
    # capture-group convention as RHINAL_CAPTURE_PATTERNS above except
    # where a tool genuinely needs more than one value (tag_prediction,
    # resolve_prediction), which use named groups instead. Every tool name
    # below is the real MCP tool name from RHINAL's index.ts, not a
    # JARVIS-side paraphrase -- same discipline as rhinal_capture's own
    # audit wiring.
    #
    # Read-only tools (no notionId needed except check_contradiction/
    # get_case_graph's optional one, and confront/classify_worthiness,
    # which take free text):
    RHINAL_RECALL_PATTERNS = [
        r"^recall\s+(?:what i said about|about)?\s*(.+)$",
        r"^what did i say about\s+(.+)$",
    ]
    RHINAL_ASK_VAULT_PATTERNS = [
        r"^ask\s+(?:my\s+)?vault\s*[:,]?\s*(.+)$",
        r"^ask\s+rhinal\s*[:,]?\s*(.+)$",
    ]
    RHINAL_CLASSIFY_WORTHINESS_PATTERNS = [
        r"^(?:would|is)\s+(?:this|that)\s+be\s+worth\s+(?:saving|remembering|capturing)\s*[:,]?\s*(.*)$",
        r"^check\s+if\s+(?:this|that)(?:'s| is)\s+worth\s+saving\s*[:,]?\s*(.*)$",
    ]
    RHINAL_CONFRONT_PATTERNS = [
        r"^confront\s+(?:my\s+)?vault\s+with\s*[:,]?\s*(.+)$",
        r"^check\s+my\s+understanding\s+against\s+(?:my\s+)?vault\s*[:,]?\s*(.+)$",
    ]
    RHINAL_GET_CALIBRATION_SCORE_PATTERNS = [
        r"^what'?s?\s+my\s+calibration\s+score\??$",
        r"^what\s+is\s+my\s+calibration\s+score\??$",
        r"^how\s+calibrated\s+am\s+i\??$",
    ]
    RHINAL_GET_CASE_GRAPH_PATTERNS = [
        r"^(?:show|list)\s+(?:my\s+)?case\s+graphs?\s*(.*)$",
        r"^(?:show|list)\s+(?:my\s+)?cases\s*(.*)$",
    ]
    RHINAL_CHECK_CONTRADICTION_PATTERNS = [
        r"^check\s+(?:vault\s+)?record\s+(\S+)\s+for\s+contradictions?$",
        r"^check\s+contradiction\s+for\s+record\s+(\S+)$",
    ]

    # Write-capable tools:
    RHINAL_DECISION_LOG_PATTERNS = [
        r"^log\s+(?:this|that)\s+decision\s*[:,]?\s*(.*)$",
        r"^log\s+a\s+decision\s*[:,]?\s*(.*)$",
    ]
    RHINAL_IDEA_TO_SPEC_PATTERNS = [
        r"^turn\s+(?:this|that)\s+into\s+a\s+spec\s*[:,]?\s*(.*)$",
        r"^spec\s+(?:this|that)\s+idea\s*[:,]?\s*(.*)$",
        # "log this/that idea" -- the natural counterpart to "log this
        # thought" (stays on rhinal_capture) and "log this decision" (goes
        # to rhinal_decision_log below). Previously routed to plain
        # rhinal_capture with no mode; now goes to the dedicated tool,
        # which is strictly more correct once it exists.
        r"^log\s+(?:this|that)\s+idea\s*[:,]?\s*(.*)$",
    ]
    RHINAL_START_CASE_PATTERNS = [
        r"^start\s+(?:a\s+)?(?:new\s+)?case\s+(?:called|titled)\s*[:,]?\s*(.+)$",
        r"^start\s+(?:a\s+)?(?:new\s+)?case\s*[:,]\s*(.+)$",
    ]
    # tag_prediction / resolve_prediction: named groups, not group(1) --
    # each needs two structured values (a notionId plus a confidence or an
    # outcome), which a physician reading an id aloud is a real but narrow
    # use case (e.g. reviewing a prior capture's returned notionId) rather
    # than a naturally-spoken phrase; documented as a known UX limitation
    # in the execution log rather than solved with new state-tracking here.
    RHINAL_TAG_PREDICTION_PATTERNS = [
        r"^tag\s+(?:record\s+)?(?P<notion_id>\S+)\s+as\s+a\s+prediction\s+(?:with\s+)?(?P<confidence>\d{1,3})\s*(?:%|percent)?\s*confidence$",
    ]
    RHINAL_RESOLVE_PREDICTION_PATTERNS = [
        r"^resolve\s+(?:prediction\s+)?(?P<notion_id>\S+)\s+as\s+(?P<outcome>correct|partial|incorrect)$",
    ]

    def __init__(self, use_llm_classifier: bool = False, resolution_gate=None, skills=None):
        self.use_llm_classifier = use_llm_classifier
        self._compile_patterns()
        self._resolution_gate = resolution_gate or self._init_resolution_gate()
        # v3.24: built-in skills ported from the old brain (reminders,
        # volume, weather, camera...). Checked first: their patterns are
        # anchored to their own opening words, and "remind me to open X"
        # or "cancel all reminders" must not reach the app gate or abort.
        self.skills = skills if skills is not None else self._init_skills()

    @staticmethod
    def _init_skills():
        try:
            from .skills import NormalizingRegistry, build_default_registry
            reg = NormalizingRegistry()
            for s in build_default_registry().skills:
                reg.add(s)
            return reg
        except Exception as e:  # never stop the router from starting
            print(f"[IntentRouter] Skills unavailable: {e}")
            return None

    @staticmethod
    def _init_resolution_gate():
        """ResolutionGate (Phase 2c) resolves platform+action commands
        (e.g. "send a whatsapp message to X saying Y") against
        adapter-declared aliases/actions (Phase 2a's CommandRouter), then
        checks the platform is actually installed before handing back a
        RESOLVED intent -- see AgentCore/resolution_gate.py. Optional: if
        platform_adapters isn't importable in this context, fall back to
        the pre-2a ACTION_PATTERNS-only behavior."""
        try:
            from .resolution_gate import ResolutionGate
            return ResolutionGate()
        except ImportError as e:
            print(f"[IntentRouter] ResolutionGate unavailable: {e}")
            return None
    
    def _compile_patterns(self):
        """Compile regex patterns."""
        self._action_re = [re.compile(p, re.IGNORECASE) for p in self.ACTION_PATTERNS]
        self._platform_unknown_launch_re = re.compile(self.PLATFORM_UNKNOWN_LAUNCH_PATTERN, re.IGNORECASE)
        self._question_re = [re.compile(p, re.IGNORECASE) for p in self.QUESTION_PATTERNS]
        self._confirm_re = [re.compile(p, re.IGNORECASE) for p in self.CONFIRM_PATTERNS]
        self._abort_re = [re.compile(p, re.IGNORECASE) for p in self.ABORT_PATTERNS]
        self._confirm_re = [re.compile(p, re.IGNORECASE) for p in self.CONFIRM_PATTERNS]
        self._abort_re = [re.compile(p, re.IGNORECASE) for p in self.ABORT_PATTERNS]
        self._followup_re = [re.compile(p, re.IGNORECASE) for p in self.FOLLOWUP_PATTERNS]
        # Code patterns
        self._code_re = [re.compile(p, re.IGNORECASE) for p in self.CODE_PATTERNS]
        # RHINAL capture patterns
        self._rhinal_capture_re = [re.compile(p, re.IGNORECASE) for p in self.RHINAL_CAPTURE_PATTERNS]
        # RHINAL 13-tool wiring phase: (handler name, compiled patterns,
        # "text" | "notion_id_and_confidence" | "notion_id_and_outcome" | "none")
        # -- the last element says how to build extracted_entities from the
        # match, since these tools' argument shapes genuinely differ (a
        # single free-text capture group vs two named groups vs no
        # arguments at all), unlike RHINAL_CAPTURE_PATTERNS's uniform single
        # capture group.
        self._rhinal_other_groups = [
            ("rhinal_decision_log", self.RHINAL_DECISION_LOG_PATTERNS, "text"),
            ("rhinal_idea_to_spec", self.RHINAL_IDEA_TO_SPEC_PATTERNS, "text"),
            ("rhinal_start_case", self.RHINAL_START_CASE_PATTERNS, "text"),
            ("rhinal_tag_prediction", self.RHINAL_TAG_PREDICTION_PATTERNS, "notion_id_and_confidence"),
            ("rhinal_resolve_prediction", self.RHINAL_RESOLVE_PREDICTION_PATTERNS, "notion_id_and_outcome"),
            ("rhinal_recall", self.RHINAL_RECALL_PATTERNS, "text"),
            ("rhinal_ask_vault", self.RHINAL_ASK_VAULT_PATTERNS, "text"),
            ("rhinal_classify_worthiness", self.RHINAL_CLASSIFY_WORTHINESS_PATTERNS, "text"),
            ("rhinal_confront", self.RHINAL_CONFRONT_PATTERNS, "text"),
            ("rhinal_get_calibration_score", self.RHINAL_GET_CALIBRATION_SCORE_PATTERNS, "none"),
            ("rhinal_get_case_graph", self.RHINAL_GET_CASE_GRAPH_PATTERNS, "text"),
            ("rhinal_check_contradiction", self.RHINAL_CHECK_CONTRADICTION_PATTERNS, "notion_id"),
        ]
        self._rhinal_other_re = [
            (handler, [re.compile(p, re.IGNORECASE) for p in patterns], mode)
            for handler, patterns, mode in self._rhinal_other_groups
        ]

    def _play(self, text: str):
        """Everything after "play" is a title, never a command: "play close to
        you" closed the tab, "play tweet asha is sick" opened a new post (review
        M1, F1). Runs at once only when the app is named at the end ("on
        YouTube"). Otherwise YouTube is a guess, and the words may hold a
        person's name, so it asks before they leave the PC (review S1).
        None: not a "play" sentence. A gate result: that app can't be used."""
        said = _PLAY.match(text.strip())
        if not said:
            return None
        from .intent import Intent
        from .resolution_gate import GateOutcome
        # "Please Please Please" is a song; one "please" at the end is manners.
        words = re.sub(r"(?i)(?<!\bplease)[\s,]+please$", "", said.group(1).rstrip(".!? "))
        named = _PLAY_WHERE.match(words)
        site = self._resolution_gate._router._platform_aliases.get(named.group(2).lower()) if named else None
        if site:
            words = named.group(1)
        elif named and not named.group(2).lower().startswith("the "):  # "walking on the line" is not the app LINE
            known = self._resolution_gate.check(f"open {named.group(2)}")
            if known.outcome == GateOutcome.NO_ADAPTER:
                return known  # "on Netflix": not controllable yet
        ask = not site
        site = site or ("spotify" if re.search(r"\bspotify\b", words, re.IGNORECASE) else "youtube")
        adapter = self._resolution_gate._adapter_classes.get(site)
        if adapter is None or not adapter.supports("play"):
            return self._not_done(text, f"I can't play things in {named.group(2)}, so I didn't do anything. "
                                        "I can on YouTube or Spotify.")
        intent = Intent(adapter=site, action="play", target=site, message=words, source_text=text)
        gate_result = self._resolution_gate._check_installed(intent)
        if gate_result.outcome != GateOutcome.RESOLVED or not ask:
            return gate_result
        return RoutedIntent(
            intent_type=IntentType.ACTION, confidence=0.9, original_text=text, processed_text=text.lower(),
            handler="ask_to_play", extracted_entities={"play": intent, "site": adapter.SITE_NAME})

    @staticmethod
    def _not_done(text: str, why: str) -> RoutedIntent:
        return RoutedIntent(
            intent_type=IntentType.ACTION, confidence=0.95, original_text=text, processed_text=text.lower(),
            handler="action_no_adapter",
            extracted_entities={"gate_result": SimpleNamespace(message=why, adapter_key="")})

    @staticmethod
    def _no_tab_closed(text: str) -> RoutedIntent:
        return RoutedIntent(
            intent_type=IntentType.ACTION, confidence=0.95, original_text=text, processed_text=text.lower(),
            handler="action_no_adapter",
            extracted_entities={"gate_result": SimpleNamespace(
                message="I can close one tab at a time, and only in Chrome. I didn't close anything.",
                adapter_key="")})

    def classify(self, text: str, context: Dict = None) -> RoutedIntent:
        """
        Classify user intent and determine handler.
        
        Args:
            text: User input text
            context: Conversation context
            
        Returns:
            RoutedIntent with classification
        """
        # "Ok, play despacito" is a request, not only an "ok".
        text = re.sub(r"(?i)^(?:ok|okay)[\s,]+(?=(?:please\s+)?(?:play|open|close|type|write|search|start|launch|set|remind)\b)", "",
                      text.strip())
        said = text.lower().rstrip(".!? ")
        if re.fullmatch(r"(?:please )?(?:(?:open|make) )?(?:a )?new tab", said):
            text = "new tab in chrome"
        elif _CLOSE_A_TAB.match(said):
            # "Close" with "tab" never closes an app. It used to close all of
            # Notepad (review S4, N3), and "all tabs" is not one tab.
            where = _CLOSE_ONE_TAB.fullmatch(said)
            if where is None or (where.group(1) and not re.fullmatch(r"(?:google )?chrome|(?:the |my )?browser", where.group(1))):
                return self._no_tab_closed(text)
            text = "close tab in chrome"
        site = re.fullmatch(r"(?:please )?go to ((?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?)", text, re.I)
        if site:
            text = f"go to {site.group(1)} in chrome"
        text_lower = text.lower()
        context = context or {}

        if self.skills is not None:
            found = self.skills.find(text)
            if found:
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.95,
                    original_text=text,
                    processed_text=text_lower,
                    handler="skill",
                    extracted_entities={"skill": found[0].name},
                )

        # Check confirmation/abort first (high priority)
        if self._matches_any(text_lower, self._confirm_re):
            return RoutedIntent(
                intent_type=IntentType.CONFIRM,
                confidence=0.95,
                original_text=text,
                processed_text=text_lower,
                handler="canned"
            )
        
        if self._matches_any(text_lower, self._abort_re):
            return RoutedIntent(
                intent_type=IntentType.ABORT,
                confidence=0.95,
                original_text=text,
                processed_text=text_lower,
                handler="canned"
            )
        
        # Check followup
        if self._matches_any(text_lower, self._followup_re):
            return RoutedIntent(
                intent_type=IntentType.FOLLOWUP,
                confidence=0.8,
                original_text=text,
                processed_text=text_lower,
                handler="context"
            )
        
        # Check adapter-declared platform+action commands, gated on
        # adapter existence + installation (Phase 2a + 2c). More specific
        # than the generic ACTION_PATTERNS below, so it takes priority
        # when it resolves.
        if self._resolution_gate:
            from .resolution_gate import GateOutcome
            playing = self._play(text)
            if isinstance(playing, RoutedIntent):
                return playing
            gate_result = playing or self._resolution_gate.check(text)
            if (gate_result.outcome == GateOutcome.RESOLVED and gate_result.intent.action == "close_app"
                    and re.search(r"\btabs?\b", text_lower)):
                return self._no_tab_closed(text)  # however it was worded (review W7)
            if gate_result.outcome == GateOutcome.RESOLVED:
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.95,
                    original_text=text,
                    processed_text=text_lower,
                    handler="action",
                    extracted_entities={"resolved_intent": gate_result.intent}
                )
            if gate_result.outcome == GateOutcome.NO_ADAPTER:
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.9,
                    original_text=text,
                    processed_text=text_lower,
                    handler="action_no_adapter",
                    extracted_entities={"gate_result": gate_result}
                )
            if gate_result.outcome == GateOutcome.NOT_INSTALLED:
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.9,
                    original_text=text,
                    processed_text=text_lower,
                    handler="action_not_installed",
                    extracted_entities={"gate_result": gate_result}
                )
            if gate_result.outcome == GateOutcome.PLATFORM_UNKNOWN:
                # No recognized platform at all for this text. Stepping
                # fully aside is correct for anything that isn't naming
                # an app to launch -- "click the button", "what's the
                # weather", "whatsapp is a messaging app" (a wired
                # platform mentioned, but not as a launch attempt) --
                # none of those are platform-launch commands and must
                # keep falling through to QUESTION/CHAT/etc. unchanged.
                # But when the phrasing IS a launch/stop attempt naming
                # something unrecognized, honest-failure it here instead
                # of falling through to ACTION_PATTERNS/ODAVLoop's raw
                # shell-out fallback (see PLATFORM_UNKNOWN_LAUNCH_PATTERN
                # above for the full reasoning).
                launch_match = self._platform_unknown_launch_re.match(text_lower)
                if launch_match:
                    return RoutedIntent(
                        intent_type=IntentType.ACTION,
                        confidence=0.9,
                        original_text=text,
                        processed_text=text_lower,
                        handler="action_platform_unknown",
                        extracted_entities={"attempted_target": launch_match.group(1).strip()}
                    )
                # Not a launch/stop attempt -- fall through to existing
                # patterns below, unchanged.

        # Check code patterns
        if self._matches_any(text_lower, self._code_re):
            return RoutedIntent(
                intent_type=IntentType.ACTION, # Map to ACTION but with special handler
                confidence=0.95,
                original_text=text,
                processed_text=text_lower,
                handler="code_engine"
            )

        # Check RHINAL capture patterns (RHINAL MCP integration). Same
        # "special handler, checked before the generic ACTION_PATTERNS
        # fallback" position as code_engine above. capture_text is the
        # text after the trigger phrase, or "" if the phrase had nothing
        # after it (e.g. a bare "remember this" with no inline content) --
        # the dispatcher must treat "" as an honest extraction failure,
        # not send an empty capture to Rhinal.
        for pattern in self._rhinal_capture_re:
            match = pattern.match(text)
            if match:
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.95,
                    original_text=text,
                    processed_text=text_lower,
                    handler="rhinal_capture",
                    extracted_entities={"capture_text": match.group(1).strip()}
                )

        # Check the remaining RHINAL tools (13-tool wiring phase). Same
        # position as rhinal_capture above -- a special handler, checked
        # before the generic ACTION_PATTERNS fallback, and deliberately
        # before ACTION_PATTERNS' own bare "^start\s+" pattern so
        # "start a new case: X" resolves to rhinal_start_case rather than
        # being swallowed by the generic action fallback (which has no
        # adapter named "case" and would report action_no_adapter).
        for handler, patterns, mode in self._rhinal_other_re:
            for pattern in patterns:
                match = pattern.match(text)
                if not match:
                    continue
                if mode == "text":
                    entities = {"rhinal_text": (match.group(1) or "").strip()}
                elif mode == "notion_id":
                    entities = {"notion_id": match.group(1).strip()}
                elif mode == "notion_id_and_confidence":
                    entities = {
                        "notion_id": match.group("notion_id").strip(),
                        "confidence": int(match.group("confidence")),
                    }
                elif mode == "notion_id_and_outcome":
                    entities = {
                        "notion_id": match.group("notion_id").strip(),
                        "outcome": match.group("outcome").lower(),
                    }
                else:  # "none" -- no-argument tools (rhinal_get_calibration_score)
                    entities = {}
                return RoutedIntent(
                    intent_type=IntentType.ACTION,
                    confidence=0.95,
                    original_text=text,
                    processed_text=text_lower,
                    handler=handler,
                    extracted_entities=entities,
                )

        # Check action patterns
        if self._matches_any(text_lower, self._action_re):
            entities = self._extract_action_entities(text)
            return RoutedIntent(
                intent_type=IntentType.ACTION,
                confidence=0.9,
                original_text=text,
                processed_text=text_lower,
                handler="action",
                extracted_entities=entities
            )
        
        # Check question patterns
        if self._matches_any(text_lower, self._question_re):
            return RoutedIntent(
                intent_type=IntentType.QUESTION,
                confidence=0.85,
                original_text=text,
                processed_text=text_lower,
                handler="llm"
            )
        
        # Default to chat
        return RoutedIntent(
            intent_type=IntentType.CHAT,
            confidence=0.6,
            original_text=text,
            processed_text=text_lower,
            handler="llm"
        )
    
    def _matches_any(self, text: str, patterns: list) -> bool:
        """Check if text matches any pattern."""
        return any(p.search(text) for p in patterns)
    
    def _extract_action_entities(self, text: str) -> Dict:
        """Extract entities from action text."""
        entities = {}
        
        # Extract app names
        app_match = re.search(r"(?:open|launch|start|close)\s+(\w+)", text, re.I)
        if app_match:
            entities["app"] = app_match.group(1)
        
        # Extract URLs
        url_match = re.search(r"(?:go\s+to|navigate\s+to|visit)\s+(\S+)", text, re.I)
        if url_match:
            entities["url"] = url_match.group(1)
        
        # Extract search query
        search_match = re.search(r"search\s+(?:for\s+)?(.+)$", text, re.I)
        if search_match:
            entities["query"] = search_match.group(1)
        
        return entities
    
    def get_handler(self, text: str) -> Tuple[str, RoutedIntent]:
        """
        Get handler and intent for text.
        
        Returns:
            (handler_name, RoutedIntent)
        """
        intent = self.classify(text)
        return (intent.handler, intent)


def test_intent_router():
    """Test intent router."""
    print("Intent Router Test")
    print("=" * 50)
    
    router = IntentRouter()
    
    tests = [
        "open notepad",
        "what is the capital of France?",
        "hello jarvis",
        "yes",
        "no, cancel that",
        "do it again",
        "search for python tutorials",
        "explain how photosynthesis works",
        "go to google.com",
    ]
    
    for text in tests:
        intent = router.classify(text)
        print(f"'{text}'")
        print(f"  → {intent.intent_type.value} ({intent.confidence:.0%}) → {intent.handler}")
        if intent.extracted_entities:
            print(f"  Entities: {intent.extracted_entities}")


if __name__ == "__main__":
    test_intent_router()
