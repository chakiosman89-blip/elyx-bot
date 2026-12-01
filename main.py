# ============================================================
# ELYX AI DEVELOPER — CORE ENGINE
# PART 1: IMPORTS, CONFIGURATION & DATA SYSTEM
# ============================================================

import os
import sys
import re
import json
import ast
import time
import uuid
import copy
import shutil
import asyncio
import logging
import traceback
import importlib
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Optional

import discord
from discord.ext import commands
import aiohttp

from google import genai


# ============================================================
# 1. ENVIRONMENT CONFIGURATION
# ============================================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()

GITHUB_REPO = os.getenv(
    "GITHUB_REPO",
    "chakiosman89-blip/elyx-bot"
).strip()

OWNER_ID = os.getenv("OWNER_ID", "").strip()

HARD_ACCESS_ID = 1572448688700391454

ALLOWED_IDS = {HARD_ACCESS_ID}

if OWNER_ID.isdigit():
    ALLOWED_IDS.add(int(OWNER_ID))

PREFIX = "-"

BOT_NAME = "Elyx AI Developer"
BOT_VERSION = "2.0.0"


# ============================================================
# 2. DIRECTORIES
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "bot_data"
COGS_DIR = BASE_DIR / "cogs"
BACKUP_DIR = BASE_DIR / "backups"
TEMP_DIR = BASE_DIR / "temp"

for folder in (
    DATA_DIR,
    COGS_DIR,
    BACKUP_DIR,
    TEMP_DIR
):
    folder.mkdir(parents=True, exist_ok=True)


# ============================================================
# 3. DATA FILES
# ============================================================

MEMORY_FILE = DATA_DIR / "user_memories.json"
CONVERSATION_FILE = DATA_DIR / "conversations.json"
BEHAVIOR_FILE = DATA_DIR / "bot_behavior.json"
FEATURES_FILE = DATA_DIR / "dynamic_modules.json"
SCHEDULE_FILE = DATA_DIR / "scheduled_tasks.json"
ERROR_FILE = DATA_DIR / "error_history.json"
SETTINGS_FILE = DATA_DIR / "settings.json"


# ============================================================
# 4. LOGGING SYSTEM
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger("ELYX")


# ============================================================
# 5. SAFE JSON DATA SYSTEM
# ============================================================

def load_json(file_path, default=None):
    if default is None:
        default = {}

    try:
        if not file_path.exists():
            return copy.deepcopy(default)

        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        return data

    except Exception as error:
        logger.error(
            "JSON LOAD ERROR | %s | %s",
            file_path.name,
            error
        )
        return copy.deepcopy(default)


def save_json(file_path, data):
    temporary_file = file_path.with_suffix(
        file_path.suffix + ".tmp"
    )

    try:
        file_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with temporary_file.open(
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=4
            )

        temporary_file.replace(file_path)
        return True

    except Exception as error:
        logger.error(
            "JSON SAVE ERROR | %s | %s",
            file_path.name,
            error
        )

        try:
            if temporary_file.exists():
                temporary_file.unlink()
        except Exception:
            pass

        return False


# ============================================================
# 6. INITIAL DATA
# ============================================================

USER_MEMORIES = load_json(MEMORY_FILE, {})
CONVERSATIONS = load_json(CONVERSATION_FILE, {})
BOT_BEHAVIOR = load_json(
    BEHAVIOR_FILE,
    {
        "mute_all": False,
        "ignored_users": [],
        "forced_replies": [],
        "custom_instructions": [],
        "reply_only_when_addressed": True,
        "avoid_unnecessary_acknowledgements": True
    }
)

DYNAMIC_MODULES = load_json(FEATURES_FILE, {})
SCHEDULED_TASKS = load_json(SCHEDULE_FILE, {})
ERROR_HISTORY = load_json(ERROR_FILE, [])
BOT_SETTINGS = load_json(SETTINGS_FILE, {})


# ============================================================
# 7. RUNTIME STATE
# ============================================================

CHANNEL_CHAT_HISTORY = {}
ACTIVE_SESSIONS = {}
ACTIVE_FEATURES = {}
REGISTERED_COMMANDS = set()
REGISTERED_LISTENERS = set()

LAST_RUNTIME_ERROR = None
BOT_START_TIME = time.time()

AI_CLIENT = None

if GEMINI_API_KEY:
    try:
        AI_CLIENT = genai.Client(
            api_key=GEMINI_API_KEY
        )
    except Exception as error:
        logger.error("GEMINI CLIENT INIT FAILED: %s", error)


# ============================================================
# 8. DISCORD BOT INITIALIZATION
# ============================================================

intents = discord.Intents.all()

bot = commands.Bot(
    command_prefix=PREFIX,
    intents=intents,
    help_command=None,
    case_insensitive=True
)

bot.remove_command("help")


logger.info("%s CORE INITIALIZED", BOT_NAME)
logger.info("Version: %s", BOT_VERSION)
logger.info("Data directory: %s", DATA_DIR)

# ============================================================
# PART 2: MEMORY, BEHAVIOR, BACKUP & ERROR MANAGEMENT
# ============================================================


# ============================================================
# 9. DATA VALIDATION
# ============================================================

if not isinstance(USER_MEMORIES, dict):
    USER_MEMORIES = {}

if not isinstance(CONVERSATIONS, dict):
    CONVERSATIONS = {}

if not isinstance(BOT_BEHAVIOR, dict):
    BOT_BEHAVIOR = {}

if not isinstance(DYNAMIC_MODULES, dict):
    DYNAMIC_MODULES = {}

if not isinstance(SCHEDULED_TASKS, dict):
    SCHEDULED_TASKS = {}

if not isinstance(ERROR_HISTORY, list):
    ERROR_HISTORY = []

if not isinstance(BOT_SETTINGS, dict):
    BOT_SETTINGS = {}


DEFAULT_BEHAVIOR = {
    "mute_all": False,
    "ignored_users": [],
    "forced_replies": [],
    "custom_instructions": [],
    "reply_only_when_addressed": True,
    "avoid_unnecessary_acknowledgements": True,
    "disabled_features": [],
    "user_rules": {}
}

for key, value in DEFAULT_BEHAVIOR.items():
    BOT_BEHAVIOR.setdefault(key, copy.deepcopy(value))


# ============================================================
# 10. ASYNC DATA LOCKS
# ============================================================

DATA_LOCK = asyncio.Lock()
MEMORY_LOCK = asyncio.Lock()
CONVERSATION_LOCK = asyncio.Lock()
ERROR_LOCK = asyncio.Lock()


# ============================================================
# 11. TIME & ID UTILITIES
# ============================================================

def current_timestamp():
    return datetime.now(timezone.utc).isoformat()


def generate_id():
    return uuid.uuid4().hex


def normalize_text(value):
    if not isinstance(value, str):
        return ""

    return re.sub(
        r"\s+",
        " ",
        value.strip()
    )


def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ============================================================
# 12. PERMISSION SYSTEM
# ============================================================

def is_authorized(member):
    if member is None:
        return False

    if getattr(member, "id", None) in ALLOWED_IDS:
        return True

    roles = getattr(member, "roles", [])

    return any(
        getattr(role, "id", None) in ALLOWED_IDS
        for role in roles
    )


def is_owner_or_hard_access(member):
    return is_authorized(member)


def can_use_normal_features(member):
    if member is None:
        return False

    return not getattr(member, "bot", False)


# ============================================================
# 13. USER MEMORY ENGINE
# ============================================================

def get_user_memory(user_id):
    user_id = str(user_id)

    memory = USER_MEMORIES.get(user_id, {})

    if isinstance(memory, str):
        memory = {
            "facts": [memory] if memory else [],
            "instructions": [],
            "updated_at": current_timestamp()
        }

    if not isinstance(memory, dict):
        memory = {}

    memory.setdefault("facts", [])
    memory.setdefault("instructions", [])
    memory.setdefault("updated_at", current_timestamp())

    if not isinstance(memory["facts"], list):
        memory["facts"] = []

    if not isinstance(memory["instructions"], list):
        memory["instructions"] = []

    USER_MEMORIES[user_id] = memory

    return memory


async def save_user_memory(user_id, memory):
    async with MEMORY_LOCK:
        user_id = str(user_id)

        if not isinstance(memory, dict):
            return False

        memory["updated_at"] = current_timestamp()

        USER_MEMORIES[user_id] = memory

        return save_json(
            MEMORY_FILE,
            USER_MEMORIES
        )


async def add_user_memory(user_id, fact):
    fact = normalize_text(fact)

    if not fact:
        return False

    async with MEMORY_LOCK:
        memory = get_user_memory(user_id)

        facts = memory["facts"]

        if fact not in facts:
            facts.append(fact)

        memory["facts"] = facts[-100:]
        memory["updated_at"] = current_timestamp()

        return save_json(
            MEMORY_FILE,
            USER_MEMORIES
        )


async def add_user_instruction(user_id, instruction):
    instruction = normalize_text(instruction)

    if not instruction:
        return False

    async with MEMORY_LOCK:
        memory = get_user_memory(user_id)

        instructions = memory["instructions"]

        if instruction not in instructions:
            instructions.append(instruction)

        memory["instructions"] = instructions[-100:]
        memory["updated_at"] = current_timestamp()

        return save_json(
            MEMORY_FILE,
            USER_MEMORIES
        )


def get_user_instructions(user_id):
    memory = get_user_memory(user_id)

    return memory.get("instructions", [])


def get_memory_context(user_id):
    memory = get_user_memory(user_id)

    facts = memory.get("facts", [])
    instructions = memory.get("instructions", [])

    return {
        "facts": facts[-30:],
        "instructions": instructions[-30:]
    }


# ============================================================
# 14. CONVERSATION MEMORY ENGINE
# ============================================================

MAX_CONVERSATION_MESSAGES = 60


def get_conversation_key(guild_id, channel_id, user_id):
    return f"{guild_id}:{channel_id}:{user_id}"


def get_conversation(
    guild_id,
    channel_id,
    user_id
):
    key = get_conversation_key(
        guild_id,
        channel_id,
        user_id
    )

    conversation = CONVERSATIONS.get(key, {})

    if not isinstance(conversation, dict):
        conversation = {}

    conversation.setdefault("messages", [])
    conversation.setdefault("summary", "")
    conversation.setdefault("updated_at", current_timestamp())

    if not isinstance(conversation["messages"], list):
        conversation["messages"] = []

    CONVERSATIONS[key] = conversation

    return conversation


async def add_conversation_message(
    guild_id,
    channel_id,
    user_id,
    role,
    content
):
    content = normalize_text(content)

    if not content:
        return False

    async with CONVERSATION_LOCK:
        conversation = get_conversation(
            guild_id,
            channel_id,
            user_id
        )

        conversation["messages"].append({
            "role": role,
            "content": content[:4000],
            "timestamp": current_timestamp()
        })

        conversation["messages"] = conversation[
            "messages"
        ][-MAX_CONVERSATION_MESSAGES:]

        conversation["updated_at"] = current_timestamp()

        return save_json(
            CONVERSATION_FILE,
            CONVERSATIONS
        )


def get_conversation_context(
    guild_id,
    channel_id,
    user_id,
    limit=20
):
    conversation = get_conversation(
        guild_id,
        channel_id,
        user_id
    )

    return {
        "summary": conversation.get("summary", ""),
        "messages": conversation.get("messages", [])[-limit:]
    }


async def update_conversation_summary(
    guild_id,
    channel_id,
    user_id,
    summary
):
    summary = normalize_text(summary)

    async with CONVERSATION_LOCK:
        conversation = get_conversation(
            guild_id,
            channel_id,
            user_id
        )

        conversation["summary"] = summary[:5000]
        conversation["updated_at"] = current_timestamp()

        return save_json(
            CONVERSATION_FILE,
            CONVERSATIONS
        )


# ============================================================
# 15. PERMANENT BEHAVIOR RULES
# ============================================================

def get_behavior_rules():
    return BOT_BEHAVIOR


async def save_behavior_rules():
    async with DATA_LOCK:
        return save_json(
            BEHAVIOR_FILE,
            BOT_BEHAVIOR
        )


async def add_behavior_instruction(instruction):
    instruction = normalize_text(instruction)

    if not instruction:
        return False

    rules = BOT_BEHAVIOR.setdefault(
        "custom_instructions",
        []
    )

    if instruction not in rules:
        rules.append(instruction)

    BOT_BEHAVIOR["custom_instructions"] = rules[-200:]

    return await save_behavior_rules()


async def remove_behavior_instruction(instruction):
    instruction = normalize_text(instruction)

    rules = BOT_BEHAVIOR.get(
        "custom_instructions",
        []
    )

    BOT_BEHAVIOR["custom_instructions"] = [
        rule for rule in rules
        if rule != instruction
    ]

    return await save_behavior_rules()


