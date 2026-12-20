"""The town's brain: Google Gemini on its free tier.

The free tier never charges you as long as the API key comes from a Google AI
Studio project with NO billing account linked. If Google says you're out of
free requests, the town simply stops for the day and tries again next run.
"""
import json
import os
import re
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class OutOfRequests(Exception):
    """Raised when the free daily quota or this run's call cap is used up."""


class Brain:
    def __init__(self, models, seconds_between_calls=13, max_calls=12):
        self.key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.practice = os.environ.get("TOWN_PRACTICE") == "1" or not self.key
        self.models = list(models)
        self.gap = seconds_between_calls
        self.max_calls = max_calls
        self.calls = 0
        self.tokens = 0
        self._last = 0.0

    def ask(self, prompt, system="", practice_answer=None):
        """Ask the brain for a JSON answer. Returns a dict or list."""
        if self.calls >= self.max_calls:
            raise OutOfRequests(f"Hit this run's cap of {self.max_calls} AI calls")
        self.calls += 1

        if self.practice:
            # Practice mode: no key needed, returns a canned answer so you can
            # see the whole town work before connecting Gemini.
            self.tokens += 1500
            return practice_answer

        wait = self.gap - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)

        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}

        last_error = "no models configured"
        for model in self.models:
            for attempt in range(3):
                self._last = time.time()
                try:
                    r = requests.post(
                        API.format(model=model),
                        headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
                        json=body,
                        timeout=120,
                    )
                except requests.RequestException as e:
                    last_error = str(e)
                    time.sleep(10)
                    continue
                if r.status_code == 429:
                    last_error = f"{model}: free quota reached"
                    if attempt < 2 and "PerMinute" in r.text:
                        time.sleep(30)
                        continue
                    break  # daily quota for this model, try the next one
                if r.status_code >= 500:
                    last_error = f"{model}: server error {r.status_code}"
                    time.sleep(15)
                    continue
                if r.status_code != 200:
                    last_error = f"{model}: {r.status_code} {r.text[:200]}"
                    break
                data = r.json()
                self.tokens += data.get("usageMetadata", {}).get("totalTokenCount", 0)
                try:
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return parse_json(text)
                except (KeyError, IndexError, ValueError) as e:
                    last_error = f"{model}: unreadable answer ({e})"
                    continue
        if "quota" in last_error:
            raise OutOfRequests(last_error)
        raise RuntimeError(last_error)


def parse_json(text):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    return json.loads(text)
