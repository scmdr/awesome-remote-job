"""
Autonomous data curation loop — applies Karpathy's autoresearch pattern to
AI training dataset generation:
  generate example → evaluate quality → keep (score≥7) or reject → iterate
"""
import json
import time
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import anthropic


@dataclass
class CurationSession:
    session_id: str
    domain: str
    task: str
    quality_criteria: List[str]
    target_count: int
    model: str

    accepted: List[Dict] = field(default_factory=list)
    rejected: List[Dict] = field(default_factory=list)
    events: List[Dict] = field(default_factory=list)
    iteration: int = 0
    completed: bool = False
    error: Optional[str] = None

    # Thread-safe event cursor for SSE streaming
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def emit(self, kind: str, data: Any) -> None:
        with self._lock:
            self.events.append({
                "type": kind,
                "data": data,
                "ts": datetime.utcnow().isoformat() + "Z",
                "iteration": self.iteration,
            })

    def snapshot(self) -> Dict:
        return {
            "session_id": self.session_id,
            "domain": self.domain,
            "task": self.task,
            "quality_criteria": self.quality_criteria,
            "target_count": self.target_count,
            "accepted_count": len(self.accepted),
            "rejected_count": len(self.rejected),
            "iteration": self.iteration,
            "completed": self.completed,
            "error": self.error,
            "examples": self.accepted,
        }


# --------------------------------------------------------------------------- #
# Autonomous research loop                                                      #
# --------------------------------------------------------------------------- #

_GENERATE_SYSTEM = """You are an expert data curator specializing in {domain}.

Your task: generate ONE diverse, high-quality AI training example for the following goal:
  {task}

Quality criteria every example must satisfy:
{criteria}

DIVERSITY REQUIREMENT — recent accepted prompts (do NOT repeat similar topics):
{history}

Return ONLY a single valid JSON object — no markdown fences, no commentary:
{{
  "prompt": "...",
  "response": "...",
  "metadata": {{
    "difficulty": "beginner|intermediate|advanced",
    "topics": ["topic1"],
    "reasoning_steps": ["step1"]
  }}
}}"""

_EVALUATE_SYSTEM = """You are a strict quality judge for AI training data in {domain}.

Evaluate the example below for the curation goal:
  {task}

Quality criteria:
{criteria}

Scoring guide (integer 1-10):
  1-4  → poor  → REJECT
  5-6  → weak  → REJECT
  7-8  → good  → ACCEPT
  9-10 → great → ACCEPT

Return ONLY valid JSON, no markdown:
{{"score": <int>, "feedback": "<one sentence>"}}"""