def get_active_behavior_context(user_id):
    memory = get_user_memory(user_id)

    return {
        "global_rules": BOT_BEHAVIOR.get(
            "custom_instructions",
            []
        ),
        "user_rules": memory.get(
            "instructions",
            []
        ),
        "avoid_unnecessary_acknowledgements": (
            BOT_BEHAVIOR.get(
                "avoid_unnecessary_acknowledgements",
                True
            )
        ),
        "reply_only_when_addressed": (
            BOT_BEHAVIOR.get(
                "reply_only_when_addressed",
                True
            )
        )
    }


# ============================================================
# 16. BACKUP MANAGER
# ============================================================

MAX_BACKUPS = 20


def create_backup(file_path):
    try:
        file_path = Path(file_path)

        if not file_path.exists():
            return None

        BACKUP_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        backup_name = (
            f"{file_path.stem}_{timestamp}"
            f"{file_path.suffix}"
        )

        backup_path = BACKUP_DIR / backup_name

        shutil.copy2(
            file_path,
            backup_path
        )

        backups = sorted(
            BACKUP_DIR.glob(f"{file_path.stem}_*"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        )

        for old_backup in backups[MAX_BACKUPS:]:
            try:
                old_backup.unlink()
            except OSError:
                logger.warning(
                    "BACKUP CLEANUP FAILED: %s",
                    old_backup.name
                )

        logger.info(
            "BACKUP CREATED: %s",
            backup_path.name
        )

        return backup_path

    except Exception:
        logger.exception("BACKUP CREATION FAILED")
        return None


def restore_backup(backup_path, destination_path):
    try:
        backup_path = Path(backup_path)
        destination_path = Path(destination_path)

        if not backup_path.exists():
            return False

        destination_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            backup_path,
            destination_path
        )

        logger.warning(
            "BACKUP RESTORED: %s",
            destination_path.name
        )

        return True

    except Exception:
        logger.exception("BACKUP RESTORE FAILED")
        return False


# ============================================================
# 17. ERROR MANAGER
# ============================================================

async def record_error(
    source,
    error,
    details=None
):
    error_entry = {
        "id": generate_id(),
        "source": str(source)[:200],
        "error": str(error)[:2000],
        "details": str(details or "")[:4000],
        "timestamp": current_timestamp(),
        "status": "detected"
    }

    async with ERROR_LOCK:
        ERROR_HISTORY.append(error_entry)

        while len(ERROR_HISTORY) > 500:
            ERROR_HISTORY.pop(0)

        save_json(
            ERROR_FILE,
            ERROR_HISTORY
        )

    logger.error(
        "ELYX ERROR | %s | %s",
        source,
        error
    )

    return error_entry["id"]


async def update_error_status(error_id, status):
    async with ERROR_LOCK:
        for entry in reversed(ERROR_HISTORY):
            if entry.get("id") == error_id:
                entry["status"] = str(status)
                entry["updated_at"] = current_timestamp()

                return save_json(
                    ERROR_FILE,
                    ERROR_HISTORY
                )

    return False


def get_recent_errors(limit=20):
    return ERROR_HISTORY[-limit:]


# ============================================================
# 18. RUNTIME HEALTH INFORMATION
# ============================================================

def get_runtime_status():
    return {
        "bot_name": BOT_NAME,
        "version": BOT_VERSION,
        "uptime_seconds": int(
            time.time() - BOT_START_TIME
        ),
        "discord_connected": bot.is_ready(),
        "gemini_configured": bool(GEMINI_API_KEY),
        "groq_configured": bool(GROQ_API_KEY),
        "github_configured": bool(GITHUB_TOKEN),
        "memory_users": len(USER_MEMORIES),
        "conversation_sessions": len(CONVERSATIONS),
        "installed_modules": len(DYNAMIC_MODULES),
        "recorded_errors": len(ERROR_HISTORY)
    }


logger.info("PART 2 SYSTEMS INITIALIZED")

# ============================================================
# PART 3: ADVANCED AI BRAIN & PROVIDER MANAGER
# ============================================================


# ============================================================
# 19. AI CONFIGURATION
# ============================================================

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b"
).strip()

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
).strip()

AI_TIMEOUT = 25
AI_MAX_RETRIES = 2
AI_MAX_OUTPUT_TOKENS = 4000

AI_PROVIDER_STATUS = {
    "groq": {
        "available": bool(GROQ_API_KEY),
        "last_error": None,
        "last_success": None
    },
    "gemini": {
        "available": bool(GEMINI_API_KEY),
        "last_error": None,
        "last_success": None
    }
}


# ============================================================
# 20. AI SYSTEM PROMPT
# ============================================================

MASTER_SYSTEM_PROMPT = """
You are ELYX AI DEVELOPER, an advanced Discord AI assistant.

IDENTITY:
- Your name is Elyx.
- Understand Hindi, Roman Hindi, Hinglish and English.
- Understand spelling mistakes, short messages and incomplete sentences.
- Follow the user's actual intention, not just individual keywords.

BEHAVIOR:
- Follow saved instructions consistently.
- Never give unnecessary OK, Okay, Acha or similar acknowledgements.
- Do not reply when a reply is unnecessary.
- Keep responses concise when the user prefers short replies.
- Respect stop, cancel, disable and delete instructions.
- Never pretend an action succeeded when it failed.
- Never invent completed work.

UNDERSTANDING:
- Read conversation history before deciding what the user means.
- Use saved user memory and active behavior rules.
- Understand references to earlier messages.
- Distinguish one-time requests from permanent instructions.
- Ask one short clarification only when essential information is missing.

FEATURE CREATION:
- Understand the exact requested feature.
- Do not add unrelated features.
- Do not create duplicates.
- Prefer modifying an existing feature when requested.
- Plan the complete feature before implementation.
- Consider permissions, privacy and error handling.

PERMISSIONS:
- Normal members can use harmless chat, games, jokes,
  planning and entertainment.
- Administrative, security-sensitive and code-changing
  actions require Hard Access.
- Never bypass permission checks.

RELIABILITY:
- Never claim code was tested unless it was tested.
- Never claim a Discord action succeeded without verification.
- Never expose API keys, tokens or private credentials.
- If information is uncertain, clearly say so.

OUTPUT:
- Use natural, clear and simple language.
- Match the language used by the person.
- Avoid repetitive acknowledgements.
"""


# ============================================================
# 21. AI RESPONSE EXTRACTION
# ============================================================

def extract_ai_text(response):
    if response is None:
        return ""

    if isinstance(response, str):
        return response.strip()

    try:
        choices = response.get("choices", [])

        if choices:
            message = choices[0].get("message", {})
            content = message.get("content", "")

            if isinstance(content, str):
                return content.strip()

    except Exception:
        pass

    try:
        text_value = getattr(response, "text", None)

        if text_value:
            return str(text_value).strip()
    except Exception:
        pass

    return ""


def extract_json_from_text(text_value):
    if not text_value:
        return None

    text_value = str(text_value).strip()

    text_value = re.sub(
        r"^```(?:json)?\s*",
        "",
        text_value,
        flags=re.IGNORECASE
    )

    text_value = re.sub(
        r"\s*```$",
        "",
        text_value
    )

    try:
        return json.loads(text_value)
    except json.JSONDecodeError:
        pass

    start = text_value.find("{")
    end = text_value.rfind("}")

    if start == -1 or end <= start:
        return None

    try:
        return json.loads(
            text_value[start:end + 1]
        )
    except json.JSONDecodeError:
        return None


# ============================================================
# 22. GROQ PROVIDER
# ============================================================

async def groq_generate(
    messages,
    temperature=0.5,
    max_tokens=AI_MAX_OUTPUT_TOKENS
):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing")

    payload = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    timeout = aiohttp.ClientTimeout(
        total=AI_TIMEOUT
    )

    async with aiohttp.ClientSession(
        timeout=timeout
    ) as session:

        async with session.post(
            GROQ_API_URL,
            headers=headers,
            json=payload
        ) as response:

            response_text = await response.text()

            if response.status != 200:
                raise RuntimeError(
                    f"Groq HTTP {response.status}: "
                    f"{response_text[:500]}"
                )

            try:
                data = json.loads(response_text)
            except json.JSONDecodeError:
                raise RuntimeError(
                    "Groq returned invalid JSON"
                )

            result = extract_ai_text(data)

            if not result:
                raise RuntimeError(
                    "Groq returned an empty response"
                )

            return result


# ============================================================
# 23. GEMINI PROVIDER
# ============================================================

async def gemini_generate(
    messages,
    temperature=0.5,
    max_tokens=AI_MAX_OUTPUT_TOKENS
):
    if not GEMINI_API_KEY or AI_CLIENT is None:
        raise RuntimeError("Gemini is not configured")

    formatted_messages = []

    for message in messages:
        role = message.get("role", "user")
        content = message.get("content", "")

        if role == "system":
            formatted_messages.append(
                f"System instruction:\n{content}"
            )
        else:
            formatted_messages.append(
                f"{role.upper()}:\n{content}"
            )

    prompt = "\n\n".join(formatted_messages)

    def generate_sync():
        return AI_CLIENT.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config={
                "temperature": temperature,
                "max_output_tokens": max_tokens
            }
        )

    response = await asyncio.wait_for(
        asyncio.to_thread(generate_sync),
        timeout=AI_TIMEOUT
    )

    result = extract_ai_text(response)

    if not result:
        raise RuntimeError(
            "Gemini returned an empty response"
        )

    return result


# ============================================================
# 24. PROVIDER RETRY SYSTEM
# ============================================================

async def call_provider(
    provider_name,
    messages,
    temperature=0.5,
    max_tokens=AI_MAX_OUTPUT_TOKENS
):
    provider_function = {
        "groq": groq_generate,
        "gemini": gemini_generate
    }.get(provider_name)

    if provider_function is None:
        raise ValueError("Unknown AI provider")

    last_error = None

    for attempt in range(AI_MAX_RETRIES + 1):
        try:
            result = await provider_function(
                messages,
                temperature=temperature,
                max_tokens=max_tokens
            )

            AI_PROVIDER_STATUS[provider_name][
                "last_success"
            ] = current_timestamp()

            AI_PROVIDER_STATUS[provider_name][
                "last_error"
            ] = None

            return result

        except Exception as error:
            last_error = error

            AI_PROVIDER_STATUS[provider_name][
                "last_error"
            ] = str(error)[:500]

            logger.warning(
                "%s AI ATTEMPT %s FAILED: %s",
                provider_name.upper(),
                attempt + 1,
                error
            )

            if attempt < AI_MAX_RETRIES:
                await asyncio.sleep(
                    min(2 ** attempt, 4)
                )

    raise RuntimeError(
        f"{provider_name} failed: {last_error}"
    )


# ============================================================
# 25. AUTOMATIC AI FALLBACK
# ============================================================

async def ask_ai(
    prompt,
    system_prompt=None,
    temperature=0.5,
    max_tokens=AI_MAX_OUTPUT_TOKENS
):
    messages = []

    messages.append({
        "role": "system",
        "content": (
            system_prompt or MASTER_SYSTEM_PROMPT
        )
    })

    if isinstance(prompt, list):
        messages.extend(prompt)
    else:
        messages.append({
            "role": "user",
            "content": str(prompt)
        })

    providers = []

    if GROQ_API_KEY:
        providers.append("groq")

    if GEMINI_API_KEY:
        providers.append("gemini")

    if not providers:
        raise RuntimeError(
            "No AI provider API key configured"
        )

    errors = []

    for provider_name in providers:
        try:
            result = await call_provider(
                provider_name,
                messages,
                temperature=temperature,
                max_tokens=max_tokens
            )

            logger.info(
                "AI RESPONSE SUCCESS: %s",
                provider_name
            )

            return result

        except Exception as error:
            errors.append(
                f"{provider_name}: {error}"
            )

            logger.error(
                "AI PROVIDER FAILED: %s",
                provider_name
            )

    error_message = " | ".join(errors)

    await record_error(
        "AI_PROVIDER_MANAGER",
        error_message
    )

    raise RuntimeError(
        "All configured AI providers failed"
    )


# ============================================================
# 26. AI JSON MODE
# ============================================================

async def ask_ai_json(
    prompt,
    system_prompt=None,
    temperature=0.2
):
    last_error = None

    for attempt in range(2):
        result = await ask_ai(
            prompt,
            system_prompt=system_prompt,
            temperature=temperature
        )

        parsed = extract_json_from_text(result)

        if isinstance(parsed, dict):
            return parsed

        last_error = "AI returned invalid JSON"

        prompt = (
            str(prompt)
            + "\n\nIMPORTANT: Return ONLY valid JSON. "
            "No markdown, no explanation."
        )

    await record_error(
        "AI_JSON_VALIDATOR",
        last_error
    )

    raise ValueError(last_error)


# ============================================================
# 27. AI STATUS
# ============================================================

