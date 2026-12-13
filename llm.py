"""Small client for any OpenAI-compatible chat API (Gemini, Groq, OpenAI, Ollama).
If no key is set, or a call fails, the engine falls back to its built-in rules."""
import json, os, urllib.request


def load_env(path=".env"):
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def enabled():
    return bool(os.environ.get("LLM_API_KEY"))


def chat(system, user, json_mode=False):
    base = os.environ.get("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/").rstrip("/")
    body = {"model": os.environ.get("LLM_MODEL", "gemini-3.8-flash"), "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["LLM_API_KEY"]})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.load(r)["choices"][0]["message"]["content"].strip()
