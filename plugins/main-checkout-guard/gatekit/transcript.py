"""gatekit.transcript: the final text of a turn, for the Stop gates."""
import hashlib
import json


def last_assistant_text(transcript_path):
    """The text of the last main-thread assistant row of a Claude Code transcript, or ''."""
    last = ""
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"type":"assistant"' not in line and '"type": "assistant"' not in line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("type") != "assistant" or row.get("isSidechain"):
                    continue
                content = (row.get("message") or {}).get("content")
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    text = "\n".join(x.get("text", "") for x in content
                                     if isinstance(x, dict) and x.get("type") == "text")
                else:
                    continue
                if text.strip():
                    last = text
    except OSError:
        return ""
    return last


TYPED_TAIL_BYTES = 4 * 1024 * 1024


def _typed(row):
    """A main-thread user row a person typed: not a tool result, not a harness row (isMeta:
    stop hook feedback, a reminder)."""
    if row.get("type") != "user" or row.get("isSidechain") or row.get("isMeta"):
        return False
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return not any(isinstance(x, dict) and x.get("type") == "tool_result" for x in content)
    return False


def _starts_turn(row):
    """A row that starts a turn: one a person typed (_typed), or a harness row (isMeta) that
    carries `origin` or `turnOrigin` and no `hookFeedback`: another session's message or a
    cross-session notice opens a turn too. A Stop feedback row (hookFeedback) never does."""
    if _typed(row):
        return True
    return bool(row.get("type") == "user" and not row.get("isSidechain") and row.get("isMeta")
                and (row.get("origin") or row.get("turnOrigin"))
                and not row.get("hookFeedback"))


def last_typed_row_id(transcript_path, tail_bytes=TYPED_TAIL_BYTES):
    """A short id of the last row that started a turn (_starts_turn) in the transcript's last
    `tail_bytes` (its uuid, else its timestamp, else the line itself, hashed to 12 hex): every
    gate of one pass reads the same, a new turn reads another. "" when there is no transcript,
    no such row in the tail, or any error: the file is never read whole (transcripts reach
    60 MB)."""
    try:
        with open(transcript_path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            data = fh.read()
    except (OSError, TypeError, ValueError):
        return ""
    lines = data.decode("utf-8", "replace").split("\n")
    if size > tail_bytes:
        lines = lines[1:]  # the first line of a cut tail is a fragment
    for line in reversed(lines):
        if '"user"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and _starts_turn(row):
            stable = row.get("uuid") or row.get("timestamp") or line.strip()
            return hashlib.sha256(str(stable).encode("utf-8", "replace")).hexdigest()[:12]
    return ""


def final_text(payload, reader=None):
    """`last_assistant_message` from the Stop payload first (the transcript is written
    asynchronously and can lag the current turn), the transcript only when it is absent."""
    msg = (payload or {}).get("last_assistant_message")
    if isinstance(msg, str) and msg.strip():
        return msg
    return (reader or last_assistant_text)((payload or {}).get("transcript_path") or "")
