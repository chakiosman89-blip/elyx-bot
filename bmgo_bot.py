import os
import sys
import subprocess

# Libraries ko bina requirements.txt ke auto-install karna
for pkg in ["requests", "websocket-client"]:
    try:
        __import__(pkg.replace("-", "_").split("_")[0])
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])

import time
import json
import uuid
import requests
import websocket

# Fadehost ke Variables se ID aur Password uthana
USER_ID = os.environ.get("BMGO_ID")
PASSWORD = os.environ.get("BMGO_PASS")

# BMGO ke asli servers
LOGIN_URL = "https://sandboxol.com"
CHAT_WS_URL = "wss://te-push.sandboxol.cn/ws"

# Fixed Headers (package-name aur device-id ke saath)
HEADERS = {
    "User-Agent": "okhttp/4.9.3",
    "Content-Type": "application/json; charset=utf-8",
    "package-name": "com.sandboxol.blockymods",
    "language": "en",
    "client-version": "2.98.1",
    "device-id": str(uuid.uuid4()).replace("-", ""),
    "platform": "android"
}

def get_access_token():
    if not USER_ID or not PASSWORD:
        print("Error: Fadehost Variables me BMGO_ID ya BMGO_PASS missing hai!")
        return None

    clean_id = str(USER_ID).strip()
    payload = {
        "userId": int(clean_id) if clean_id.isdigit() else clean_id,
        "password": str(PASSWORD).strip()
    }

    try:
        print(f"Login try kar rahe hain User ID: {clean_id}...")
        response = requests.post(LOGIN_URL, json=payload, headers=HEADERS, timeout=15)
        print("Server Status Code:", response.status_code)
        
        data = response.json()
        if "accessToken" in str(data):
            token = data.get("data", {}).get("accessToken")
            print("Login Successful! Access Token mil gaya.")
            return token
        else:
            print("Login Response:", data)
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
        send_group_reply(ws, group_id, "Commands: !ping, !help, !rules, !info")
    elif msg == "!rules":
        send_group_reply(ws, group_id, "Group Rules: 1. No Spam 2. Respect Everyone 3. No Scam Links")
    elif msg == "!info":
        send_group_reply(ws, group_id, "Ye ek automated BMGO Group Helper Bot hai.")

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

    ws = websocket.WebSocketApp(
        CHAT_WS_URL,
        header=HEADERS,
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
        
