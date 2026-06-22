import json
import time
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
CHAT_FILE = DATA_DIR / "chat.json"
MAX_STORED = 500
MAX_API_TURNS = 24


def _ensure_data_dir():
    DATA_DIR.mkdir(exist_ok=True)


def load_messages() -> list[dict]:
    _ensure_data_dir()
    if not CHAT_FILE.exists():
        return []
    try:
        data = json.loads(CHAT_FILE.read_text(encoding="utf-8"))
        return data.get("messages", [])
    except (json.JSONDecodeError, OSError):
        return []


def save_messages(messages: list[dict]):
    _ensure_data_dir()
    trimmed = messages[-MAX_STORED:]
    CHAT_FILE.write_text(
        json.dumps({"messages": trimmed}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def append_message(role: str, text: str, image: str | None = None) -> dict:
    now = time.time()
    from datetime import datetime

    msg = {
        "role": role,
        "text": text,
        "image": image,
        "ts": now,
        "time": datetime.fromtimestamp(now).strftime("%H:%M"),
    }
    messages = load_messages()
    messages.append(msg)
    save_messages(messages)
    return msg


def get_api_history() -> list[dict]:
    messages = load_messages()
    history = []
    for m in messages[-MAX_API_TURNS:]:
        role = "user" if m["role"] == "user" else "assistant"
        content = m.get("text") or ""
        if m.get("image") and "[photo]" not in content.lower():
            content = f"{content} [photo]".strip() if content else "[sent a photo]"
        history.append({"role": role, "content": content})
    return history
