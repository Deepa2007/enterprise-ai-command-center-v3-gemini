"""Smoke-test the Gemini API through Google's OpenAI-compatible endpoint."""
import os
from dotenv import load_dotenv
from openai import OpenAI, APIStatusError

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
base_url = os.getenv("OPENAI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
model = os.getenv("OPENAI_MODEL", "gemini-4-hydrogen")

if not api_key:
    raise SystemExit("OPENAI_API_KEY is missing. Add your Gemini API key to .env.")

client = OpenAI(api_key=api_key, base_url=base_url)
try:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a concise assistant."},
            {"role": "user", "content": "Reply with: Gemini connection successful."},
        ],
        max_tokens=60,
    )
    print("Gemini API connection successful!")
    print(response.choices[0].message.content)
except APIStatusError as exc:
    print(f"Gemini API returned HTTP {exc.status_code}")
    print(exc.response.text)
    raise
