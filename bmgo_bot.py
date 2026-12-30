import os
import sys
import subprocess

# Zaroori libraries auto-install karna
for pkg in ["requests", "websocket-client"]:
    try:
        __import__(pkg.replace("-", "_").split("_")[0])
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])

import time
import json
import uuid
import random
import hashlib
import requests
import websocket

# Fadehost ke Variables se ID aur Password uthana
USER_ID = os.environ.get("BMGO_ID")
PASSWORD = os.environ.get("BMGO_PASS")

# BMGO ka asli Login API aur Chat Server
LOGIN_URL = "https://sandboxol.com"
CHAT_WS_URL = "wss://te-push.sandboxol.cn/ws"

# Asli mobile app jaise Headers
HEADERS = {
    "User-Agent": "okhttp/4.9.3",
    "Content-Type": "application/json; charset=utf-8",
    "package-name": "com.sandboxol.blockymods",
    "language": "en",
    "client-version": "3.36.1",
    "device-id": str(uuid.uuid4()).replace("-", ""),
    "platform": "android"
}

def get_access_token():
    if not USER_ID or not PASSWORD:
        print("Error: Fadehost Variables me BMGO_ID ya BMGO_PASS missing hai!")
        return None

    clean_id = str(USER_ID).strip()
    md5_password = hashlib.md5(str(PASSWORD).strip().encode('utf-8')).hexdigest()

    payload = {
        "userId": int(clean_id) if clean_id.isdigit() else clean_id,
        "password": md5_password
    }

    try:
        print(f"Automatic Login try kar rahe hain User ID: {clean_id}...")
        response = requests.post(LOGIN_URL, json=payload, headers=HEADERS, timeout=15)
        print("Server Status Code:", response.status_code)
        
        data = response.json()
        if data.get("code") == 1 or "accessToken" in str(data):
            token = data.get("data", {}).get("accessToken")
            print("Login Successful! Naya Access Token mil gaya.")
            return token
        else:
            print("Login Failed Response:", data)
            return None
    except Exception as e:
        print("Login Error:", e)
        return None

def send_group_reply(ws, group_id, text):
    reply = {
        "type": "group_msg",
        "groupId": group_id,
        "content": text
    }
    ws.send(json.dumps(reply))

def handle_commands(ws, message_data):
    msg = str(message_data.get("content", "")).strip().lower()
    group_id = message_data.get("groupId")

    if not group_id:
        return

    if msg == "!ping":
        send_group_reply(ws, group_id, "Pong! BMGO Bot 24/7 Online hai.")
    elif msg == "!help":
        send_group_reply(ws, group_id, "Commands: !ping, !help, !rules, !info, !dice, !flip")
    elif msg == "!rules":
        send_group_reply(ws, group_id, "Group Rules: 1. No Spam 2. Respect Everyone 3. No Scam Links")
    elif msg == "!info":
        send_group_reply(ws, group_id, "Main ek automated BMGO Group Helper Bot hoon!")
    elif msg == "!dice":
        number = random.randint(1, 6)
        send_group_reply(ws, group_id, f"Dice roll hua: {number} aaya!")
    elif msg == "!flip":
        coin = random.choice(["Heads", "Tails"])
        send_group_reply(ws, group_id, f"Coin toss: {coin} aaya!")

def start_bot():
    token = get_access_token()
    if not token:
        print("Token nahi mila. 15 second me dubara try kar rahe hain...")
        return

    def on_open(ws):
        print("BMGO Chat Server se connect ho gaya!")
        auth_data = {
            "userId": str(USER_ID).strip(),
            "accessToken": token
        }
        ws.send(json.dumps(auth_data))

    def on_message(ws, message):
        try:
            data = json.loads(message)
            handle_commands(ws, data)
        except Exception as e:
            print("Message read error:", e)

    def on_error(ws, error):
        print("WebSocket Error:", error)

    def on_close(ws, close_status_code, close_msg):
        print("Connection band ho gaya. Reconnecting...")

    ws_headers = [f"{k}: {v}" for k, v in HEADERS.items() if k.lower() != "content-type"]

    ws = websocket.WebSocketApp(
        CHAT_WS_URL,
        header=ws_headers,
        on_open=on_open,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close
    )
    ws.run_forever()

if __name__ == "__main__":
    while True:
        start_bot()
        time.sleep(15)
        
