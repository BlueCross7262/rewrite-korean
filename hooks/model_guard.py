from __future__ import annotations
import json
import os
import re
import sys

DEFAULT_ALLOWED = ("opus", "sonnet")
AGENT_TOOLS = {"Agent", "Task"}
MARK = re.compile(
    r"slop-rewrite[\\/]references[\\/](?:writer|subagent)\.md"
    r"|check_all\.py\b[^\n]*--(?:prompt|bundle)\b"
)
CHUNK = 262144


def allowed_models() -> list[str]:
    raw = os.environ.get("CLAUDE_PLUGIN_OPTION_ALLOWEDMODELS", "")
    items = [s.strip().lower() for s in raw.split(",") if s.strip()]
    return items or list(DEFAULT_ALLOWED)


def main_model(transcript_path: str) -> str | None:
    if not transcript_path:
        return None
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            tail = b""
            while pos > 0:
                step = min(CHUNK, pos)
                pos -= step
                f.seek(pos)
                tail = f.read(step) + tail
                lines = tail.split(b"\n")
                if pos > 0:
                    tail = lines[0]
                    lines = lines[1:]
                for raw in reversed(lines):
                    model = _assistant_model(raw)
                    if model:
                        return model
                if pos == 0:
                    break
    except OSError:
        return None
    return None


def _assistant_model(raw: bytes) -> str | None:
    if b'"assistant"' not in raw:
        return None
    try:
        rec = json.loads(raw)
    except ValueError:
        return None
    if rec.get("type") != "assistant":
        return None
    msg = rec.get("message")
    model = msg.get("model") if isinstance(msg, dict) else None
    if not isinstance(model, str) or not model or model.startswith("<"):
        return None
    return model


def effective_model(data: dict) -> str | None:
    tool_input = data.get("tool_input") or {}
    env_model = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL", "").strip()
    if os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL_FORCE") == "1" and env_model:
        return env_model
    param = tool_input.get("model")
    if isinstance(param, str) and param.strip():
        return param.strip()
    if env_model:
        return env_model
    if data.get("agent_id"):
        return None
    return main_model(data.get("transcript_path") or "")


def is_slop_rewrite_call(data: dict) -> bool:
    if data.get("tool_name") not in AGENT_TOOLS:
        return False
    prompt = (data.get("tool_input") or {}).get("prompt")
    return isinstance(prompt, str) and bool(MARK.search(prompt))


def deny_reason(data: dict) -> str | None:
    if not is_slop_rewrite_call(data):
        return None
    allowed = allowed_models()
    names = ", ".join(allowed)
    model = effective_model(data)
    if model is None:
        return (f"[rewrite-korean] slop-rewrite 서브에이전트의 모델을 확인할 수 없다. "
                f"Agent 호출의 model 을 허용 모델({names}) 가운데 하나로 지정해 다시 호출한다.")
    if any(a in model.lower() for a in allowed):
        return None
    return (f"[rewrite-korean] slop-rewrite 서브에이전트는 {names} 모델만 쓴다. "
            f"지금 model 은 {model} 이다. Agent 호출의 model 을 허용 모델({names}) 가운데 하나로 지정해 다시 호출한다.")


def _write_stdout(text: str) -> None:
    try:
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
    except Exception:
        sys.stdout.write(text.encode("ascii", "replace").decode("ascii"))


def main() -> int:
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 0
    if not isinstance(data, dict):
        return 0
    reason = deny_reason(data)
    if reason:
        _write_stdout(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
