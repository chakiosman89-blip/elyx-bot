# ============================================================
# ELYX CORE — SMART INTEGRATION LAYER
# ============================================================

import time
import re
import logging
from typing import Optional

logger = logging.getLogger("elyx_core")


class ElyxCore:

    def __init__(
        self,
        bot,
        ai_handler=None,
        developer_role_id: int = 1572448688700391454,
        hard_access_id: Optional[int] = None,
    ):
        self.bot = bot
        self.ai_handler = ai_handler
        self.developer_role_id = developer_role_id
        self.hard_access_id = hard_access_id

        self.enabled = True

        self.processing = set()
        self.recent_messages = {}
        self.user_context = {}

        self.cooldown_seconds = 3
        self.duplicate_seconds = 8

        logger.info("ELYX CORE CREATED")

    # ========================================================
    # ENABLE / DISABLE
    # ========================================================

    def enable(self):
        self.enabled = True
        logger.info("ELYX CORE ENABLED")

    def disable(self):
        self.enabled = False
        logger.info("ELYX CORE DISABLED")

    def is_enabled(self):
        return self.enabled

    # ========================================================
    # DEVELOPER ACCESS
    # ========================================================

    def has_developer_access(self, member):

        if member is None:
            return False

        if (
            self.hard_access_id is not None
            and member.id == self.hard_access_id
        ):
            return True

        try:
            for role in member.roles:
                if role.id == self.developer_role_id:
                    return True
        except Exception:
            pass

        return False

    # ========================================================
    # CLEAN MESSAGE
    # ========================================================

    def clean_message(self, content: str) -> str:

        if not content:
            return ""

        text = str(content).strip()

        # Remove bot mention
        if self.bot and self.bot.user:
            text = re.sub(
                rf"<@!?{self.bot.user.id}>",
                "",
                text,
                flags=re.IGNORECASE
            )

        # Remove extra spaces
        text = re.sub(r"\s+", " ", text)

        return text.strip()

    # ========================================================
    # NORMALIZE ROMAN HINDI / HINGLISH
    # ========================================================

    def normalize_text(self, text: str) -> str:

        text = text.lower().strip()

        replacements = {
            "bna": "bana",
            "bnana": "banana",
            "bna de": "bana de",
            "bnao": "banao",
            "kr": "kar",
            "krr": "kar",
            "kardo": "kar do",
            "krdo": "kar do",
            "kr de": "kar de",
            "hata": "delete",
            "hatao": "delete",
            "remove kr": "delete kar",
            "del": "delete",
            "chnl": "channel",
            "chan": "channel",
            "cat": "category",
            "rol": "role",
            "msg": "message",
            "msgs": "messages",
        }

        for old, new in replacements.items():
            text = re.sub(
                rf"\b{re.escape(old)}\b",
                new,
                text
            )

        return text

    # ========================================================
    # DUPLICATE PROTECTION
    # ========================================================

    def _message_key(self, message):

        content = self.clean_message(
            getattr(message, "content", "")
        ).lower()

        return f"{message.author.id}:{content}"

    def is_duplicate(self, message):

        key = self._message_key(message)
        now = time.monotonic()

        old_time = self.recent_messages.get(key)

        if old_time is not None:
            if now - old_time < self.duplicate_seconds:
                return True

        self.recent_messages[key] = now

        # Small cleanup
        if len(self.recent_messages) > 500:
            cutoff = now - self.duplicate_seconds

            self.recent_messages = {
                k: v
                for k, v in self.recent_messages.items()
                if v >= cutoff
            }

        return False

    # ========================================================
    # USER CONTEXT
    # ========================================================

    def remember_context(self, user_id, text):

        if not text:
            return

        history = self.user_context.setdefault(
            user_id,
            []
        )

        history.append(text[:2000])

        # Keep only recent context
        if len(history) > 8:
            del history[:-8]

    def get_context(self, user_id):

        return self.user_context.get(
            user_id,
            []
        )

    # ========================================================
    # BASIC REQUEST TYPE
    # ========================================================

    def detect_basic_request(self, text):

        t = self.normalize_text(text)

        if not t:
            return "empty"

        # Stop
        if re.search(
            r"\b(stop|band kar|disable|pause|ruk ja)\b",
            t
        ):
            return "stop"

        # Resume
        if re.search(
            r"\b(resume|start again|chalu kar|on kar|enable|continue)\b",
            t
        ):
            return "resume"

        # Discord action
        discord_words = (
            "channel",
            "category",
            "role",
            "announcement",
            "message bhej",
            "msg bhej",
            "rename",
            "delete",
            "remove",
            "create",
            "bana",
            "banao",
        )

        if any(word in t for word in discord_words):
            return "discord_action"

        return "general"

    # ========================================================
    # PROCESS CONTROL REQUEST
    # ========================================================

    async def handle_control_request(self, message):

        text = self.normalize_text(
            self.clean_message(message.content)
        )

        if re.search(
            r"\b(stop|band kar|disable|pause|ruk ja)\b",
            text
        ):
            self.disable()

            await message.reply(
                "🛑 Elyx Core temporarily stop kar diya.",
                mention_author=False
            )

            return True

        if re.search(
            r"\b(resume|start again|chalu kar|on kar|enable|continue)\b",
            text
        ):
            self.enable()

            await message.reply(
                "▶️ Elyx Core dobara active kar diya.",
                mention_author=False
            )

            return True

        return False

