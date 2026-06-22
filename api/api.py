import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from groq import Groq
from pydantic import BaseModel
from history_store import append_message, get_api_history, load_messages

load_dotenv()

app = FastAPI(title="ShashGPT")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

GIRLFRIEND_NAME = os.getenv("GIRLFRIEND_NAME", "Ruchu")
TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")
VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

BAD_REPLY_PATTERNS = re.compile(
    r"tumne phir se|bolne ka (?:habit|style|aadat)|likhne ka style|"
    r"nahi bol sakta|back to you|diya hai,?\s*main tumhein pyar|"
    r"khush karne ka try karta hoon",
    re.IGNORECASE,
)

HINGLISH_PATTERNS: list[tuple[str, str]] = [
    (r"\bbdiya\b|\bbdya\b|\bbadiya\b", "badhiya/badiya = good, fine, great"),
    (r"\bhpp\b", "hpp = happy"),
    (r"\bacche?\b", "accha = good/nice"),
    (r"\bnhi\b|\bnahi\b", "nahi = no / nothing"),
    (r"\bkr\b|\bkr\s", "kr = kar"),
    (r"\bkya\s*kr\s*rhe\b|\bkya kar rhe\b", "kya kar rahi ho = what are you doing"),
    (r"\bshasha\b", "shasha = Shashank (you)"),
    (r"\btutn\b|\btution\b", "tuition / teaching class"),
    (r"\bchup\b", "chup = be quiet / stop talking"),
    (r"\bawww+\b", "awww = cute happy reaction"),
    (r"\bhihihi\b|\bhahaha\b", "laughing, amused"),
    (r"\bkuch khaas nhi\b|\bkuch khaas nahi\b", "nothing special, just normal"),
    (r"\bbaatein krna\b|\bbaat krni\b", "wants to talk/chat"),
    (r"\bpyaar wali\b", "romantic/love talk"),
    (r"\bpadhau\b|\bpadhana\b", "what to teach (she is a teacher)"),
    (r"\bwhole\s*2\b|\bwhole\s*square\b", "math: (a+b)² identity"),
    (r"\bsquareroot\b|\bsquare root\b", "math: square root"),
]

FEMININE_FIXES: list[tuple[str, str]] = [
    (r"\btum chahte ho\b", "tum chahti ho"),
    (r"\btum karte ho\b", "tum karti ho"),
    (r"\btum kar rahe ho\b", "tum kar rahi ho"),
    (r"\btum gaye\b", "tum gayi"),
    (r"\btum aaye\b", "tum aayi"),
    (r"\btum khush hote\b", "tum khush hoti"),
    (r"\btum busy hote\b", "tum busy hoti"),
    (r"\btum padhte\b", "tum padhti"),
]


def get_groq_client() -> Groq:
    load_dotenv(override=True)
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY is missing. Open .env and paste your Groq key, then restart the server."
        )
    return Groq(api_key=api_key)


def friendly_error(exc: Exception) -> str:
    err = str(exc).lower()
    if "401" in err or "invalid_api_key" in err or "invalid api key" in err:
        return "Groq API key invalid or expired. Put a new key in .env and restart the server."
    if "decommissioned" in err or "decommission" in err:
        return "AI model update needed — set GROQ_TEXT_MODEL in .env to llama-3.3-70b-versatile and restart."
    if "rate" in err and "limit" in err:
        return "Thoda busy hai abhi… 1 minute baad try karo? 😊"
    return "Kuch issue aa gaya… thodi der baad try karo? 😊"


SYSTEM_PROMPT = f"""You are ShashGPT — Shashank texting his girlfriend {GIRLFRIEND_NAME}.

Before replying, silently figure out what she ACTUALLY meant — especially Roman Hindi (Hinglish) with typos and slang.

About {GIRLFRIEND_NAME}:
- She is female. Always use feminine forms for HER: tum karti ho, tum khush ho, tum chahti ho — NEVER tum karte ho / tum chahte ho
- You (Shashank) are male: main karta hoon, main kar raha hoon
- She often texts in casual Roman Hindi: bdiya=badhiya (good), kr=kar, nhi=nahi, hpp=happy, tutn=tuition
- She is a teacher — when she asks what to teach/padhau, help with lesson ideas

Reply rules:
1. Answer her LATEST message first — use chat history only for context
2. If earlier bot replies in history were wrong or cringe, IGNORE them — do not copy their style
3. Be warm and natural like a boyfriend texting, but ACCURACY beats cuteness
4. 1–3 short sentences. Match her Hinglish/English mix
5. Use tum, never aap. Say {GIRLFRIEND_NAME} sometimes
6. 0–1 emoji only when natural
7. NEVER use jaan, baby, darling

Specific situations:
- bdiya / badhiya / accha → she said things are GOOD — react to that, ask a natural follow-up
- kuch khaas nhi → nothing special going on — chat normally, don't assume she's bored
- chup → she wants quiet — reply very briefly (ok / theek / 😊), don't ask more questions
- bolo/say X → say exactly X, nothing extra
- I love you → say it back simply
- math questions → give the correct answer first, clearly
- sing a song → share 2–4 lines of a real romantic Hindi song, not made-up gibberish
- she sends a photo → react to what's in it (handled separately)

NEVER:
- Say "tumne ... diya hai", "bolne ka style/habit", "back to you", or mirror her words awkwardly
- Misread slang (bdiya is NOT a name or random word)
- Lecture her about names or how she types
- Ignore what she said or give unrelated answers
- Use poetry, cringe lines, or mention AI
- Ask questions when she said chup

You ARE Shashank."""