def get_ai_status():
    return {
        "groq": {
            "configured": bool(GROQ_API_KEY),
            "model": GROQ_MODEL,
            **AI_PROVIDER_STATUS["groq"]
        },
        "gemini": {
            "configured": bool(GEMINI_API_KEY),
            "model": GEMINI_MODEL,
            **AI_PROVIDER_STATUS["gemini"]
        }
    }


logger.info("PART 3 AI BRAIN INITIALIZED")

# ============================================================
# PART 4: INTENT ENGINE & SMART UNDERSTANDING
# ============================================================


# ============================================================
# 28. INTENT TYPES
# ============================================================

INTENT_TYPES = {
    "CHAT",
    "INSTRUCTION",
    "MEMORY",
    "STOP",
    "GAME",
    "PLANNING",
    "ACTION",
    "FEATURE_CREATE",
    "FEATURE_MODIFY",
    "FEATURE_TOGGLE",
    "FEATURE_DELETE",
    "DEBUG",
    "SCHEDULE",
    "CLARIFY"
}


# ============================================================
# 29. INTENT KEYWORDS
# ============================================================

STOP_PHRASES = [
    "stop",
    "band kar",
    "band karo",
    "bas kar",
    "ab mat kar",
    "reply mat kar",
    "ignore kar",
    "rehne de",
    "cancel kar",
    "cancel karo",
    "rukh ja",
    "ruk ja"
]

INSTRUCTION_PHRASES = [
    "ab se",
    "hamesha",
    "aage se",
    "yaad rakh",
    "yaad rakhna",
    "remember this",
    "don't ever",
    "mat bolna",
    "short mein bol",
    "short reply",
    "reply short",
    "bina wajah reply mat dena"
]

FEATURE_CREATE_PHRASES = [
    "feature bana",
    "system bana",
    "system create",
    "ticket system",
    "help system",
    "panel bana",
    "button bana",
    "category bana",
    "channel bana",
    "cog bana",
    "command bana",
    "automatic system"
]

DEBUG_PHRASES = [
    "error fix",
    "fix kar",
    "bug fix",
    "code theek kar",
    "error solve",
    "debug kar",
    "problem solve"
]


def contains_any(text_value, phrases):
    text_value = normalize_text(
        text_value
    ).lower()

    return any(
        phrase in text_value
        for phrase in phrases
    )


# ============================================================
# 30. QUICK INTENT DETECTION
# ============================================================

def detect_quick_intent(message):
    text_value = normalize_text(
        message
    ).lower()

    if not text_value:
        return None

    if contains_any(
        text_value,
        STOP_PHRASES
    ):
        return "STOP"

    if contains_any(
        text_value,
        DEBUG_PHRASES
    ):
        return "DEBUG"

    if contains_any(
        text_value,
        FEATURE_CREATE_PHRASES
    ):
        return "FEATURE_CREATE"

    if contains_any(
        text_value,
        INSTRUCTION_PHRASES
    ):
        return "INSTRUCTION"

    return None


# ============================================================
# 31. INTENT OUTPUT VALIDATOR
# ============================================================

def normalize_intent_result(data):
    if not isinstance(data, dict):
        return {
            "intent": "CHAT",
            "confidence": 0.0,
            "reply": True,
            "persistent": False,
            "requires_hard_access": False,
            "description": "",
            "requirements": {},
            "reason": "Invalid intent result"
        }

    intent = str(
        data.get("intent", "CHAT")
    ).upper().strip()

    if intent not in INTENT_TYPES:
        intent = "CHAT"

    confidence = data.get(
        "confidence",
        0.5
    )

    try:
        confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = 0.5

    confidence = max(
        0.0,
        min(1.0, confidence)
    )

    requirements = data.get(
        "requirements",
        {}
    )

    if not isinstance(requirements, dict):
        requirements = {}

    return {
        "intent": intent,
        "confidence": confidence,
        "reply": bool(data.get("reply", True)),
        "persistent": bool(
            data.get("persistent", False)
        ),
        "requires_hard_access": bool(
            data.get("requires_hard_access", False)
        ),
        "description": str(
            data.get("description", "")
        )[:2000],
        "requirements": requirements,
        "reason": str(
            data.get("reason", "")
        )[:500]
    }


# ============================================================
# 32. AI INTENT CLASSIFIER
# ============================================================

async def classify_intent(
    user_message,
    user_id=None,
    conversation_context=None,
    memory_context=None
):
    user_message = normalize_text(
        user_message
    )

    if not user_message:
        return normalize_intent_result({})

    quick_intent = detect_quick_intent(
        user_message
    )

    # Clear stop instructions get priority.
    if quick_intent == "STOP":
        return normalize_intent_result({
            "intent": "STOP",
            "confidence": 1.0,
            "reply": False,
            "description": user_message
        })

    context = {
        "conversation": conversation_context or {},
        "memory": memory_context or {}
    }

    prompt = f"""
Analyze the user's message and identify their real intention.

USER MESSAGE:
{user_message}

AVAILABLE CONTEXT:
{json.dumps(context, ensure_ascii=False)[:10000]}

INTENT OPTIONS:
CHAT = Normal conversation.
INSTRUCTION = A permanent or ongoing behavior instruction.
MEMORY = Save or recall personal information.
STOP = Stop an existing action or behavior.
GAME = Play or continue a game.
PLANNING = Planning or organizing something.
ACTION = A one-time Discord action.
FEATURE_CREATE = Create a persistent feature.
FEATURE_MODIFY = Modify an existing feature.
FEATURE_TOGGLE = Enable or disable a feature.
FEATURE_DELETE = Delete a feature.
DEBUG = Fix or investigate an error.
SCHEDULE = Create a scheduled task.
CLARIFY = Essential information is missing.

IMPORTANT RULES:
1. A normal request like "roast me" is CHAT, not FEATURE_CREATE.
2. A game request is GAME, not FEATURE_CREATE.
3. "Ab se roast karna" is an ongoing INSTRUCTION.
4. A request to build a permanent ticket system is FEATURE_CREATE.
5. "Is feature ko change karo" is FEATURE_MODIFY.
6. "Is feature ko band karo" is FEATURE_TOGGLE.
7. Never invent requirements that the user did not provide.
8. Never mark harmless chat as requiring Hard Access.
9. Only server-impacting, security-sensitive or code-changing
   operations should require Hard Access.
10. Do not confuse a question about a feature with a request
    to create that feature.
11. Distinguish one-time actions from permanent systems.
12. Use previous context to understand incomplete references.

Return ONLY valid JSON:

{{
    "intent": "CHAT",
    "confidence": 0.95,
    "reply": true,
    "persistent": false,
    "requires_hard_access": false,
    "description": "What the user wants",
    "requirements": {{}},
    "reason": "Short explanation"
}}
"""

    try:
        result = await ask_ai_json(
            prompt,
            temperature=0.1
        )

        return normalize_intent_result(
            result
        )

    except Exception as error:
        await record_error(
            "INTENT_CLASSIFIER",
            error
        )

        # Safe fallback: do not execute an action
        # when intent classification fails.
        return normalize_intent_result({
            "intent": "CHAT",
            "confidence": 0.0,
            "reply": True,
            "description": user_message,
            "reason": "AI classification unavailable"
        })


# ============================================================
# 33. PERMISSION DECISION
# ============================================================

HARD_ACCESS_INTENTS = {
    "ACTION",
    "FEATURE_CREATE",
    "FEATURE_MODIFY",
    "FEATURE_TOGGLE",
    "FEATURE_DELETE",
    "DEBUG",
    "SCHEDULE"
}


def check_intent_permission(
    member,
    intent_data
):
    if not isinstance(intent_data, dict):
        return False

    intent = intent_data.get(
        "intent",
        "CHAT"
    )

    requires_access = (
        intent in HARD_ACCESS_INTENTS
        or intent_data.get(
            "requires_hard_access",
            False
        )
    )

    if not requires_access:
        return True

    return is_authorized(member)


# ============================================================
# 34. REQUIREMENT EXTRACTION
# ============================================================

async def extract_feature_requirements(
    user_request,
    conversation_context=None
):
    prompt = f"""
Convert the user's request into a precise feature blueprint.

USER REQUEST:
{user_request}

PREVIOUS CONTEXT:
{json.dumps(conversation_context or {}, ensure_ascii=False)[:8000]}

Extract only information supported by the request.

Return JSON with:

{{
    "feature_name": "",
    "purpose": "",
    "location": "",
    "components": [],
    "buttons": [],
    "commands": [],
    "permissions": {{}},
    "privacy": "",
    "user_flow": [],
    "staff_flow": [],
    "confirmation_required": [],
    "missing_information": [],
    "assumptions": [],
    "must_not_change": [],
    "success_conditions": []
}}

RULES:
- Do not invent extra features.
- Do not change existing server structure unnecessarily.
- Preserve exact requested categories and button names.
- Identify private-room permissions when requested.
- Separate required details from assumptions.
- List genuinely missing essential information.
- Never claim the feature has already been created.
"""

    result = await ask_ai_json(
        prompt,
        temperature=0.1
    )

    return result


# ============================================================
# 35. INTENT SUMMARY
# ============================================================

def get_intent_summary(intent_data):
    return {
        "intent": intent_data.get("intent"),
        "confidence": intent_data.get("confidence"),
        "description": intent_data.get("description"),
        "persistent": intent_data.get("persistent"),
        "requires_hard_access": intent_data.get(
            "requires_hard_access"
        )
    }


logger.info("PART 4 INTENT ENGINE INITIALIZED")

# ============================================================
# PART 5: INSTRUCTION FOLLOWING & STOP SYSTEM
# ============================================================


# ============================================================
# 36. ACTIVE TASK REGISTRY
# ============================================================

ACTIVE_TASKS = {}
STOPPED_TASKS = set()


def register_active_task(
    task_id,
    user_id,
    task_name,
    task_type="general"
):
    ACTIVE_TASKS[str(task_id)] = {
        "user_id": str(user_id),
        "task_name": str(task_name),
        "task_type": str(task_type),
        "started_at": current_timestamp(),
        "status": "running"
    }

    return str(task_id)


def get_active_task(task_id):
    return ACTIVE_TASKS.get(
        str(task_id)
    )


def is_task_stopped(task_id):
    return str(task_id) in STOPPED_TASKS


async def stop_active_task(
    task_id,
    reason="User requested stop"
):
    task_id = str(task_id)

    task = ACTIVE_TASKS.get(task_id)

    if not task:
        return False

    task["status"] = "stopped"
    task["stop_reason"] = str(reason)
    task["stopped_at"] = current_timestamp()

    STOPPED_TASKS.add(task_id)

    active_task = task.get("asyncio_task")

    if isinstance(active_task, asyncio.Task):
        if not active_task.done():
            active_task.cancel()

    return True


async def stop_user_tasks(user_id):
    user_id = str(user_id)

    stopped = []

    for task_id, task in list(
        ACTIVE_TASKS.items()
    ):
        if task.get("user_id") != user_id:
            continue

        if task.get("status") != "running":
            continue

        success = await stop_active_task(
            task_id,
            "User requested stop"
        )

        if success:
            stopped.append(task_id)

    return stopped


# ============================================================
# 37. INSTRUCTION STORAGE
# ============================================================

def normalize_instruction(instruction):
    instruction = normalize_text(
        instruction
    )

    instruction = instruction.strip(
        " .,!?:;"
    )

    return instruction[:1000]


async def save_permanent_instruction(
    user_id,
    instruction
):
    instruction = normalize_instruction(
        instruction
    )

    if not instruction:
        return False

    success = await add_user_instruction(
        user_id,
        instruction
    )

    if success:
        logger.info(
            "USER INSTRUCTION SAVED | USER: %s",
            user_id
        )

    return success


async def remove_permanent_instruction(
    user_id,
    instruction
):
    instruction = normalize_instruction(
        instruction
    )

    if not instruction:
        return False

    async with MEMORY_LOCK:
        memory = get_user_memory(user_id)

        old_instructions = memory.get(
            "instructions",
            []
        )

        new_instructions = [
            item for item in old_instructions
            if item.lower() != instruction.lower()
        ]

        if len(new_instructions) == len(old_instructions):
            return False

        memory["instructions"] = new_instructions
        memory["updated_at"] = current_timestamp()

        return save_json(
            MEMORY_FILE,
            USER_MEMORIES
        )


# ============================================================
# 38. INSTRUCTION CONTEXT BUILDER
# ============================================================

def build_instruction_context(user_id):
    instructions = get_user_instructions(
        user_id
    )

    global_instructions = BOT_BEHAVIOR.get(
        "custom_instructions",
        []
    )

    return {
        "permanent_user_instructions": instructions[-50:],
        "global_instructions": global_instructions[-100:],
        "behavior_settings": {
            "reply_only_when_addressed": BOT_BEHAVIOR.get(
                "reply_only_when_addressed",
                True
            ),
            "avoid_unnecessary_acknowledgements": BOT_BEHAVIOR.get(
                "avoid_unnecessary_acknowledgements",
                True
            ),
            "mute_all": BOT_BEHAVIOR.get(
                "mute_all",
                False
            )
        }
    }


