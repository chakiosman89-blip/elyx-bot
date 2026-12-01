import os
import sys
import discord

from discord.ext import commands


# ==========================================
# ELYX OS — CONTROL CENTER
# ==========================================

HARD_ACCESS_ID = 1572448688700391454

OWNER_IDS = {HARD_ACCESS_ID}

for item in os.getenv("OWNER_ID", "").split(","):
    if item.strip().isdigit():
        OWNER_IDS.add(int(item.strip()))


GITHUB_URL = "https://github.com/chakiosman89-blip/elyx-bot"
FADEHOST_URL = "https://fadehost.in/"


# ==========================================
# MAIN.PY CONNECTION
# ==========================================

def get_main():
    return sys.modules.get("__main__")


def get_value(name, default=None):
    main = get_main()

    if main is None:
        return default

    return getattr(main, name, default)


def is_owner(user):

    if not user:
        return False

    if user.id in OWNER_IDS:
        return True

    if isinstance(user, discord.Member):
        return any(
            role.id in OWNER_IDS
            for role in user.roles
        )

    return False


# ==========================================
# EMBED SYSTEM
# ==========================================

def make_embed(title, description, color=None):

    embed = discord.Embed(
        title=title,
        description=description,
        color=color or discord.Color.from_rgb(35, 134, 54)
    )

    embed.set_footer(
        text="Created with vision. Built with intelligence. — OPENAI ELYX DEVELOPER"
    )

    return embed


def get_bot_status(bot):

    latency = (
        round(bot.latency * 1000)
        if bot.is_ready()
        else 0
    )

    return (
        f"**Bot:** {'🟢 Online' if bot.is_ready() else '🔴 Offline'}\n"
        f"**Ping:** `{latency} ms`\n"
        f"**Servers:** `{len(bot.guilds)}`\n"
        f"**Cogs:** `{len(bot.cogs)}`"
    )


# ==========================================
# OWNER SECURITY
# ==========================================

class OwnerView(discord.ui.View):

    def __init__(self, bot):
        super().__init__(timeout=300)
        self.bot = bot

    async def interaction_check(self, interaction):

        if not is_owner(interaction.user):

            await interaction.response.send_message(
                "🔒 Access Denied! Sirf authorized Owner use kar sakta hai.",
                ephemeral=True
            )

            return False

        return True


# ==========================================
# HOME PANEL
# ==========================================