class ResearchLoop:
    """Runs the autonomous generate→evaluate→keep/reject loop in a background thread."""

    QUALITY_THRESHOLD = 7
    RATE_LIMIT_SLEEP = 0.3   # seconds between API calls
    MAX_ITER_MULTIPLIER = 4  # stop after target × multiplier iterations

    def __init__(self, session: CurationSession) -> None:
        self.s = session
        self.client = anthropic.Anthropic()
        self._recent_prompts: List[str] = []  # last 6 accepted prompts for diversity

    # ------------------------------------------------------------------ #
    # Public entry point                                                   #
    # ------------------------------------------------------------------ #

    def run(self) -> None:
        s = self.s
        s.emit("start", {
            "message": f"Autonomous curation started for: {s.domain}",
            "target": s.target_count,
        })

        max_iter = s.target_count * self.MAX_ITER_MULTIPLIER

        try:
            while len(s.accepted) < s.target_count and s.iteration < max_iter:
                s.iteration += 1
                self._step()
        except Exception as exc:
            s.error = str(exc)
            s.emit("error", {"message": str(exc)})

        s.completed = True
        s.emit("complete", {
            "accepted": len(s.accepted),
            "rejected": len(s.rejected),
            "iterations": s.iteration,
            "message": (
                f"Done! {len(s.accepted)} high-quality examples curated "
                f"in {s.iteration} iterations."
            ),
        })

    # ------------------------------------------------------------------ #
    # Single loop iteration                                                #
    # ------------------------------------------------------------------ #

    def _step(self) -> None:
        s = self.s

        # 1. Generate
        s.emit("generating", {"iteration": s.iteration, "accepted": len(s.accepted)})
        example = self._generate()
        if example is None:
            s.emit("skip", {"reason": "generation failed"})
            return
        s.emit("generated", {"prompt_preview": example.get("prompt", "")[:120]})

        time.sleep(self.RATE_LIMIT_SLEEP)

        # 2. Evaluate
        s.emit("evaluating", {"iteration": s.iteration})
        score, feedback = self._evaluate(example)
        s.emit("evaluated", {"score": score, "feedback": feedback})

        time.sleep(self.RATE_LIMIT_SLEEP)

        # 3. Keep or reject (mirrors autoresearch git-keep / git-revert)
        if score >= self.QUALITY_THRESHOLD:
            s.accepted.append({**example, "_score": score, "_feedback": feedback})
            self._recent_prompts = (self._recent_prompts + [example.get("prompt", "")[:80]])[-6:]
            s.emit("accepted", {
                "score": score,
                "accepted": len(s.accepted),
                "target": s.target_count,
            })
        else:
            s.rejected.append({**example, "_score": score, "_feedback": feedback})
            s.emit("rejected", {"score": score, "reason": feedback})

    # ------------------------------------------------------------------ #
    # LLM helpers                                                          #
    # ------------------------------------------------------------------ #

    def _criteria_text(self) -> str:
        if self.s.quality_criteria:
            return "\n".join(f"  - {c}" for c in self.s.quality_criteria)
        return "  - Expert-level depth and accuracy\n  - Clear, practical, and useful\n  - Grounded in facts"

    def _generate(self) -> Optional[Dict]:
        s = self.s
        history_text = (
            json.dumps(self._recent_prompts, indent=2)
            if self._recent_prompts else "none yet"
        )
        system = _GENERATE_SYSTEM.format(
            domain=s.domain,
            task=s.task,
            criteria=self._criteria_text(),
            history=history_text,
        )
        try:
            msg = self.client.messages.create(
                model=s.model,
                max_tokens=2048,
                system=system,
                messages=[{"role": "user", "content": "Generate the training example now."}],
            )
            raw = msg.content[0].text.strip()
            raw = _strip_fences(raw)
            return json.loads(raw)
        except Exception:
            return None

    def _evaluate(self, example: Dict) -> Tuple[int, str]:
        s = self.s
        system = _EVALUATE_SYSTEM.format(
            domain=s.domain,
            task=s.task,
            criteria=self._criteria_text(),
        )
        try:
            msg = self.client.messages.create(
                model=s.model,
                max_tokens=256,
                system=system,
                messages=[{
                    "role": "user",
                    "content": f"Example to evaluate:\n{json.dumps(example, indent=2)}",
                }],
            )
            raw = msg.content[0].text.strip()
            raw = _strip_fences(raw)
            result = json.loads(raw)
            return int(result["score"]), str(result["feedback"])
        except Exception:
            return 5, "Evaluation parse error — neutral score assigned"


# --------------------------------------------------------------------------- #
# Utilities                                                                     #
# --------------------------------------------------------------------------- #

def _strip_fences(text: str) -> str:
    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0]
    return text.strip()


# --------------------------------------------------------------------------- #
# Session registry (in-process, thread-safe)                                   #
# --------------------------------------------------------------------------- #

_registry: Dict[str, CurationSession] = {}
_registry_lock = threading.Lock()


def create_session(
    domain: str,
    task: str,
    quality_criteria: List[str],
    target_count: int,
    model: str = "claude-sonnet-4-6",
) -> CurationSession:
    sid = str(uuid.uuid4())
    session = CurationSession(
        session_id=sid,
        domain=domain,
        task=task,
        quality_criteria=quality_criteria,
        target_count=target_count,
        model=model,
    )
    with _registry_lock:
        _registry[sid] = session

    thread = threading.Thread(target=ResearchLoop(session).run, daemon=True)
    thread.start()
    return session


def get_session(sid: str) -> Optional[CurationSession]:
    with _registry_lock:
        return _registry.get(sid)