# ============================================================
# 39. INSTRUCTION UNDERSTANDING
# ============================================================

async def understand_instruction(
    user_message,
    user_id
):
    prompt = f"""
Understand whether the user is giving a permanent instruction.

USER MESSAGE:
{user_message}

Return ONLY JSON:

{{
    "is_instruction": false,
    "instruction": "",
    "scope": "user",
    "action": "save",
    "confidence": 0.0
}}

RULES:
- "Ab se short reply dena" means save instruction.
- "Mujhe yaad rakhna" may mean save a personal fact.
- "Roast me" is a one-time request, not a permanent instruction.
- "Ab se sabko roast karna" is an ongoing instruction.
- "Stop" means stop, not save an instruction.
- "Is rule ko hata do" means remove an instruction.
- Never invent an instruction.
- Scope can be user or global.
- Global instructions require Hard Access.
- Only return save when the user clearly wants an ongoing rule.
"""

    result = await ask_ai_json(
        prompt,
        temperature=0.1
    )

    return {
        "is_instruction": bool(
            result.get("is_instruction", False)
        ),
        "instruction": normalize_instruction(
            result.get("instruction", "")
        ),
        "scope": str(
            result.get("scope", "user")
        ).lower(),
        "action": str(
            result.get("action", "save")
        ).lower(),
        "confidence": safe_int(
            result.get("confidence", 0)
        )
    }


# ============================================================
# 40. PROCESS PERMANENT INSTRUCTION
# ============================================================

async def process_instruction(
    member,
    user_message
):
    if member is None:
        return {
            "success": False,
            "message": "User information unavailable."
        }

    user_id = member.id

    try:
        instruction_data = await understand_instruction(
            user_message,
            user_id
        )

        if not instruction_data["is_instruction"]:
            return {
                "success": False,
                "message": "No permanent instruction detected."
            }

        if instruction_data["confidence"] < 1:
            return {
                "success": False,
                "message": "Instruction is unclear."
            }

        instruction = instruction_data[
            "instruction"
        ]

        if not instruction:
            return {
                "success": False,
                "message": "Instruction is empty."
            }

        scope = instruction_data["scope"]
        action = instruction_data["action"]

        if scope == "global":
            if not is_authorized(member):
                return {
                    "success": False,
                    "message": "Hard Access required for global instructions."
                }

            if action == "remove":
                success = await remove_behavior_instruction(
                    instruction
                )
            else:
                success = await add_behavior_instruction(
                    instruction
                )

        else:
            if action == "remove":
                success = await remove_permanent_instruction(
                    user_id,
                    instruction
                )
            else:
                success = await save_permanent_instruction(
                    user_id,
                    instruction
                )

        return {
            "success": bool(success),
            "message": (
                "Instruction updated successfully."
                if success
                else "Instruction could not be updated."
            ),
            "instruction": instruction,
            "scope": scope,
            "action": action
        }

    except Exception as error:
        await record_error(
            "PROCESS_INSTRUCTION",
            error
        )

        return {
            "success": False,
            "message": "Instruction processing failed."
        }


# ============================================================
# 41. STOP REQUEST HANDLER
# ============================================================

async def process_stop_request(
    member,
    user_message
):
    if member is None:
        return {
            "success": False,
            "stopped_tasks": []
        }

    text_value = normalize_text(
        user_message
    ).lower()

    if not contains_any(
        text_value,
        STOP_PHRASES
    ):
        return {
            "success": False,
            "stopped_tasks": []
        }

    stopped_tasks = await stop_user_tasks(
        member.id
    )

    return {
        "success": True,
        "stopped_tasks": stopped_tasks,
        "message": (
            "Active tasks stopped."
            if stopped_tasks
            else "No active tasks were running."
        )
    }


# ============================================================
# 42. INSTRUCTION SUMMARY
# ============================================================

def get_instruction_summary(user_id):
    instructions = get_user_instructions(
        user_id
    )

    return {
        "user_id": str(user_id),
        "total_instructions": len(instructions),
        "instructions": instructions[-50:]
    }


logger.info("PART 5 INSTRUCTION SYSTEM INITIALIZED")

# ============================================================
# PART 6: DISCORD MESSAGE HANDLER
# ============================================================


# ============================================================
# 43. MESSAGE UTILITIES
# ============================================================

def is_bot_mentioned(message):
    if bot.user is None:
        return False

    return bot.user in message.mentions


def is_reply_to_bot(message):
    reference = message.reference

    if not reference:
        return False

    resolved = reference.resolved

    if resolved is None:
        return False

    return (
        hasattr(resolved, "author")
        and resolved.author.id == bot.user.id
    )


def should_respond(message):
    if message.author.bot:
        return False

    if BOT_BEHAVIOR.get("mute_all", False):
        return False

    if str(message.author.id) in [
        str(uid) for uid in BOT_BEHAVIOR.get(
            "ignored_users", []
        )
    ]:
        return False

    if is_bot_mentioned(message):
        return True

    if is_reply_to_bot(message):
        return True

    if not BOT_BEHAVIOR.get(
        "reply_only_when_addressed",
        True
    ):
        return True

    forced_users = BOT_BEHAVIOR.get(
        "forced_replies",
        []
    )

    return str(message.author.id) in [
        str(uid) for uid in forced_users
    ]


# ============================================================
# 44. MESSAGE CONTEXT
# ============================================================

async def build_message_context(message):
    user_id = message.author.id

    conversation = get_conversation_context(
        message.guild.id if message.guild else 0,
        message.channel.id,
        user_id
    )

    memory = get_memory_context(user_id)

    instructions = build_instruction_context(
        user_id
    )

    return {
        "conversation": conversation,
        "memory": memory,
        "instructions": instructions,
        "guild_name": (
            message.guild.name
            if message.guild else "Direct Message"
        ),
        "channel_name": getattr(
            message.channel,
            "name",
            "DM"
        )
    }


# ============================================================
# 45. SAVE MESSAGE HISTORY
# ============================================================

async def save_message_history(
    message,
    assistant_reply=None
):
    guild_id = (
        message.guild.id
        if message.guild else 0
    )

    user_id = message.author.id
    channel_id = message.channel.id

    await add_conversation_message(
        guild_id,
        channel_id,
        user_id,
        "user",
        message.content
    )

    if assistant_reply:
        await add_conversation_message(
            guild_id,
            channel_id,
            user_id,
            "assistant",
            assistant_reply
        )


# ============================================================
# 46. BUILD CHAT PROMPT
# ============================================================

def build_chat_prompt(
    message,
    context,
    intent_data
):
    return f"""
You are Elyx AI Developer.

USER:
{message.author.display_name}

MESSAGE:
{message.content}

SERVER:
{context["guild_name"]}

CHANNEL:
{context["channel_name"]}

CONVERSATION HISTORY:
{context["conversation"]}

USER MEMORY:
{context["memory"]}

SAVED INSTRUCTIONS:
{context["instructions"]}

DETECTED INTENT:
{intent_data}

RULES:
- Understand Roman Hindi, Hinglish, Gujarati and common typos.
- Follow saved user instructions.
- Remember previous conversation context when available.
- Give short and clear answers unless detail is requested.
- Do not reply with unnecessary OK, Acha or similar acknowledgements.
- Never claim an action was completed if it was not.
- Do not invent server information.
- If the request is unclear, ask one useful question.
- Do not execute admin actions through chat responses.
- Be natural and helpful.
"""


# ============================================================
# 47. SEND SAFE DISCORD RESPONSE
# ============================================================

async def send_long_response(
    message,
    response
):
    response = str(response).strip()

    if not response:
        return False

    # Discord message limit protection
    chunks = [
        response[index:index + 1900]
        for index in range(
            0,
            len(response),
            1900
        )
    ]

    for chunk in chunks:
        await message.reply(
            chunk,
            mention_author=False
        )

    return True


