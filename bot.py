import os
import logging
import asyncio
import tempfile
from typing import Optional

import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode

# ---------- CONFIGURATION ----------
TELEGRAM_TOKEN = "8625672345:AAGHlK4qjYjhQ2Qn6Qd_x9PKAJrTQBpKpFE"       # Get from @BotFather
GEMINI_API_KEY = "AIzaSyBsl9lzyBoJY2t-JNz7likayq2EOIf7ar4"  # Get from Google AI Studio
# -----------------------------------

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- Gemini API Call with Retry ----------
async def ask_gemini(prompt: str, max_retries: int = 3) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    headers = {"Content-Type": "application/json"}
    data = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 4000}
    }
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, headers=headers, json=data, timeout=45)
            resp.raise_for_status()
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            logger.error(f"Attempt {attempt+1} failed: {e}")
            await asyncio.sleep(2)
    return "❌ AI service failed after multiple retries. Please try again later."

# ---------- Extract Code from GitHub ----------
def get_code_from_github(url: str) -> Optional[str]:
    if "raw.githubusercontent.com" in url:
        raw_url = url
    elif "github.com" in url and "/blob/" in url:
        raw_url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    else:
        return None
    try:
        resp = requests.get(raw_url, timeout=15)
        if resp.status_code == 200 and len(resp.text) > 50:
            return resp.text
    except:
        pass
    return None

# ---------- Analyze and Generate New Bot ----------
async def analyze_and_generate(code: str):
    if len(code) > 5000:
        code = code[:5000] + "\n# ... (code truncated)"

    analysis_prompt = f"""
You are a Telegram bot expert. Analyze the following Python Telegram bot code and provide:
1. Bot functionality summary
2. List of commands/handlers
3. External APIs used
4. Any special features or security concerns

Code:
{code}
"""
    analysis = await ask_gemini(analysis_prompt)
    if "❌" in analysis:
        return analysis, ""

    generation_prompt = f"""
Based on the above analysis, write a COMPLETE, WORKING Telegram bot using python-telegram-bot v20+.
- Must include /start and /help handlers
- Should have similar functionality but not a copy
- Include error handling and comments
- Output only the code, no extra explanations

Analysis:
{analysis}

Now generate the new bot code:
"""
    new_code = await ask_gemini(generation_prompt)
    return analysis, new_code

# ---------- Bot Handlers ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Hello! I can analyze any Telegram bot script and write a similar one.\n\n"
        "Send me:\n"
        "- A GitHub link to a public bot script (main.py)\n"
        "- Or paste the code directly (min 100 characters)\n\n"
        "I will analyze it and generate a new bot script for you."
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_input = update.message.text.strip()
    wait_msg = await update.message.reply_text("⏳ Checking your input and contacting AI... please wait a moment.")

    # Determine if it's a URL or raw code
    code = None
    if user_input.startswith("http"):
        code = get_code_from_github(user_input)
        if not code:
            await wait_msg.edit_text("❌ Invalid GitHub link or file is not public. Send another link or paste the code directly.")
            return
    else:
        code = user_input

    if len(code) < 100:
        await wait_msg.edit_text("❌ Code is too short. Send at least 100 characters.")
        return

    await wait_msg.edit_text("🔍 Analyzing code with AI... (this may take 20-40 seconds)")
    analysis, new_code = await analyze_and_generate(code)

    if not new_code or "❌" in analysis:
        await wait_msg.edit_text(f"⚠️ Error:\n{analysis[:300]}")
        return

    # Send analysis first
    analysis_short = analysis[:800] + "..." if len(analysis) > 800 else analysis
    await wait_msg.edit_text("✅ Analysis ready!")
    await update.message.reply_text(f"📊 *Bot Analysis*\n{analysis_short}", parse_mode=ParseMode.MARKDOWN)

    # Send generated code (as file if too long)
    if len(new_code) > 3500:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(new_code)
            tmp_path = f.name
        await update.message.reply_document(
            document=open(tmp_path, "rb"),
            filename="generated_bot.py",
            caption="🤖 Here is your generated bot script. Download and run it."
        )
        os.unlink(tmp_path)
    else:
        await update.message.reply_text(
            f"🤖 *Generated Bot Code:*\n```python\n{new_code}\n```",
            parse_mode=ParseMode.MARKDOWN
        )

    # Warn if token placeholder exists
    if "YOUR_TOKEN" in new_code or "BOT_TOKEN = \"" in new_code:
        await update.message.reply_text("🔐 Reminder: Replace placeholder tokens with your real bot token before running.")

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception occurred", exc_info=context.error)
    if update and update.effective_message:
        await update.effective_message.reply_text("⚠️ An internal error occurred. Please try again with /start.")

def main():
    if TELEGRAM_TOKEN == "YOUR_BOT_TOKEN_HERE" or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
        print("❌ Please set your TELEGRAM_TOKEN and GEMINI_API_KEY in the script first!")
        return

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("✅ Bot is running. Go to Telegram and send /start to your bot.")
    app.run_polling()

if __name__ == "__main__":
    main()