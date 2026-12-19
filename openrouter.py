import os
import time
from pathlib import Path

import requests

PROMPT_FILE = "prompt.txt"
# An OpenRouter model ID, in the form "provider/model-name". evaluate_all.py overrides it with OPENROUTER_MODEL.
MODEL = os.environ.get("OPENROUTER_MODEL", "nvidia/nemotron-3.5-super-vl:free")
URL = "https://openrouter.ai/api/v1/chat/completions"


def send_prompt():
    """Send the contents of PROMPT_FILE to OpenRouter. Return the reply and the model, tokens, cost and time."""
    prompt = Path(PROMPT_FILE).read_text(encoding="utf-8")

    start = time.time()
    response = requests.post(
        URL,
        headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
        json={"model": MODEL, "messages": [{"role": "user", "content": prompt}]},
    )
    if not response.ok:
        raise SystemExit(f"OpenRouter error {response.status_code}: {response.text}")

    reply = response.json()
    usage = reply.get("usage", {})
    info = {
        "model": reply.get("model", MODEL),
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        "cost": usage.get("cost"),
        "seconds": round(time.time() - start, 1),
    }
    return reply["choices"][0]["message"]["content"], info


if __name__ == "__main__":
    print(send_prompt()[0])
