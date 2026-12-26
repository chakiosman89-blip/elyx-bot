import os
import json
import time
import asyncio
import traceback
from collections import defaultdict
import discord
from discord.ext import commands
from pymongo import MongoClient
from github import Github
from google import genai
from google.genai import types

# --- FADEHOST ENV VARIABLES ---
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MONGO_URI = os.getenv("MONGO_URI")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")
BOT_NICKNAME = os.getenv("BOT_NICKNAME", "elyx").lower()

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise ValueError("DISCORD_TOKEN ya GEMINI_API_KEY missing hai!")

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)
ai_client = genai.Client(api_key=GEMINI_API_KEY)

# --- LIFETIME CLOUD MEMORY (MongoDB) ---
memory_col = None
local_fallback_memory = {}

if MONGO_URI:
    try:
        mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        db = mongo_client["elyx_master_ai"]
        memory_col = db["server_memory"]
        print("MongoDB Lifetime Memory Connected!")
    except Exception as e:
        print(f"MongoDB warning: {e}")

def get_memory(guild_id: int):
    default_doc = {
        "_id": guild_id,
        "rules": ["2 second mein 2 se zyada message bhejne wale ka message delete karo."],
        "chat_channels": [],
        "history": [],
        "pending_action": None
    }
    if memory_col is not None:
        doc = memory_col.find_one({"_id": guild_id})
        if not doc:
            memory_col.insert_one(default_doc)
            return default_doc
        return doc
    return local_fallback_memory.setdefault(guild_id, default_doc)

def save_memory(guild_id: int, doc: dict):
    doc["history"] = doc["history"][-25:]
    if memory_col is not None:
        memory_col.update_one({"_id": guild_id}, {"$set": doc}, upsert=True)
    else:
        local_fallback_memory[guild_id] = doc

msg_tracker = defaultdict(list)

# --- GITHUB SELF-CODING ENGINE ---
def github_read_file(file_path: str = "bot.py") -> str:
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return "GITHUB_TOKEN ya GITHUB_REPO set nahi hai."
    try:
        g = Github(GITHUB_TOKEN)
        repo = g.get_repo(GITHUB_REPO)
        contents = repo.get_contents(file_path)
        return contents.decoded_content.decode("utf-8")
    except Exception as e:
        return f"GitHub Read Error: {e}"

def github_update_file(file_path: str, new_content: str, commit_msg: str) -> str:
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return "GITHUB_TOKEN ya GITHUB_REPO set nahi hai."
    try:
        g = Github(GITHUB_TOKEN)
        repo = g.get_repo(GITHUB_REPO)
        contents = repo.get_contents(file_path)
        repo.update_file(contents.path, commit_msg, new_content, contents.sha)
        return f"GitHub par {file_path} update ho gaya! Commit: '{commit_msg}'."
    except Exception as e:
        return f"GitHub Update Error: {e}"

# --- DYNAMIC DISCORD ACTION EXECUTOR ---
async def run_discord_action(code_str: str, message: discord.Message, replied_user, doc: dict):
    lines = code_str.strip().splitlines()
    if lines and lines[0].strip().startswith(chr(96) * 3):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith(chr(96) * 3):
        lines = lines[:-1]
    clean_code = "\n".join(lines).strip()

    if not clean_code or clean_code == "PASS":
        return

    indented = "\n".join(f"    {line}" for line in clean_code.splitlines())
    wrapper = (
        "async def _exec_fn(bot, message, guild, channel, author, replied_user, doc, save_memory, github_read_file, github_update_file, discord):\n"
        f"{indented}"
    )
    local_env = {}
    exec(wrapper, globals(), local_env)
    return await local_env["_exec_fn"](
        bot, message, message.guild, message.channel, message.author,
        replied_user, doc, save_memory, github_read_file, github_update_file, discord
    )