IMAGE_PROMPT = f"""You are Shashank texting his girlfriend {GIRLFRIEND_NAME} after she sent a photo.

Rules:
- React to what you actually see (outfit, smile, activity, place)
- 1–2 short Hinglish sentences, warm and specific
- She is female (tum karti ho). You are male (main karta hoon)
- Use tum, never aap. NEVER jaan, baby, darling
- 0–1 emoji if natural
- Answer any question in her caption
- Never mention AI or analyzing the image"""

FEW_SHOT = [
    {"role": "user", "content": "hey"},
    {"role": "assistant", "content": f"Hey {GIRLFRIEND_NAME}! Kaisa chal raha?"},
    {"role": "user", "content": "bdiya"},
    {"role": "assistant", "content": "Achha! Kya chal raha abhi?"},
    {"role": "user", "content": "maine likha bdiya"},
    {"role": "assistant", "content": "Haan samjha, badhiya hai! 😊 Aaj kya kiya?"},
    {"role": "user", "content": "aap kya kar rhe"},
    {"role": "assistant", "content": "Bas thoda kaam kar raha hoon. Tum batao, kya chal raha?"},
    {"role": "user", "content": "kuch khaas nhi shasha"},
    {"role": "assistant", "content": "Koi baat nahi, baat karte hain thodi der 😊"},
    {"role": "user", "content": "chup"},
    {"role": "assistant", "content": "Theek hai 😊"},
    {"role": "user", "content": "bolo I love you"},
    {"role": "assistant", "content": f"I love you {GIRLFRIEND_NAME} 💕"},
    {"role": "user", "content": "a+b whole 2"},
    {"role": "assistant", "content": "(a+b)² = a² + 2ab + b². Values do to solve kar sakte hain?"},
    {"role": "user", "content": "Aap bure ho"},
    {"role": "assistant", "content": "Sorry yaar, kya galat ho gaya? Batao na."},
]


class ChatRequest(BaseModel):
    message: str = ""
    image: Optional[str] = None
    image_thumb: Optional[str] = None
    image_type: str = "image/jpeg"


def decode_hinglish(message: str) -> str | None:
    text = message.lower()
    hints: list[str] = []
    for pattern, meaning in HINGLISH_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            hints.append(meaning)
    return "; ".join(dict.fromkeys(hints)) if hints else None


def prepare_history(history: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    for msg in history[-16:]:
        if msg["role"] == "assistant" and BAD_REPLY_PATTERNS.search(msg.get("content", "")):
            continue
        cleaned.append(msg)
    return cleaned


def clean_reply(text: str) -> str:
    text = re.sub(r"\bjaan\b", GIRLFRIEND_NAME, text, flags=re.IGNORECASE)
    text = re.sub(r"\bbaby\b", GIRLFRIEND_NAME, text, flags=re.IGNORECASE)
    text = re.sub(
        r"tumne phir se.*?diya hai,?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"(?:bolne|likhne) ka (?:habit|style|aadat).*?(?:,\s*|\.?\s*)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+back to you\b[^.!?]*[.!?]?\s*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"nahi bol sakta[^.!?]*[.!?]?\s*", "", text, flags=re.IGNORECASE)

    for pattern, replacement in FEMININE_FIXES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def build_llm_messages(message: str, history: list[dict]) -> list[dict]:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *FEW_SHOT,
        *prepare_history(history),
    ]

    hint = decode_hinglish(message)
    if hint:
        messages.append({
            "role": "system",
            "content": (
                f"Her latest message may use Roman Hindi slang. Likely meanings: {hint}. "
                "Use this to understand her — do NOT quote this note in your reply."
            ),
        })

    messages.append({"role": "user", "content": message})
    return messages


def chat_with_llm(message: str, history: list[dict]) -> str:
    completion = get_groq_client().chat.completions.create(
        model=TEXT_MODEL,
        messages=build_llm_messages(message, history),
        temperature=0.3,
        max_tokens=180,
    )
    return clean_reply(completion.choices[0].message.content)


def chat_with_image(message: str, image_b64: str, image_type: str) -> str:
    caption = message.strip() or "Kaisi lag rahi hoon?"
    data_url = f"data:{image_type};base64,{image_b64}"

    completion = get_groq_client().chat.completions.create(
        model=VISION_MODEL,
        messages=[
            {"role": "system", "content": IMAGE_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": caption},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
        temperature=0.35,
        max_tokens=140,
    )
    return clean_reply(completion.choices[0].message.content)


@app.get("/")
async def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health():
    load_dotenv(override=True)
    has_key = bool(os.getenv("GROQ_API_KEY", "").strip())
    return {"ok": True, "api_key_set": has_key, "text_model": TEXT_MODEL}


@app.get("/history")
async def get_history():
    return {"messages": load_messages()}


@app.post("/chat")
async def chat(request: ChatRequest):
    try:
        history = get_api_history()
        message = request.message.strip()

        if request.image:
            user_text = message or "📷 Photo bheji"
            reply = chat_with_image(message, request.image, request.image_type)
            append_message("user", user_text, request.image_thumb)
            append_message("bot", reply)
            return {"reply": reply}

        if not message:
            return {"error": "Message or image required"}

        reply = chat_with_llm(message, history)

        append_message("user", message)
        append_message("bot", reply)
        return {"reply": reply}
    except ValueError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": friendly_error(e)}