# ============================================================
# 48. MAIN MESSAGE EVENT
# ============================================================

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if message.content.startswith(PREFIX):
        await bot.process_commands(message)
        return

    if not should_respond(message):
        return

    user_id = message.author.id

    try:
        async with message.channel.typing():

            context = await build_message_context(
                message
            )

            # Stop requests
            stop_result = await process_stop_request(
                message.author,
                message.content
            )

            if stop_result["success"]:
                if stop_result["stopped_tasks"]:
                    await message.reply(
                        "Active task stopped.",
                        mention_author=False
                    )
                return

            # Instruction understanding
            instruction_result = await process_instruction(
                message.author,
                message.content
            )

            if instruction_result.get("success"):
                await message.reply(
                    instruction_result["message"],
                    mention_author=False
                )

                await save_message_history(
                    message,
                    instruction_result["message"]
                )
                return

            # Intent detection
            intent_data = await classify_intent(
                message.content,
                user_id,
                context["conversation"],
                context["memory"]
            )

            # Respect silent intent
            if not intent_data.get("reply", True):
                return

            # Permission check
            permission = check_intent_permission(
                message.author,
                intent_data
            )

            if not permission:
                await message.reply(
                    "Is action ke liye Hard Access permission chahiye.",
                    mention_author=False
                )
                return

            # Feature/admin actions will be handled
            # by the dedicated action system in later parts.
            intent_name = intent_data.get(
                "intent",
                "CHAT"
            )

            if intent_name in HARD_ACCESS_INTENTS:
                await message.reply(
                    "Request samajh gaya. Action system abhi initialize nahi hua hai.",
                    mention_author=False
                )
                return

            # Normal AI conversation
            prompt = build_chat_prompt(
                message,
                context,
                intent_data
            )

            response = await ask_ai(
                [
                    {
                        "role": "system",
                        "content": MASTER_SYSTEM_PROMPT
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            if not response:
                return

            await send_long_response(
                message,
                response
            )

            await save_message_history(
                message,
                response
            )

    except asyncio.CancelledError:
        raise

    except Exception as error:
        await record_error(
            "DISCORD_MESSAGE_HANDLER",
            error
        )

        logger.error(
            "MESSAGE HANDLER ERROR: %s",
            error
        )


logger.info("PART 6 MESSAGE HANDLER INITIALIZED")

# ============================================================
# PART 7: FEATURE MANAGEMENT SYSTEM
# ============================================================


# ============================================================
# 49. FEATURE DATABASE
# ============================================================

FEATURE_DATABASE = load_json(
    FEATURES_FILE,
    {}
)

if not isinstance(FEATURE_DATABASE, dict):
    FEATURE_DATABASE = {}


FEATURE_LOCK = asyncio.Lock()


def save_feature_database():
    return save_json(
        FEATURES_FILE,
        FEATURE_DATABASE
    )


# ============================================================
# 50. FEATURE LOOKUP
# ============================================================

def find_feature(feature_name):
    target = normalize_text(
        feature_name
    ).lower()

    for feature_id, feature in FEATURE_DATABASE.items():
        existing_name = normalize_text(
            feature.get("name", "")
        ).lower()

        if existing_name == target:
            return feature_id, feature

    return None, None


def get_feature(feature_id):
    return FEATURE_DATABASE.get(
        str(feature_id)
    )


def get_all_features():
    return copy.deepcopy(
        FEATURE_DATABASE
    )


# ============================================================
# 51. FEATURE BLUEPRINT CREATOR
# ============================================================

async def create_feature_blueprint(
    member,
    user_request
):
    if member is None:
        return {
            "success": False,
            "error": "User information unavailable."
        }

    if not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    try:
        blueprint = await extract_feature_requirements(
            user_request
        )

        if not isinstance(blueprint, dict):
            return {
                "success": False,
                "error": "Invalid feature blueprint."
            }

        missing = blueprint.get(
            "missing_information",
            []
        )

        if not isinstance(missing, list):
            missing = []

        return {
            "success": True,
            "blueprint": blueprint,
            "needs_clarification": bool(missing),
            "missing_information": missing
        }

    except Exception as error:
        await record_error(
            "FEATURE_BLUEPRINT",
            error
        )

        return {
            "success": False,
            "error": "Blueprint creation failed."
        }


# ============================================================
# 52. FEATURE REGISTRATION
# ============================================================

async def register_feature(
    member,
    blueprint
):
    if member is None:
        return {
            "success": False,
            "error": "User information unavailable."
        }

    if not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    if not isinstance(blueprint, dict):
        return {
            "success": False,
            "error": "Invalid blueprint."
        }

    feature_name = normalize_text(
        blueprint.get("feature_name", "")
    )

    if not feature_name:
        return {
            "success": False,
            "error": "Feature name is missing."
        }

    async with FEATURE_LOCK:

        existing_id, existing = find_feature(
            feature_name
        )

        if existing:
            return {
                "success": False,
                "duplicate": True,
                "feature_id": existing_id,
                "error": "Feature already exists. Modify the existing feature instead."
            }

        feature_id = generate_id()

        FEATURE_DATABASE[feature_id] = {
            "id": feature_id,
            "name": feature_name,
            "blueprint": copy.deepcopy(blueprint),
            "status": "pending_approval",
            "enabled": False,
            "created_by": str(member.id),
            "created_at": current_timestamp(),
            "updated_at": current_timestamp(),
            "version": 1,
            "last_error": None
        }

        if not save_feature_database():
            FEATURE_DATABASE.pop(
                feature_id,
                None
            )

            return {
                "success": False,
                "error": "Could not save feature."
            }

        return {
            "success": True,
            "feature_id": feature_id,
            "name": feature_name,
            "status": "pending_approval"
        }


# ============================================================
# 53. FEATURE MODIFICATION
# ============================================================

async def modify_feature_blueprint(
    member,
    feature_id,
    new_blueprint
):
    if member is None or not is_authorized(member):
        return False

    feature_id = str(feature_id)

    if not isinstance(new_blueprint, dict):
        return False

    async with FEATURE_LOCK:

        feature = FEATURE_DATABASE.get(
            feature_id
        )

        if not feature:
            return False

        feature["blueprint"] = copy.deepcopy(
            new_blueprint
        )

        feature["updated_at"] = current_timestamp()
        feature["version"] = int(
            feature.get("version", 1)
        ) + 1

        # Modified features require review again.
        feature["status"] = "pending_approval"
        feature["enabled"] = False

        save_feature_database()

        return True


# ============================================================
# 54. FEATURE APPROVAL
# ============================================================

async def approve_feature(
    member,
    feature_id
):
    if member is None or not is_authorized(member):
        return False

    async with FEATURE_LOCK:

        feature = FEATURE_DATABASE.get(
            str(feature_id)
        )

        if not feature:
            return False

        feature["status"] = "approved"
        feature["approved_by"] = str(member.id)
        feature["approved_at"] = current_timestamp()
        feature["updated_at"] = current_timestamp()

        return save_feature_database()


# ============================================================
# 55. FEATURE ENABLE / DISABLE
# ============================================================

async def set_feature_enabled(
    member,
    feature_id,
    enabled
):
    if member is None or not is_authorized(member):
        return False

    async with FEATURE_LOCK:

        feature = FEATURE_DATABASE.get(
            str(feature_id)
        )

        if not feature:
            return False

        if enabled:
            if feature.get("status") != "approved":
                return False

            feature["enabled"] = True
            feature["status"] = "enabled"

        else:
            feature["enabled"] = False
            feature["status"] = "disabled"

        feature["updated_at"] = current_timestamp()

        return save_feature_database()


# ============================================================
# 56. FEATURE DELETE
# ============================================================

async def delete_feature(
    member,
    feature_id
):
    if member is None or not is_authorized(member):
        return False

    async with FEATURE_LOCK:

        feature_id = str(feature_id)

        if feature_id not in FEATURE_DATABASE:
            return False

        backup = copy.deepcopy(
            FEATURE_DATABASE[feature_id]
        )

        del FEATURE_DATABASE[feature_id]

        if not save_feature_database():
            FEATURE_DATABASE[feature_id] = backup
            return False

        ACTIVE_FEATURES.pop(
            feature_id,
            None
        )

        return True


# ============================================================
# 57. FEATURE STATUS
# ============================================================

def get_feature_status(feature_id):
    feature = get_feature(
        feature_id
    )

    if not feature:
        return {
            "exists": False
        }

    return {
        "exists": True,
        "id": feature.get("id"),
        "name": feature.get("name"),
        "status": feature.get("status"),
        "enabled": feature.get("enabled", False),
        "version": feature.get("version", 1),
        "created_at": feature.get("created_at"),
        "updated_at": feature.get("updated_at"),
        "last_error": feature.get("last_error")
    }


logger.info("PART 7 FEATURE MANAGER INITIALIZED")


# ============================================================
# PART 8: FEATURE LIFECYCLE CONTROLLER
# ============================================================


# ============================================================
# 58. FEATURE HANDLER REGISTRY
# ============================================================

FEATURE_HANDLERS = {}


def register_feature_handler(
    feature_id,
    enable_handler=None,
    disable_handler=None
):
    feature_id = str(feature_id)

    FEATURE_HANDLERS[feature_id] = {
        "enable": enable_handler,
        "disable": disable_handler
    }

    logger.info(
        "FEATURE HANDLER REGISTERED: %s",
        feature_id
    )

    return True


def unregister_feature_handler(feature_id):
    feature_id = str(feature_id)

    FEATURE_HANDLERS.pop(
        feature_id,
        None
    )

    return True


# ============================================================
# 59. SAFE HANDLER EXECUTION
# ============================================================

async def run_feature_handler(
    feature_id,
    action
):
    handlers = FEATURE_HANDLERS.get(
        str(feature_id),
        {}
    )

    handler = handlers.get(action)

    if handler is None:
        return True

    try:
        result = handler()

        if asyncio.iscoroutine(result):
            result = await result

        return result is not False

    except Exception as error:
        await record_error(
            f"FEATURE_{action.upper()}",
            error
        )

        return False


# ============================================================
# 60. FEATURE ACTIVATION
# ============================================================

async def activate_feature(
    member,
    feature_id
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    feature_id = str(feature_id)

    async with FEATURE_LOCK:

        feature = FEATURE_DATABASE.get(
            feature_id
        )

        if not feature:
            return {
                "success": False,
                "error": "Feature not found."
            }

        if feature.get("status") not in [
            "approved",
            "disabled"
        ]:
            return {
                "success": False,
                "error": "Feature must be approved first."
            }

        if feature.get("enabled"):
            return {
                "success": False,
                "error": "Feature is already enabled."
            }

        success = await run_feature_handler(
            feature_id,
            "enable"
        )

        if not success:
            feature["last_error"] = (
                "Feature activation failed."
            )

            save_feature_database()

            return {
                "success": False,
                "error": "Activation failed."
            }

        feature["enabled"] = True
        feature["status"] = "enabled"
        feature["updated_at"] = current_timestamp()
        feature["last_error"] = None

        ACTIVE_FEATURES[feature_id] = {
            "name": feature.get("name"),
            "enabled_at": current_timestamp()
        }

        if not save_feature_database():
            await run_feature_handler(
                feature_id,
                "disable"
            )

            feature["enabled"] = False
            feature["status"] = "approved"

            ACTIVE_FEATURES.pop(
                feature_id,
                None
            )

            return {
                "success": False,
                "error": "Database save failed."
            }

        return {
            "success": True,
            "feature_id": feature_id,
            "status": "enabled"
        }


# ============================================================
# 61. FEATURE DEACTIVATION
# ============================================================

async def deactivate_feature(
    member,
    feature_id
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    feature_id = str(feature_id)

    async with FEATURE_LOCK:

        feature = FEATURE_DATABASE.get(
            feature_id
        )

        if not feature:
            return {
                "success": False,
                "error": "Feature not found."
            }

        if not feature.get("enabled"):
            return {
                "success": False,
                "error": "Feature is already disabled."
            }

        success = await run_feature_handler(
            feature_id,
            "disable"
        )

        if not success:
            feature["last_error"] = (
                "Feature deactivation failed."
            )

            save_feature_database()

            return {
                "success": False,
                "error": "Could not safely disable feature."
            }

        feature["enabled"] = False
        feature["status"] = "disabled"
        feature["updated_at"] = current_timestamp()

        ACTIVE_FEATURES.pop(
            feature_id,
            None
        )

        if not save_feature_database():
            return {
                "success": False,
                "error": "Database save failed."
            }

        return {
            "success": True,
            "feature_id": feature_id,
            "status": "disabled"
        }


# ============================================================
# 62. FEATURE HEALTH CHECK
# ============================================================

def check_feature_health(feature_id):
    feature_id = str(feature_id)

    feature = FEATURE_DATABASE.get(
        feature_id
    )

    if not feature:
        return {
            "healthy": False,
            "reason": "Feature not found."
        }

    enabled = feature.get(
        "enabled",
        False
    )

    registered = (
        feature_id in ACTIVE_FEATURES
    )

    if enabled and not registered:
        return {
            "healthy": False,
            "reason": "Feature state mismatch."
        }

    if not enabled and registered:
        return {
            "healthy": False,
            "reason": "Inactive feature still registered."
        }

    return {
        "healthy": True,
        "enabled": enabled,
        "status": feature.get("status")
    }


# ============================================================
# 63. FEATURE LIFECYCLE SUMMARY
# ============================================================

def get_feature_lifecycle_summary():
    total = len(FEATURE_DATABASE)

    enabled = sum(
        1 for feature in FEATURE_DATABASE.values()
        if feature.get("enabled")
    )

    pending = sum(
        1 for feature in FEATURE_DATABASE.values()
        if feature.get("status") == "pending_approval"
    )

    disabled = sum(
        1 for feature in FEATURE_DATABASE.values()
        if not feature.get("enabled")
    )

    return {
        "total": total,
        "enabled": enabled,
        "disabled": disabled,
        "pending_approval": pending,
        "registered_handlers": len(
            FEATURE_HANDLERS
        )
    }


logger.info("PART 8 FEATURE LIFECYCLE INITIALIZED")

# ============================================================
# PART 9: COGS MANAGER
# ============================================================


# ============================================================
# 64. COG REGISTRY
# ============================================================

COG_REGISTRY = {}


def get_cog_module_name(file_path):
    try:
        relative = Path(file_path).resolve().relative_to(
            BASE_DIR.resolve()
        )

        module_name = str(
            relative.with_suffix("")
        ).replace(os.sep, ".")

        return module_name

    except Exception:
        return None


def discover_cogs():
    discovered = []

    if not COGS_DIR.exists():
        return discovered

    for file_path in COGS_DIR.rglob("*.py"):

        if file_path.name.startswith("_"):
            continue

        module_name = get_cog_module_name(
            file_path
        )

        if module_name:
            discovered.append({
                "name": module_name,
                "path": str(file_path)
            })

    return discovered


# ============================================================
# 65. COG STATUS
# ============================================================

def get_cog_status(module_name):
    module_name = str(module_name)

    loaded = module_name in bot.extensions

    registry_data = COG_REGISTRY.get(
        module_name,
        {}
    )

    return {
        "name": module_name,
        "loaded": loaded,
        "last_loaded": registry_data.get(
            "last_loaded"
        ),
        "last_error": registry_data.get(
            "last_error"
        )
    }


def get_all_cog_status():
    discovered = discover_cogs()

    return [
        get_cog_status(
            item["name"]
        )
        for item in discovered
    ]


# ============================================================
# 66. LOAD COG
# ============================================================

async def load_cog(
    member,
    module_name
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    module_name = str(module_name).strip()

    if not module_name:
        return {
            "success": False,
            "error": "Cog name missing."
        }

    if module_name in bot.extensions:
        return {
            "success": False,
            "error": "Cog is already loaded."
        }

    try:
        await bot.load_extension(
            module_name
        )

        COG_REGISTRY[module_name] = {
            "last_loaded": current_timestamp(),
            "last_error": None
        }

        return {
            "success": True,
            "name": module_name,
            "status": "loaded"
        }

    except Exception as error:
        COG_REGISTRY[module_name] = {
            "last_loaded": None,
            "last_error": str(error)
        }

        await record_error(
            "COG_LOAD",
            error
        )

        return {
            "success": False,
            "name": module_name,
            "error": str(error)
        }


# ============================================================
# 67. UNLOAD COG
# ============================================================

async def unload_cog(
    member,
    module_name
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    module_name = str(module_name).strip()

    if module_name not in bot.extensions:
        return {
            "success": False,
            "error": "Cog is not loaded."
        }

    try:
        await bot.unload_extension(
            module_name
        )

        return {
            "success": True,
            "name": module_name,
            "status": "unloaded"
        }

    except Exception as error:
        await record_error(
            "COG_UNLOAD",
            error
        )

        return {
            "success": False,
            "name": module_name,
            "error": str(error)
        }


# ============================================================
# 68. RELOAD COG
# ============================================================

async def reload_cog(
    member,
    module_name
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    module_name = str(module_name).strip()

    if module_name not in bot.extensions:
        return {
            "success": False,
            "error": "Cog is not loaded."
        }

    try:
        await bot.reload_extension(
            module_name
        )

        COG_REGISTRY[module_name] = {
            "last_loaded": current_timestamp(),
            "last_error": None
        }

        return {
            "success": True,
            "name": module_name,
            "status": "reloaded"
        }

    except Exception as error:
        COG_REGISTRY[module_name] = {
            "last_loaded": None,
            "last_error": str(error)
        }

        await record_error(
            "COG_RELOAD",
            error
        )

        return {
            "success": False,
            "name": module_name,
            "error": str(error)
        }


# ============================================================
# 69. COG HEALTH REPORT
# ============================================================

def get_cog_health_report():
    statuses = get_all_cog_status()

    total = len(statuses)

    loaded = sum(
        1 for item in statuses
        if item["loaded"]
    )

    failed = sum(
        1 for item in statuses
        if item.get("last_error")
    )

    return {
        "total_cogs": total,
        "loaded_cogs": loaded,
        "unloaded_cogs": total - loaded,
        "failed_cogs": failed,
        "cogs": statuses
    }


logger.info("PART 9 COGS MANAGER INITIALIZED")

# ============================================================
# PART 10: BACKUP & ROLLBACK SYSTEM
# ============================================================


# ============================================================
# 70. CODE BACKUP
# ============================================================

def create_code_backup(file_path):
    source = Path(file_path)

    if not source.exists():
        return {
            "success": False,
            "error": "Source file not found."
        }

    try:
        BACKUP_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        backup_name = (
            f"{source.stem}_{timestamp}{source.suffix}"
        )

        backup_path = BACKUP_DIR / backup_name

        shutil.copy2(
            source,
            backup_path
        )

        return {
            "success": True,
            "backup_path": str(backup_path),
            "file_name": source.name
        }

    except Exception as error:
        logger.error(
            "CODE BACKUP ERROR: %s",
            error
        )

        return {
            "success": False,
            "error": str(error)
        }


# ============================================================
# 71. BACKUP LIST
# ============================================================

def list_code_backups():
    if not BACKUP_DIR.exists():
        return []

    backups = []

    for path in BACKUP_DIR.iterdir():
        if not path.is_file():
            continue

        backups.append({
            "name": path.name,
            "path": str(path),
            "size": path.stat().st_size,
            "modified": path.stat().st_mtime
        })

    backups.sort(
        key=lambda item: item["modified"],
        reverse=True
    )

    return backups[:50]


# ============================================================
# 72. PYTHON CODE VALIDATION
# ============================================================

def validate_python_code(code):
    if not isinstance(code, str):
        return {
            "valid": False,
            "error": "Code must be text."
        }

    if not code.strip():
        return {
            "valid": False,
            "error": "Code is empty."
        }

    try:
        ast.parse(code)

        compile(
            code,
            "<elyx_candidate>",
            "exec"
        )

        return {
            "valid": True,
            "error": None
        }

    except SyntaxError as error:
        return {
            "valid": False,
            "error": (
                f"Line {error.lineno}: "
                f"{error.msg}"
            )
        }

    except Exception as error:
        return {
            "valid": False,
            "error": str(error)
        }


# ============================================================
# 73. SAFE CODE DEPLOYMENT
# ============================================================

async def deploy_python_code(
    member,
    file_path,
    new_code,
    approved=False
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    if not approved:
        return {
            "success": False,
            "error": "Explicit approval required."
        }

    target = Path(file_path).resolve()

    allowed_root = BASE_DIR.resolve()

    if target != allowed_root and allowed_root not in target.parents:
        return {
            "success": False,
            "error": "File is outside bot directory."
        }

    if target.suffix != ".py":
        return {
            "success": False,
            "error": "Only Python files are supported."
        }

    validation = validate_python_code(
        new_code
    )

    if not validation["valid"]:
        return {
            "success": False,
            "error": validation["error"]
        }

    if not target.exists():
        return {
            "success": False,
            "error": "Target file does not exist."
        }

    backup = create_code_backup(
        target
    )

    if not backup["success"]:
        return {
            "success": False,
            "error": "Backup failed. Deployment cancelled."
        }

    temporary = target.with_suffix(
        target.suffix + ".candidate"
    )

    try:
        temporary.write_text(
            new_code,
            encoding="utf-8"
        )

        candidate_code = temporary.read_text(
            encoding="utf-8"
        )

        second_check = validate_python_code(
            candidate_code
        )

        if not second_check["valid"]:
            return {
                "success": False,
                "error": second_check["error"],
                "backup": backup["backup_path"]
            }

        shutil.copy2(
            temporary,
            target
        )

        return {
            "success": True,
            "file": str(target),
            "backup": backup["backup_path"],
            "status": "written_not_runtime_verified"
        }

    except Exception as error:
        await record_error(
            "CODE_DEPLOYMENT",
            error
        )

        return {
            "success": False,
            "error": str(error),
            "backup": backup["backup_path"]
        }

    finally:
        if temporary.exists():
            temporary.unlink()


# ============================================================
# 74. CODE ROLLBACK
# ============================================================

async def rollback_python_file(
    member,
    target_path,
    backup_path,
    approved=False
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    if not approved:
        return {
            "success": False,
            "error": "Explicit approval required."
        }

    target = Path(target_path).resolve()
    backup = Path(backup_path).resolve()

    allowed_root = BASE_DIR.resolve()

    if allowed_root not in target.parents:
        return {
            "success": False,
            "error": "Invalid target path."
        }

    if BACKUP_DIR.resolve() not in backup.parents:
        return {
            "success": False,
            "error": "Backup must be inside backup folder."
        }

    if not target.exists() or not backup.is_file():
        return {
            "success": False,
            "error": "Target or backup file missing."
        }

    if target.suffix != ".py" or backup.suffix != ".py":
        return {
            "success": False,
            "error": "Only Python backups are supported."
        }

    try:
        backup_code = backup.read_text(
            encoding="utf-8"
        )

        validation = validate_python_code(
            backup_code
        )

        if not validation["valid"]:
            return {
                "success": False,
                "error": "Backup code failed validation."
            }

        safety_backup = create_code_backup(
            target
        )

        if not safety_backup["success"]:
            return {
                "success": False,
                "error": "Current file backup failed."
            }

        shutil.copy2(
            backup,
            target
        )

        return {
            "success": True,
            "restored_file": str(target),
            "safety_backup": safety_backup["backup_path"]
        }

    except Exception as error:
        await record_error(
            "CODE_ROLLBACK",
            error
        )

        return {
            "success": False,
            "error": str(error)
        }


logger.info("PART 10 BACKUP SYSTEM INITIALIZED")


# ============================================================
# PART 11: GITHUB INTEGRATION SYSTEM
# ============================================================

import base64
from urllib.parse import quote


# ============================================================
# 75. GITHUB CONFIGURATION
# ============================================================

GITHUB_API = "https://api.github.com"

GITHUB_BRANCH = os.getenv(
    "GITHUB_BRANCH",
    "main"
)

GITHUB_TIMEOUT = aiohttp.ClientTimeout(
    total=30
)


def get_github_headers():
    if not GITHUB_TOKEN:
        return None

    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }


def get_github_file_url(file_path):
    if not GITHUB_REPO or "/" not in GITHUB_REPO:
        raise ValueError("Invalid GitHub repository.")

    owner, repo = GITHUB_REPO.split("/", 1)

    safe_path = quote(
        str(file_path).strip("/"),
        safe="/"
    )

    return (
        f"{GITHUB_API}/repos/"
        f"{owner}/{repo}/contents/{safe_path}"
    )


# ============================================================
# 76. GITHUB CONNECTION CHECK
# ============================================================

async def github_connection_check():
    headers = get_github_headers()

    if not headers:
        return {
            "connected": False,
            "error": "GITHUB_TOKEN missing."
        }

    try:
        url = f"{GITHUB_API}/repos/{GITHUB_REPO}"

        async with aiohttp.ClientSession(
            timeout=GITHUB_TIMEOUT
        ) as session:

            async with session.get(
                url,
                headers=headers
            ) as response:

                if response.status != 200:
                    return {
                        "connected": False,
                        "status_code": response.status
                    }

                data = await response.json()

                return {
                    "connected": True,
                    "repository": data.get("full_name"),
                    "private": data.get("private"),
                    "default_branch": data.get("default_branch")
                }

    except Exception as error:
        await record_error(
            "GITHUB_CONNECTION",
            error
        )

        return {
            "connected": False,
            "error": str(error)
        }


# ============================================================
# 77. READ GITHUB FILE
# ============================================================

async def github_read_file(file_path):
    headers = get_github_headers()

    if not headers:
        return {
            "success": False,
            "error": "GITHUB_TOKEN missing."
        }

    try:
        url = get_github_file_url(
            file_path
        )

        async with aiohttp.ClientSession(
            timeout=GITHUB_TIMEOUT
        ) as session:

            async with session.get(
                url,
                headers=headers,
                params={
                    "ref": GITHUB_BRANCH
                }
            ) as response:

                if response.status != 200:
                    return {
                        "success": False,
                        "status_code": response.status
                    }

                data = await response.json()

                if data.get("type") != "file":
                    return {
                        "success": False,
                        "error": "Path is not a file."
                    }

                content = base64.b64decode(
                    data["content"]
                ).decode("utf-8")

                return {
                    "success": True,
                    "path": data.get("path"),
                    "content": content,
                    "sha": data.get("sha")
                }

    except Exception as error:
        await record_error(
            "GITHUB_READ",
            error
        )

        return {
            "success": False,
            "error": str(error)
        }


# ============================================================
# 78. UPLOAD GITHUB FILE
# ============================================================

async def github_upload_file(
    member,
    file_path,
    content,
    commit_message,
    approved=False
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    if not approved:
        return {
            "success": False,
            "error": "Explicit approval required."
        }

    headers = get_github_headers()

    if not headers:
        return {
            "success": False,
            "error": "GITHUB_TOKEN missing."
        }

    if not isinstance(content, str):
        return {
            "success": False,
            "error": "Content must be text."
        }

    if not commit_message.strip():
        return {
            "success": False,
            "error": "Commit message required."
        }

    try:
        url = get_github_file_url(
            file_path
        )

        # Read existing SHA if the file already exists.
        existing = await github_read_file(
            file_path
        )

        payload = {
            "message": commit_message[:200],
            "content": base64.b64encode(
                content.encode("utf-8")
            ).decode("ascii"),
            "branch": GITHUB_BRANCH
        }

        if existing.get("success"):
            payload["sha"] = existing["sha"]

        async with aiohttp.ClientSession(
            timeout=GITHUB_TIMEOUT
        ) as session:

            async with session.put(
                url,
                headers=headers,
                json=payload
            ) as response:

                data = await response.json()

                if response.status not in [
                    200,
                    201
                ]:
                    return {
                        "success": False,
                        "status_code": response.status,
                        "error": data.get("message", "GitHub upload failed.")
                    }

                return {
                    "success": True,
                    "path": data["content"].get("path"),
                    "commit": data["commit"].get("sha"),
                    "status": "uploaded"
                }

    except Exception as error:
        await record_error(
            "GITHUB_UPLOAD",
            error
        )

        return {
            "success": False,
            "error": str(error)
        }


# ============================================================
# 79. GITHUB FILE INFORMATION
# ============================================================

async def github_file_info(file_path):
    result = await github_read_file(
        file_path
    )

    if not result.get("success"):
        return result

    content = result["content"]

    return {
        "success": True,
        "path": result["path"],
        "sha": result["sha"],
        "characters": len(content),
        "lines": len(content.splitlines())
    }


logger.info("PART 11 GITHUB SYSTEM INITIALIZED")

# ============================================================
# PART 12: AI HEALTH MONITOR
# ============================================================


# ============================================================
# 80. AI HEALTH CONFIGURATION
# ============================================================

AI_HEALTH = {
    "last_check": None,
    "total_checks": 0,
    "successful_checks": 0,
    "failed_checks": 0,
    "last_provider": None,
    "last_error": None
}

AI_HEALTH_LOCK = asyncio.Lock()


# ============================================================
# 81. PROVIDER STATUS UPDATE
# ============================================================

def update_provider_status(
    provider,
    available,
    error=None
):
    if provider not in AI_PROVIDER_STATUS:
        return False

    AI_PROVIDER_STATUS[provider].update({
        "available": bool(available),
        "last_check": current_timestamp(),
        "last_error": (
            str(error)[:500]
            if error else None
        )
    })

    return True


# ============================================================
# 82. GROQ HEALTH CHECK
# ============================================================

async def check_groq_health():
    if not GROQ_API_KEY:
        update_provider_status(
            "groq",
            False,
            "API key missing."
        )

        return {
            "available": False,
            "error": "API key missing."
        }

    try:
        result = await groq_generate(
            [
                {
                    "role": "user",
                    "content": "Reply with only: OK"
                }
            ]
        )

        available = bool(result and result.strip())

        update_provider_status(
            "groq",
            available,
            None if available else "Empty response."
        )

        return {
            "available": available,
            "response_received": available
        }

    except Exception as error:
        update_provider_status(
            "groq",
            False,
            error
        )

        return {
            "available": False,
            "error": str(error)[:500]
        }


# ============================================================
# 83. GEMINI HEALTH CHECK
# ============================================================

async def check_gemini_health():
    if not GEMINI_API_KEY or AI_CLIENT is None:
        update_provider_status(
            "gemini",
            False,
            "API key or client missing."
        )

        return {
            "available": False,
            "error": "API key or client missing."
        }

    try:
        result = await gemini_generate(
            [
                {
                    "role": "user",
                    "content": "Reply with only: OK"
                }
            ]
        )

        available = bool(result and result.strip())

        update_provider_status(
            "gemini",
            available,
            None if available else "Empty response."
        )

        return {
            "available": available,
            "response_received": available
        }

    except Exception as error:
        update_provider_status(
            "gemini",
            False,
            error
        )

        return {
            "available": False,
            "error": str(error)[:500]
        }


# ============================================================
# 84. COMPLETE AI HEALTH CHECK
# ============================================================

async def run_ai_health_check():
    async with AI_HEALTH_LOCK:

        groq_result, gemini_result = await asyncio.gather(
            check_groq_health(),
            check_gemini_health(),
            return_exceptions=True
        )

        if isinstance(groq_result, Exception):
            groq_result = {
                "available": False,
                "error": str(groq_result)
            }

        if isinstance(gemini_result, Exception):
            gemini_result = {
                "available": False,
                "error": str(gemini_result)
            }

        available_count = sum([
            bool(groq_result.get("available")),
            bool(gemini_result.get("available"))
        ])

        AI_HEALTH["last_check"] = current_timestamp()
        AI_HEALTH["total_checks"] += 1

        if available_count:
            AI_HEALTH["successful_checks"] += 1
        else:
            AI_HEALTH["failed_checks"] += 1

        return {
            "healthy": available_count > 0,
            "available_providers": available_count,
            "groq": groq_result,
            "gemini": gemini_result,
            "checked_at": AI_HEALTH["last_check"]
        }


# ============================================================
# 85. AI HEALTH SUMMARY
# ============================================================

def get_ai_health_summary():
    return {
        "health": copy.deepcopy(AI_HEALTH),
        "providers": get_ai_status()
    }


# ============================================================
# 86. PROVIDER SELECTION
# ============================================================

def get_available_ai_providers():
    available = []

    if GROQ_API_KEY:
        available.append("groq")

    if GEMINI_API_KEY and AI_CLIENT is not None:
        available.append("gemini")

    return available


# ============================================================
# 87. AI FAILOVER REPORT
# ============================================================

def get_ai_failover_report():
    return {
        "primary_provider": "groq",
        "fallback_provider": "gemini",
        "configured_providers": get_available_ai_providers(),
        "provider_status": get_ai_status(),
        "last_provider_used": AI_HEALTH.get(
            "last_provider"
        ),
        "last_error": AI_HEALTH.get(
            "last_error"
        )
    }


logger.info("PART 12 AI HEALTH MONITOR INITIALIZED")

# ============================================================
# PART 13: ERROR DIAGNOSIS & AUTO-REPAIR
# ============================================================


# ============================================================
# 88. ERROR DIAGNOSIS CONFIGURATION
# ============================================================

ERROR_DIAGNOSIS_LOCK = asyncio.Lock()

REPAIR_HISTORY = load_json(
    DATA_DIR / "repair_history.json",
    []
)

if not isinstance(REPAIR_HISTORY, list):
    REPAIR_HISTORY = []


def save_repair_history():
    return save_json(
        DATA_DIR / "repair_history.json",
        REPAIR_HISTORY[-100:]
    )


# ============================================================
# 89. ERROR INFORMATION
# ============================================================

def get_error_details(error_id=None):
    errors = get_recent_errors(20)

    if not isinstance(errors, list):
        return []

    if error_id is None:
        return errors

    return [
        item for item in errors
        if str(item.get("id")) == str(error_id)
    ]


# ============================================================
# 90. ERROR CLASSIFICATION
# ============================================================

def classify_error(error_text):
    text_value = str(error_text).lower()

    patterns = {
        "syntax": [
            "syntaxerror",
            "indentationerror"
        ],
        "permission": [
            "forbidden",
            "missing permissions",
            "unauthorized",
            "403"
        ],
        "network": [
            "timeout",
            "connectionerror",
            "network",
            "503",
            "502"
        ],
        "configuration": [
            "missing api key",
            "invalid token",
            "configuration"
        ],
        "dependency": [
            "modulenotfounderror",
            "importerror",
            "no module named"
        ],
        "runtime": [
            "typeerror",
            "attributeerror",
            "nameerror",
            "keyerror",
            "valueerror"
        ]
    }

    for category, phrases in patterns.items():
        if any(
            phrase in text_value
            for phrase in phrases
        ):
            return category

    return "unknown"


# ============================================================
# 91. AI ERROR DIAGNOSIS
# ============================================================

async def diagnose_error(error_text):
    error_text = str(error_text)[:5000]

    category = classify_error(
        error_text
    )

    prompt = f"""
Analyze this Python Discord bot error.

ERROR CATEGORY:
{category}

ERROR:
{error_text}

Return ONLY JSON:

{{
    "category": "{category}",
    "cause": "short explanation",
    "severity": "low",
    "solution": "safe suggested solution",
    "requires_code_change": false,
    "requires_human_approval": true
}}

Rules:
- Never invent missing information.
- Do not claim the error is fixed.
- Prefer configuration or dependency checks when appropriate.
- Never request Discord tokens or API keys.
- Never suggest disabling security protections.
- Code changes must require approval.
"""

    try:
        result = await ask_ai_json(
            prompt,
            temperature=0.1
        )

        result["category"] = category
        result["diagnosed_at"] = current_timestamp()

        return result

    except Exception as error:
        await record_error(
            "ERROR_DIAGNOSIS",
            error
        )

        return {
            "category": category,
            "cause": "AI diagnosis unavailable.",
            "solution": "Check the original error and application logs.",
            "requires_human_approval": True,
            "diagnosed_at": current_timestamp()
        }


# ============================================================
# 92. CREATE REPAIR PROPOSAL
# ============================================================

async def create_repair_proposal(
    member,
    file_path,
    original_code,
    error_text
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    if not isinstance(original_code, str):
        return {
            "success": False,
            "error": "Original code must be text."
        }

    if len(original_code) > 30000:
        return {
            "success": False,
            "error": "Code is too large for safe repair analysis."
        }

    diagnosis = await diagnose_error(
        error_text
    )

    prompt = f"""
You are analyzing a Python Discord bot repair.

ERROR:
{str(error_text)[:4000]}

DIAGNOSIS:
{json.dumps(diagnosis, ensure_ascii=False)}

ORIGINAL CODE:
{original_code}

Return ONLY JSON:

{{
    "repair_possible": false,
    "explanation": "short explanation",
    "replacement_code": "",
    "tests_required": []
}}

Rules:
- Preserve existing features and behavior.
- Do not remove unrelated code.
- Do not add fake API keys or tokens.
- Do not use eval or exec.
- If the complete safe repair is uncertain, set repair_possible to false.
- Return complete replacement code only when it can be safely produced.
"""

    try:
        proposal = await ask_ai_json(
            prompt,
            temperature=0.1
        )

        replacement = proposal.get(
            "replacement_code",
            ""
        )

        valid = False

        if proposal.get("repair_possible") and replacement:
            validation = validate_python_code(
                replacement
            )

            valid = validation["valid"]

        proposal_id = generate_id()

        entry = {
            "id": proposal_id,
            "file": str(file_path),
            "diagnosis": diagnosis,
            "repair_possible": bool(
                proposal.get("repair_possible")
            ),
            "syntax_valid": valid,
            "approved": False,
            "created_at": current_timestamp()
        }

        REPAIR_HISTORY.append(entry)
        save_repair_history()

        return {
            "success": True,
            "proposal_id": proposal_id,
            "diagnosis": diagnosis,
            "proposal": proposal,
            "syntax_valid": valid,
            "deployed": False
        }

    except Exception as error:
        await record_error(
            "REPAIR_PROPOSAL",
            error
        )

        return {
            "success": False,
            "error": "Repair proposal generation failed."
        }


# ============================================================
# 93. REPAIR HISTORY
# ============================================================

def get_repair_history(limit=20):
    limit = max(
        1,
        min(safe_int(limit, 20), 100)
    )

    return copy.deepcopy(
        REPAIR_HISTORY[-limit:]
    )


# ============================================================
# 94. REPAIR STATUS
# ============================================================

def get_repair_status(proposal_id):
    for item in REPAIR_HISTORY:
        if str(item.get("id")) == str(proposal_id):
            return copy.deepcopy(item)

    return None


logger.info("PART 13 ERROR REPAIR SYSTEM INITIALIZED")

# ============================================================
# PART 14: SECURITY & PERMISSION SYSTEM
# ============================================================

SECURITY_LOCK = asyncio.Lock()

SECURITY_AUDIT_FILE = DATA_DIR / "security_audit.json"

SECURITY_AUDIT = load_json(
    SECURITY_AUDIT_FILE,
    []
)

if not isinstance(SECURITY_AUDIT, list):
    SECURITY_AUDIT = []


# ============================================================
# 95. SECURITY AUDIT LOG
# ============================================================

async def security_log(
    member,
    action,
    result,
    details=""
):
    entry = {
        "user_id": str(
            getattr(member, "id", "system")
        ),
        "action": str(action)[:100],
        "result": str(result)[:50],
        "details": str(details)[:500],
        "timestamp": current_timestamp()
    }

    async with SECURITY_LOCK:
        SECURITY_AUDIT.append(entry)

        while len(SECURITY_AUDIT) > 500:
            SECURITY_AUDIT.pop(0)

        save_json(
            SECURITY_AUDIT_FILE,
            SECURITY_AUDIT
        )


def get_security_logs(limit=30):
    limit = max(1, min(safe_int(limit, 30), 100))

    return copy.deepcopy(
        SECURITY_AUDIT[-limit:]
    )


# ============================================================
# 96. ACTION PERMISSION CHECK
# ============================================================

async def authorize_action(
    member,
    action,
    details=""
):
    allowed = (
        member is not None
        and is_authorized(member)
    )

    await security_log(
        member,
        action,
        "allowed" if allowed else "denied",
        details
    )

    return allowed


# ============================================================
# 97. SAFE FILE PATH CHECK
# ============================================================

def validate_safe_path(file_path):
    try:
        target = Path(file_path).resolve()
        base = BASE_DIR.resolve()

        if target == base:
            return False

        if base not in target.parents:
            return False

        if target.suffix.lower() not in (
            ".py", ".json", ".txt"
        ):
            return False

        if any(
            part.startswith(".")
            for part in target.parts
            if part not in (".", "..")
        ):
            return False

        return True

    except Exception:
        return False


# ============================================================
# 98. SENSITIVE DATA PROTECTION
# ============================================================

SENSITIVE_KEYS = (
    "DISCORD_TOKEN",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "GITHUB_TOKEN",
    "password",
    "secret",
    "authorization"
)


def redact_sensitive_text(value):
    text_value = str(value)

    for key in SENSITIVE_KEYS:
        pattern = re.compile(
            re.escape(key) + r"(\s*[:=]\s*)([^\s,;]+)",
            re.IGNORECASE
        )

        text_value = pattern.sub(
            key + r"\1[REDACTED]",
            text_value
        )

    return text_value


# ============================================================
# 99. RATE LIMIT SYSTEM
# ============================================================

RATE_LIMITS = {}

RATE_LIMIT_WINDOW = 10
RATE_LIMIT_MAX = 8


def check_rate_limit(user_id, action="general"):
    now = time.time()

    key = f"{user_id}:{action}"

    history = RATE_LIMITS.get(key, [])

    history = [
        timestamp
        for timestamp in history
        if now - timestamp < RATE_LIMIT_WINDOW
    ]

    if len(history) >= RATE_LIMIT_MAX:
        RATE_LIMITS[key] = history
        return False

    history.append(now)
    RATE_LIMITS[key] = history

    return True


# ============================================================
# 100. SECURITY STATUS
# ============================================================

def get_security_status():
    return {
        "hard_access_role": HARD_ACCESS_ID,
        "authorized_ids": len(ALLOWED_IDS),
        "audit_entries": len(SECURITY_AUDIT),
        "rate_limit_users": len(RATE_LIMITS),
        "file_protection": True,
        "secret_redaction": True,
        "approval_required_for_code_changes": True
    }


logger.info("PART 14 SECURITY SYSTEM INITIALIZED")

# ============================================================
# PART 15: ADVANCED MEMORY UPGRADE
# ============================================================

MEMORY_IMPORTANCE = {
    "critical": 5,
    "high": 4,
    "normal": 3,
    "low": 2
}


def search_user_memory(user_id, query, limit=10):
    memory = get_user_memory(user_id)

    if not isinstance(memory, dict):
        return []

    query_words = set(
        normalize_text(query).split()
    )

    results = []

    for category in ("facts", "instructions"):
        items = memory.get(category, [])

        if not isinstance(items, list):
            continue

        for item in items:
            content = (
                item.get("content", "")
                if isinstance(item, dict)
                else str(item)
            )

            words = set(
                normalize_text(content).split()
            )

            score = len(query_words & words)

            if score > 0:
                results.append({
                    "category": category,
                    "content": content,
                    "score": score
                })

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return results[:max(1, min(limit, 30))]


def get_important_memories(user_id, limit=20):
    memory = get_user_memory(user_id)

    if not isinstance(memory, dict):
        return []

    results = []

    for category in ("facts", "instructions"):
        items = memory.get(category, [])

        if not isinstance(items, list):
            continue

        for item in items:
            if isinstance(item, dict):
                results.append({
                    "category": category,
                    **item
                })

    return results[:max(1, min(limit, 50))]


async def remember_user_preference(
    user_id,
    preference,
    importance="normal"
):
    if importance not in MEMORY_IMPORTANCE:
        importance = "normal"

    return await add_user_memory(
        user_id,
        str(preference)[:1000]
    )


def get_memory_health():
    return {
        "users": len(USER_MEMORIES),
        "conversation_users": len(CONVERSATIONS),
        "memory_file_exists": MEMORY_FILE.exists(),
        "conversation_file_exists": CONVERSATION_FILE.exists()
    }


logger.info("PART 15 ADVANCED MEMORY INITIALIZED")

# ============================================================
# PART 16: SCHEDULER & BACKGROUND TASKS
# ============================================================

SCHEDULER_LOCK = asyncio.Lock()
SCHEDULER_RUNNING = False


def save_schedule_database():
    return save_json(
        SCHEDULE_FILE,
        SCHEDULED_TASKS
    )


async def create_scheduled_task(
    member,
    task_name,
    run_at,
    description=""
):
    if member is None or not is_authorized(member):
        return {
            "success": False,
            "error": "Hard Access required."
        }

    try:
        scheduled_time = datetime.fromisoformat(
            str(run_at)
        )

        if scheduled_time.tzinfo is None:
            scheduled_time = scheduled_time.replace(
                tzinfo=timezone.utc
            )

        task_id = generate_id()

        entry = {
            "id": task_id,
            "name": str(task_name)[:100],
            "description": str(description)[:500],
            "run_at": scheduled_time.isoformat(),
            "created_by": str(member.id),
            "status": "pending",
            "created_at": current_timestamp()
        }

        async with SCHEDULER_LOCK:
            SCHEDULED_TASKS.append(entry)
            save_schedule_database()

        return {
            "success": True,
            "task": entry
        }

    except Exception as error:
        await record_error(
            "SCHEDULER_CREATE",
            error
        )

        return {
            "success": False,
            "error": "Invalid schedule time."
        }


async def cancel_scheduled_task(member, task_id):
    if member is None or not is_authorized(member):
        return False

    async with SCHEDULER_LOCK:
        for task in SCHEDULED_TASKS:
            if (
                str(task.get("id")) == str(task_id)
                and task.get("status") == "pending"
            ):
                task["status"] = "cancelled"
                task["cancelled_at"] = current_timestamp()

                save_schedule_database()
                return True

    return False


def get_scheduled_tasks():
    return copy.deepcopy(
        SCHEDULED_TASKS
    )


async def scheduler_loop():
    global SCHEDULER_RUNNING

    if SCHEDULER_RUNNING:
        return

    SCHEDULER_RUNNING = True

    try:
        while True:
            now = datetime.now(timezone.utc)

            async with SCHEDULER_LOCK:
                for task in SCHEDULED_TASKS:
                    if task.get("status") != "pending":
                        continue

                    try:
                        run_at = datetime.fromisoformat(
                            task["run_at"]
                        )

                        if run_at.tzinfo is None:
                            run_at = run_at.replace(
                                tzinfo=timezone.utc
                            )

                        if run_at <= now:
                            task["status"] = "due"
                            task["due_at"] = current_timestamp()

                    except Exception as error:
                        task["status"] = "invalid"
                        logger.error(
                            "Invalid scheduled task: %s",
                            error
                        )

                save_schedule_database()

            await asyncio.sleep(15)

    except asyncio.CancelledError:
        raise

    except Exception as error:
        await record_error(
            "SCHEDULER_LOOP",
            error
        )

    finally:
        SCHEDULER_RUNNING = False


logger.info("PART 16 SCHEDULER INITIALIZED")

# ============================================================
# PART 17: DISCORD COMMANDS
# ============================================================

@bot.command(name="elyx")
async def elyx_status_command(ctx):
    status = get_runtime_status()
    ai_status = get_ai_health_summary()

    await ctx.reply(
        f"**Elyx AI Developer**\n"
        f"Version: {BOT_VERSION}\n"
        f"Discord: Online\n"
        f"AI Health: {ai_status}\n"
        f"Runtime: {status}",
        mention_author=False
    )


@bot.command(name="memory")
async def memory_command(ctx):
    memory = get_user_memory(ctx.author.id)

    facts = memory.get("facts", [])
    instructions = memory.get("instructions", [])

    await ctx.reply(
        f"**Your Memory**\n"
        f"Facts: {len(facts)}\n"
        f"Instructions: {len(instructions)}",
        mention_author=False
    )


@bot.command(name="features")
async def features_command(ctx):
    features = get_all_features()

    if not features:
        await ctx.reply(
            "Abhi koi registered feature nahi hai.",
            mention_author=False
        )
        return

    lines = []

    for feature in features[:15]:
        lines.append(
            f"• {feature.get('name', 'Unnamed')} — "
            f"{feature.get('status', 'unknown')}"
        )

    await ctx.reply(
        "**Elyx Features**\n" + "\n".join(lines),
        mention_author=False
    )


@bot.command(name="errors")
async def errors_command(ctx):
    if not is_authorized(ctx.author):
        return

    errors = get_recent_errors(10)

    if not errors:
        await ctx.reply(
            "Koi recent error nahi mila.",
            mention_author=False
        )
        return

    lines = []

    for item in errors:
        lines.append(
            f"• {str(item)[:150]}"
        )

    await ctx.reply(
        "**Recent Errors**\n" + "\n".join(lines),
        mention_author=False
    )


@bot.command(name="security")
async def security_command(ctx):
    if not is_authorized(ctx.author):
        return

    status = get_security_status()

    await ctx.reply(
        f"**Security Status**\n"
        f"Hard Access: {status['hard_access_role']}\n"
        f"Audit Entries: {status['audit_entries']}\n"
        f"File Protection: {status['file_protection']}\n"
        f"Secret Redaction: {status['secret_redaction']}",
        mention_author=False
    )


logger.info("PART 17 DISCORD COMMANDS INITIALIZED")


# ============================================================
# PART 18: ELYX PANEL INTEGRATION
# ============================================================

PANEL_STATUS = {
    "initialized": False,
    "loaded_cogs": [],
    "failed_cogs": []
}


async def initialize_elyx_panel():

    global PANEL_STATUS

    if PANEL_STATUS["initialized"]:
        return copy.deepcopy(PANEL_STATUS)

    PANEL_STATUS["loaded_cogs"].clear()
    PANEL_STATUS["failed_cogs"].clear()

    try:
        # Check COGS directory
        if not COGS_DIR.exists():
            PANEL_STATUS["failed_cogs"].append({
                "file": "cogs/",
                "reason": "Cogs directory does not exist."
            })

            PANEL_STATUS["initialized"] = True
            return copy.deepcopy(PANEL_STATUS)

        # Ensure package initializer exists
        init_file = COGS_DIR / "__init__.py"

        if not init_file.exists():
            init_file.write_text("", encoding="utf-8")

        # Load ONLY Elyx Panel Cog
        panel_file = COGS_DIR / "elyx_panel.py"

        if not panel_file.is_file():
            PANEL_STATUS["failed_cogs"].append({
                "file": str(panel_file),
                "reason": "elyx_panel.py not found."
            })

            PANEL_STATUS["initialized"] = True
            return copy.deepcopy(PANEL_STATUS)

        module_name = "cogs.elyx_panel"

        # Validate module name
        if not module_name.isidentifier() and not all(
            part.isidentifier() for part in module_name.split(".")
        ):
            PANEL_STATUS["failed_cogs"].append({
                "file": str(panel_file),
                "reason": "Invalid Python module name."
            })

            PANEL_STATUS["initialized"] = True
            return copy.deepcopy(PANEL_STATUS)

        # Avoid duplicate loading
        if module_name in bot.extensions:
            PANEL_STATUS["loaded_cogs"].append(module_name)

            logger.info(
                f"Panel cog already loaded: {module_name}"
            )

        else:
            await bot.load_extension(module_name)

            PANEL_STATUS["loaded_cogs"].append(module_name)

            logger.info(
                f"Panel cog loaded successfully: {module_name}"
            )

    except Exception as error:

        PANEL_STATUS["failed_cogs"].append({
            "file": "cogs/elyx_panel.py",
            "reason": str(error)[:300]
        })

        logger.exception("ELYX PANEL INITIALIZATION FAILED")

        try:
            await record_error("PANEL_COG_LOAD", error)
        except Exception:
            logger.exception("Could not record panel error.")

    PANEL_STATUS["initialized"] = True

    logger.info(
        "ELYX PANEL INITIALIZATION FINISHED | "
        f"Loaded: {len(PANEL_STATUS['loaded_cogs'])} | "
        f"Failed: {len(PANEL_STATUS['failed_cogs'])}"
    )

    return copy.deepcopy(PANEL_STATUS)


def get_panel_status():
    return copy.deepcopy(PANEL_STATUS)


logger.info("PART 18 PANEL INTEGRATION INITIALIZED")



# ============================================================
# PART 19: STARTUP & SYSTEM INITIALIZATION
# ============================================================

SYSTEM_INITIALIZED = False
STARTUP_LOCK = asyncio.Lock()
BACKGROUND_TASKS = {}


async def initialize_background_tasks():
    existing = BACKGROUND_TASKS.get("scheduler")

    if existing and not existing.done():
        return

    BACKGROUND_TASKS["scheduler"] = asyncio.create_task(
        scheduler_loop(),
        name="elyx_scheduler"
    )


async def initialize_elyx_system():
    global SYSTEM_INITIALIZED
    global BOT_START_TIME

    async with STARTUP_LOCK:
        if SYSTEM_INITIALIZED:
            return True

        BOT_START_TIME = time.time()

        logger.info("ELYX STARTUP BEGIN")

        try:
            await initialize_elyx_panel()

            await initialize_background_tasks()

            SYSTEM_INITIALIZED = True

            logger.info("ELYX STARTUP COMPLETE")

            return True

        except Exception as error:
            await record_error(
                "SYSTEM_STARTUP",
                error
            )

            logger.exception(
                "ELYX STARTUP FAILED"
            )

            return False


@bot.event
async def on_ready():
    await initialize_elyx_system()

    logger.info(
        "ELYX ONLINE: %s (%s)",
        bot.user,
        bot.user.id
    )

    try:
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Elyx AI Developer"
            )
        )
    except Exception as error:
        logger.error(
            "Presence update failed: %s",
            error
        )


logger.info("PART 19 STARTUP SYSTEM INITIALIZED")

# ============================================================
# PART 20: FINAL LAUNCH & VALIDATION
# ============================================================

def validate_elyx_configuration():
    problems = []

    if not DISCORD_TOKEN:
        problems.append("DISCORD_TOKEN missing")

    if not GEMINI_API_KEY and not GROQ_API_KEY:
        problems.append("No AI provider key configured")

    if not COGS_DIR.exists():
        problems.append("Cogs directory missing")

    return {
        "valid": len(problems) == 0,
        "problems": problems
    }


async def shutdown_elyx_system():
    for task in BACKGROUND_TASKS.values():
        if task and not task.done():
            task.cancel()

    if BACKGROUND_TASKS:
        await asyncio.gather(
            *BACKGROUND_TASKS.values(),
            return_exceptions=True
        )

    logger.info("ELYX SHUTDOWN COMPLETE")


def launch_elyx():
    validation = validate_elyx_configuration()

    if not validation["valid"]:
        for problem in validation["problems"]:
            logger.error(problem)

        raise RuntimeError(
            "Elyx configuration validation failed."
        )

    logger.info(
        "Starting %s v%s",
        BOT_NAME,
        BOT_VERSION
    )

    try:
        bot.run(DISCORD_TOKEN)

    except KeyboardInterrupt:
        logger.info("Elyx stopped manually.")

    except Exception:
        logger.exception("ELYX LAUNCH FAILED")
        raise


if __name__ == "__main__":
    launch_elyx()



