"""Provider adapters. Each returns (text, usage). Model ids come from env vars; nothing is guessed
except the Anthropic default. Costs are only computed if you supply prices (USD per 1M tokens)."""
import json, os, urllib.request

class ProviderError(Exception): pass

def _post(url, headers, body, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:
        raise ProviderError(str(e)[:300])

class Provider:
    name = "base"
    def __init__(self, model_id): self.model_id = model_id
    def complete(self, system, prompt): raise NotImplementedError
    def cost(self, usage):
        pin = os.environ.get(f"COLLECTIVE_{self.name.upper()}_PRICE_IN")
        pout = os.environ.get(f"COLLECTIVE_{self.name.upper()}_PRICE_OUT")
        if pin and pout and usage.get("in") is not None:
            return (usage["in"] * float(pin) + usage["out"] * float(pout)) / 1e6
        return None

class Anthropic(Provider):
    name = "anthropic"
    def complete(self, system, prompt):
        key = os.environ.get("ANTHROPIC_API_KEY") or self._missing()
        r = _post("https://api.anthropic.com/v1/messages",
                  {"x-api-key": key, "anthropic-version": "2023-06-01"},
                  {"model": self.model_id, "max_tokens": 800, "system": system,
                   "messages": [{"role": "user", "content": prompt}]})
        try:
            return r["content"][0]["text"], {"in": r["usage"]["input_tokens"], "out": r["usage"]["output_tokens"]}
        except Exception: raise ProviderError(f"unexpected response: {str(r)[:200]}")
    def _missing(self): raise ProviderError("ANTHROPIC_API_KEY not set")

class OpenAI(Provider):
    name = "openai"
    def complete(self, system, prompt):
        key = os.environ.get("OPENAI_API_KEY") or self._missing()
        r = _post("https://api.openai.com/v1/chat/completions", {"Authorization": f"Bearer {key}"},
                  {"model": self.model_id, "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
        try:
            u = r.get("usage", {})
            return r["choices"][0]["message"]["content"], {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}
        except Exception: raise ProviderError(f"unexpected response: {str(r)[:200]}")
    def _missing(self): raise ProviderError("OPENAI_API_KEY not set")

class Google(Provider):
    name = "google"
    def complete(self, system, prompt):
        key = os.environ.get("GOOGLE_API_KEY") or self._missing()
        r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent",
                  {"x-goog-api-key": key},
                  {"systemInstruction": {"parts": [{"text": system}]},
                   "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                   "generationConfig": {"responseMimeType": "application/json"}})
        try:
            u = r.get("usageMetadata", {})
            return r["candidates"][0]["content"]["parts"][0]["text"], {"in": u.get("promptTokenCount"), "out": u.get("candidatesTokenCount")}
        except Exception: raise ProviderError(f"unexpected response: {str(r)[:200]}")
    def _missing(self): raise ProviderError("GOOGLE_API_KEY not set")

def configured_providers():
    """Providers enabled via env. Max three. OpenAI/Google need an explicit model id."""
    out = []
    if os.environ.get("ANTHROPIC_API_KEY"):
        out.append(Anthropic(os.environ.get("COLLECTIVE_ANTHROPIC_MODEL", "claude-sonnet-5-5")))
    if os.environ.get("OPENAI_API_KEY") and os.environ.get("COLLECTIVE_OPENAI_MODEL"):
        out.append(OpenAI(os.environ["COLLECTIVE_OPENAI_MODEL"]))
    if os.environ.get("GOOGLE_API_KEY") and os.environ.get("COLLECTIVE_GOOGLE_MODEL"):
        out.append(Google(os.environ["COLLECTIVE_GOOGLE_MODEL"]))
    return out