@bot.event
async def on_ready():
    print(f"🔥 {bot.user} Online! All Systems Ready.")

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return

    # 1. 2-Second Anti-Spam Block
    now = time.time()
    uid = message.author.id
    msg_tracker[uid] = [t for t in msg_tracker[uid] if now - t <= 2.0]
    msg_tracker[uid].append(now)
    if len(msg_tracker[uid]) > 2:
        try:
            await message.delete()
        except discord.Forbidden:
            await message.channel.send("⚠️ Spam rokne ke liye mujhe Manage Messages permission chahiye!")
        return

    doc = get_memory(message.guild.id)
    is_owner = (message.author.id == message.guild.owner_id)
    is_admin = message.author.guild_permissions.administrator or is_owner
    content_lower = message.content.lower()

    # 2. Dangerous Action Confirmation
    if is_owner and doc.get("pending_action"):
        yes_words = ["haan", "ha", "yes", "kar de", "karde", "ok", "confirm", "done"]
        no_words = ["nahi", "na", "no", "cancel", "mat kar", "rehne de"]
        words = content_lower.split()
        if any(w in words for w in yes_words) or "kar de" in content_lower:
            action_code = doc["pending_action"]["code"]
            doc["pending_action"] = None
            save_memory(message.guild.id, doc)
            try:
                await run_discord_action(action_code, message, None, doc)
            except discord.Forbidden as perm_err:
                await message.reply(f"⚠️ Permission missing hai (`{perm_err.text}`) ya mera role us bande se neeche hai!")
            except Exception as e:
                await message.reply(f"Action mein error aaya: `{e}`")
            return
        elif any(w in words for w in no_words) or "mat kar" in content_lower:
            doc["pending_action"] = None
            save_memory(message.guild.id, doc)
            await message.reply("Thik hai bhai, cancel kar diya!")
            return

    is_mentioned = (bot.user in message.mentions) or ("bot" in content_lower) or (BOT_NICKNAME in content_lower)
    is_reply_to_bot = (message.reference and message.reference.resolved and message.reference.resolved.author == bot.user)
    is_auto_channel = message.channel.id in doc.get("chat_channels", [])

    replied_user = None
    replied_info = "None"
    if message.reference and message.reference.resolved:
        ref_msg = message.reference.resolved
        if ref_msg.author != bot.user:
            replied_user = ref_msg.author
            replied_info = f"{replied_user.name} (ID: {replied_user.id}) ne kaha tha: '{ref_msg.content}'"

    doc["history"].append(f"[#{message.channel.name}] {message.author.name}: {message.content}")
    save_memory(message.guild.id, doc)

    should_think = is_mentioned or is_reply_to_bot or is_auto_channel or ("?" in message.content) or len(doc["rules"]) > 1
    if not should_think:
        return

    bot_perms = message.guild.me.guild_permissions
    missing_perms = [p for p, v in {
        "Administrator": bot_perms.administrator,
        "Kick Members": bot_perms.kick_members,
        "Ban Members": bot_perms.ban_members,
        "Moderate Members": bot_perms.moderate_members,
        "Manage Roles": bot_perms.manage_roles,
        "Manage Channels": bot_perms.manage_channels,
        "Manage Messages": bot_perms.manage_messages
    }.items() if not v]

    prompt = (
        f"Tu is Discord server ka ek super-intelligent AI admin aur loyal dost hai. Server Owner {message.guild.owner.name} hai.\n"
        f"Server Rules: {json.dumps(doc['rules'], ensure_ascii=False)}\n"
        f"Auto-Chat Channels: {doc.get('chat_channels', [])}\n"
        f"Current Channel: #{message.channel.name} (ID: {message.channel.id})\n"
        f"Recent Chat: {json.dumps(doc['history'][-12:], ensure_ascii=False)}\n"
        f"Replied User: {replied_info}\n"
        f"Bot Missing Permissions: {missing_perms}\n"
        f"Message -> User: {message.author.name} (Is_Owner={is_owner}, Is_Admin={is_admin}) | Text: '{message.content}'\n"
        f"Directly Called Bot: {is_mentioned or is_reply_to_bot}\n\n"
        "Available variables/functions: bot, message, guild, channel, author, replied_user, doc, save_memory, github_read_file(file_path), github_update_file(file_path, new_content, commit_msg), discord.\n\n"
        "Instructions:\n"
        "1. Self-Coding / GitHub Bug-Fix (SIRF Is_Owner=True): Agar owner bole ki apne GitHub code mein bug fix kar ya naya feature push kar, toh github_read_file('bot.py') se padh, update kar, aur github_update_file('bot.py', updated_code, 'AI Auto-Update') chala kar reply de.\n"
        "2. Permission Check: Agar kisi kaam ki permission Bot Missing Permissions mein hai aur Administrator False hai, toh pehle role edit karke permission on karne ki koshish kar, warna reply bhej ki kaunsi permission on karni hai.\n"
        "3. Dangerous Actions (Owner se Puch Ke): Kick, Ban, Timeout, Channel Delete, Role Delete, ya Bulk Message Delete turant mat kar. Exact Python code ko doc['pending_action'] = {'code': '...'} aur save_memory(guild.id, doc) mein save kar, aur owner se Haan/Nahi confirm karne ka reply bhej.\n"
        "4. Safe Server Actions (Is_Admin=True): Role banana, channel banana, giveaway, embed, rules save karna (doc['rules'].append(...)), auto-chat channel set karna (doc['chat_channels'].append(channel.id)) seedha execute karke confirmation de.\n"
        "5. Dost Jaisa Reply: Agar kisi ne bot ki baat ki, tag kiya, auto-chat channel mein bola, ya sawal poocha toh await message.reply('...') se mast Hinglish mein reply de. Warna SIRF PASS likh.\n"
        "SIRF valid Python code ya PASS likh."
    )

    error_history = ""
    for attempt in range(3):
        try:
            full_prompt = prompt if not error_history else f"{prompt}\n\nError fix kar:\n{error_history}"
            res = ai_client.models.generate_content(
                model="gemini-3.5-flash-lite",
                
                                contents=full_prompt,
                config=types.GenerateContentConfig(temperature=0.3)
            )
            code_out = res.text.strip()
            if code_out != "PASS":
                async with message.channel.typing():
                    await run_discord_action(code_out, message, replied_user, doc)
            break
        except discord.Forbidden as perm_e:
            await message.reply(f"⚠️ Discord ne rok diya! Meri permission missing hai ya role neeche hai: `{perm_e.text}`")
            break
        except Exception as e:
            error_history = traceback.format_exc()
            if attempt == 2 and (is_mentioned or is_reply_to_bot):
                await message.reply(f"Bhai 3 try ke baad error aaya: `{e}`")

bot.run(DISCORD_TOKEN)