# ============================================================
# ELYX CORE — MAIN ROUTER
# ============================================================

    async def process_message(
        self,
        message,
        understand_request=None,
        development_handler=None,
        general_chat_handler=None,
    ):
        """
        Existing main.py systems ko use karta hai.

        IMPORTANT:
        Ye khud koi on_message listener register nahi karta.
        """

        if not self.enabled:
            return True

        if message is None:
            return False

        if getattr(message.author, "bot", False):
            return False

        if not getattr(message, "guild", None):
            return False

        if not self.has_developer_access(message.author):
            return False

        content = self.clean_message(
            message.content
        )

        if not content:
            return False

        # Duplicate protection
        if self.is_duplicate(message):
            logger.info(
                "Duplicate request ignored from %s",
                message.author.id
            )
            return True

        # Control commands first
        if await self.handle_control_request(message):
            return True

        # Save short context
        self.remember_context(
            message.author.id,
            content
        )

        request_type = self.detect_basic_request(
            content
        )

        try:

            # =================================================
            # EXISTING MAIN.PY AI UNDERSTANDING
            # =================================================

            if understand_request is not None:

                understanding = await understand_request(
                    content,
                    message.author.id
                )

            else:

                understanding = {
                    "intent": request_type
                }

            if not isinstance(
                understanding,
                dict
            ):
                understanding = {
                    "intent": request_type
                }

            intent = str(
                understanding.get(
                    "intent",
                    request_type
                )
            ).lower()

            needs_code = bool(
                understanding.get(
                    "needs_code_changes",
                    False
                )
            )

            # =================================================
            # DEVELOPMENT / DISCORD ACTION
            # =================================================

            if (
                needs_code
                or intent in (
                    "create_feature",
                    "modify_feature",
                    "fix_bug",
                    "discord_server_action",
                )
            ):

                if development_handler is not None:
                    await development_handler(
                        message
                    )

                return True

            # =================================================
            # GENERAL DEVELOPER CHAT
            # =================================================

            if general_chat_handler is not None:

                await general_chat_handler(
                    message
                )

                return True

            return False

        except Exception as error:

            logger.exception(
                "ELYX CORE ROUTER ERROR: %s",
                error
            )

            try:

                await message.reply(
                    "⚠️ Request process karte waqt error aaya. Existing Elyx system ko check karna hoga.",
                    mention_author=False
                )

            except Exception:
                pass

            return True

    # ========================================================
    # STATUS
    # ========================================================

    def status(self):

        return {
            "enabled": self.enabled,
            "processing": len(self.processing),
            "recent_messages": len(
                self.recent_messages
            ),
            "users_with_context": len(
                self.user_context
            ),
        }


# ============================================================
# END OF ELYX CORE
# ============================================================


  