class ElyxHomeView(OwnerView):

    def __init__(self, bot):

        super().__init__(bot)

        # Working external links
        self.add_item(
            discord.ui.Button(
                label="GitHub Repository",
                emoji="🐙",
                style=discord.ButtonStyle.link,
                url=GITHUB_URL,
                row=4
            )
        )

        self.add_item(
            discord.ui.Button(
                label="FadeHost",
                emoji="☁️",
                style=discord.ButtonStyle.link,
                url=FADEHOST_URL,
                row=4
            )
        )

    # ======================================
    # SYSTEM STATUS
    # ======================================

    @discord.ui.button(
        label="System Status",
        emoji="📊",
        style=discord.ButtonStyle.primary
    )
    async def status_button(self, interaction, button):

        embed = make_embed(
            "Elyx OS — System Status",
            get_bot_status(self.bot)
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # AI STATUS
    # ======================================

    @discord.ui.button(
        label="AI Status",
        emoji="🧠",
        style=discord.ButtonStyle.success
    )
    async def ai_button(self, interaction, button):

        health = get_value("get_ai_health_summary")

        if callable(health):

            try:
                result = health()

                if hasattr(result, "__await__"):
                    result = await result

                description = str(result)[:3500]

            except Exception as error:

                description = f"AI Health Error: `{error}`"

        else:

            description = (
                "AI health function main.py mein available nahi hai."
            )

        embed = make_embed(
            "Elyx AI — Provider Status",
            description
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # MEMORY
    # ======================================

    @discord.ui.button(
        label="Memory",
        emoji="🧩",
        style=discord.ButtonStyle.secondary
    )
    async def memory_button(self, interaction, button):

        memories = get_value("USER_MEMORIES", None)

        if memories is None:
            memories = get_value("user_memories", {})

        try:
            total = len(memories)
        except Exception:
            total = 0

        embed = make_embed(
            "Elyx Memory System",
            f"**Stored Memory Entries:** `{total}`\n\n"
            "Actual memory data main.py ke memory manager par depend karta hai."
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # FEATURES
    # ======================================

    @discord.ui.button(
        label="Features",
        emoji="⚙️",
        style=discord.ButtonStyle.secondary
    )
    async def features_button(self, interaction, button):

        features = get_value("FEATURES", None)

        if features is None:
            features = get_value("ACTIVE_FEATURES", {})

        if isinstance(features, dict):

            lines = []

            for name, data in list(features.items())[:20]:

                lines.append(
                    f"• `{name}` — `{str(data)[:80]}`"
                )

            description = "\n".join(lines)

            if not description:
                description = "Koi feature record nahi mila."

        else:

            description = (
                "Feature registry main.py mein available nahi hai."
            )

        embed = make_embed(
            "Elyx Feature Manager",
            description[:3800]
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # COGS
    # ======================================

    @discord.ui.button(
        label="Cogs",
        emoji="📦",
        style=discord.ButtonStyle.secondary
    )
    async def cogs_button(self, interaction, button):

        loaded = list(self.bot.extensions.keys())

        cog_names = list(self.bot.cogs.keys())

        description = (
            f"**Loaded Extensions:** `{len(loaded)}`\n"
            f"**Loaded Cogs:** `{len(cog_names)}`\n\n"
        )

        if loaded:

            description += "**Extensions:**\n"

            description += "\n".join(
                f"• `{name}`"
                for name in loaded[:20]
            )

        else:

            description += "Abhi koi extension loaded nahi hai."

        embed = make_embed(
            "Elyx Cog Manager",
            description[:3800]
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # ERRORS
    # ======================================

    @discord.ui.button(
        label="Errors",
        emoji="🚨",
        style=discord.ButtonStyle.danger
    )
    async def errors_button(self, interaction, button):

        errors = get_value("LAST_RUNTIME_ERROR", "")

        if not errors:
            errors = get_value("CONSOLE_ERRORS", [])

        if isinstance(errors, (list, tuple)):

            description = "\n".join(
                str(item)
                for item in list(errors)[-8:]
            )

        else:

            description = str(errors)

        if not description.strip():

            description = (
                "✅ Koi recorded runtime error nahi mila."
            )

        embed = make_embed(
            "Elyx Error Monitor",
            f"```text\n{description[:3000]}\n```",
            discord.Color.red()
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # BACKUPS
    # ======================================

    @discord.ui.button(
        label="Backups",
        emoji="💾",
        style=discord.ButtonStyle.secondary
    )
    async def backups_button(self, interaction, button):

        backup_dir = "bot_data/backups"

        if os.path.isdir(backup_dir):

            files = sorted(
                os.listdir(backup_dir),
                reverse=True
            )

            description = "\n".join(
                f"• `{name}`"
                for name in files[:20]
            )

            if not description:
                description = "Backup folder empty hai."

        else:

            description = (
                "Backup folder abhi available nahi hai."
            )

        embed = make_embed(
            "Elyx Backup Center",
            description[:3800]
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    # ======================================
    # REFRESH
    # ======================================

    @discord.ui.button(
        label="Refresh",
        emoji="🔄",
        style=discord.ButtonStyle.success
    )
    async def refresh_button(self, interaction, button):

        embed = make_home_embed(self.bot)

        await interaction.response.edit_message(
            embed=embed,
            view=ElyxHomeView(self.bot)
        )


# ==========================================
# HOME EMBED
# ==========================================

def make_home_embed(bot):

    description = (
        "Welcome to **Elyx OS — Control Center**\n\n"

        "Apne AI Developer Bot ka system yahan se monitor karo.\n\n"

        "📊 **System Status** — Bot health aur ping\n"
        "🧠 **AI Status** — Gemini / Groq health\n"
        "🧩 **Memory** — Stored memory information\n"
        "⚙️ **Features** — Feature registry\n"
        "📦 **Cogs** — Loaded modules\n"
        "🚨 **Errors** — Runtime errors\n"
        "💾 **Backups** — Backup files\n\n"

        "🔒 **Security:** Owner-only Control Center"
    )

    embed = make_embed(
        "📱 Elyx OS — Control Center",
        description,
        discord.Color.from_rgb(30, 31, 34)
    )

    embed.add_field(
        name="Live System",
        value=get_bot_status(bot),
        inline=False
    )

    if bot.user:

        embed.set_thumbnail(
            url=bot.user.display_avatar.url
        )

    return embed


# ==========================================
# MAIN COG
# ==========================================

class ElyxPanelCog(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.command(
        name="panel",
        aliases=["app", "studio"]
    )
    async def panel(self, ctx):

        if not is_owner(ctx.author):

            return await ctx.reply(
                "🔒 Ye Control Center sirf authorized Owner ke liye hai."
            )

        embed = make_home_embed(self.bot)

        await ctx.reply(
            embed=embed,
            view=ElyxHomeView(self.bot)
        )


# ==========================================
# SETUP
# ==========================================

async def setup(bot):

    existing = bot.get_cog("ElyxPanelCog")

    if existing:
        await bot.remove_cog("ElyxPanelCog")

    await bot.add_cog(
        ElyxPanelCog(bot)
)
