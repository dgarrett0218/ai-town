"""The town's brain: Google Gemini on its free tier, used slowly and on a daily budget.

The free tier never charges you as long as the API key comes from a Google AI Studio
project with NO billing account linked.

Budget rules (set in config.json -> "brain"):
  - daily_ai_requests: the most requests the town sends to Google in one day (Eastern time).
  - morning_share: the morning run may use only this part of the day (0.5 = half),
    so the afternoon run always has its share left.
  - seconds_between_calls: a pause between requests, so the town never rushes.
Every request sent to Google counts, including retries, so the budget is never exceeded.
"""
import json
import re
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class OutOfRequests(Exception):
    """This run's share of the daily budget (or Google's free quota) is used up."""


class Brain:
    """Three levels of brain:
      - lite: the cheap, fast model for simple jobs (its own daily budget, so it never eats the main one)
      - main: the normal model for most districts
      - top:  the strongest model, for the Mayor's final decision (falls back to main if Google says no)"""
    def __init__(self, key, models, seconds_between_calls, allowance, practice=False,
                 lite_models=None, lite_allowance=0, lite_labels=(), top_models=None, top_labels=()):
        self.key = key
        self.lite_models = list(lite_models or [])
        self.lite_allowance = max(0, int(lite_allowance))
        self.lite_requests = 0
        self.lite_labels = set(lite_labels)
        self.top_models = list(top_models or [])
        self.top_labels = set(top_labels)
        self.top_failed = False
        self.skills = {}          # label prefix -> skill text (town/skills/*.md)
        self.voice = ""           # Dev's voice, added for jobs that write for an audience
        self.notes = {}           # label prefix -> the Mayor's fix for that unit (from his last grade)
        self.voice_labels = ()
        self.practice = practice or not key
        self.models = list(models)
        self.gap = seconds_between_calls
        self.allowance = max(0, int(allowance))   # requests this run may send
        self.requests = 0                         # requests actually sent (all count)
        self.calls = 0                            # questions answered
        self.tokens = 0
        self._last = 0.0
        self.quota_hit = False

    def with_skills(self, system, label):
        """Each district only reads its own skill file (plus Dev's voice when it writes for people)."""
        best = max((k for k in self.skills if label.startswith(k)), key=len, default=None)
        extra = []
        if best:
            extra.append(self.skills[best])
        if self.voice and any(label.startswith(v) for v in self.voice_labels):
            extra.append(self.voice)
        note = max((k for k in self.notes if label.startswith(k)), key=len, default=None)
        if note:
            extra.append(f"THE MAYOR SENT YOUR LAST WORK BACK (grade {self.notes[note]['grade']}). Fix this now: {self.notes[note]['note']}")
        return "\n\n".join([system] + extra) if extra else system

    def left(self):
        return self.allowance - self.requests

    def _spend(self, lite=False):
        if lite:
            if self.lite_requests >= self.lite_allowance:
                raise OutOfRequests("this run's share of today's lite AI budget is used up")
            self.lite_requests += 1
            return
        if self.requests >= self.allowance:
            raise OutOfRequests("this run's share of today's AI budget is used up")
        self.requests += 1

    def ask(self, prompt, system="", practice_answer=None, label=""):
        """Ask for a JSON answer. Returns a dict."""
        system = self.with_skills(system, label)
        lite = label in self.lite_labels and self.lite_models and self.lite_requests < self.lite_allowance
        top = label in self.top_labels and self.top_models and not self.top_failed
        if self.quota_hit and not lite:
            raise OutOfRequests("Google's free limit was reached earlier this run")
        if self.practice:
            self._spend(lite)
            self.calls += 1
            self.tokens += 1500
            tag = f"lite {self.lite_requests}/{self.lite_allowance}" if lite else f"{self.requests}/{self.allowance}"
            print(f"  AI request {tag} (practice{', top model' if top else ''}) {label}", flush=True)
            return practice_answer
        models = self.lite_models if lite else (self.top_models + self.models if top else self.models)

        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}

        last_error = "no models configured"
        for model in models:
            for attempt in range(3):
                wait = self.gap - (time.time() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._spend(lite)
                self._last = time.time()
                tag = f"lite {self.lite_requests}/{self.lite_allowance}" if lite else f"{self.requests}/{self.allowance}"
                print(f"  AI request {tag} {label} ({model})", flush=True)
                try:
                    r = requests.post(API.format(model=model), json=body, timeout=90,
                                      headers={"x-goog-api-key": self.key, "Content-Type": "application/json"})
                except requests.RequestException as e:
                    last_error = f"network problem: {e}"
                    continue
                if model in self.top_models and r.status_code != 200:
                    self.top_failed = True
                    last_error = f"{model}: top model not available on the free tier ({r.status_code})"
                    print(f"  {last_error}; using the normal model", flush=True)
                    break
                if r.status_code == 429:
                    last_error = f"{model}: Google's free limit reached"
                    if "PerMinute" in r.text and attempt == 0:
                        time.sleep(60)
                        continue
                    break  # daily limit for this model: try the next model
                if r.status_code >= 500 or r.status_code == 404:
                    # Google was busy (or the model name is gone): that request didn't count, so give it back to the budget
                    if lite:
                        self.lite_requests -= 1
                    else:
                        self.requests -= 1
                    last_error = f"{model}: Google server error {r.status_code}"
                    if r.status_code == 404:
                        break
                    time.sleep(20 * (attempt + 1))
                    continue
                if r.status_code != 200:
                    last_error = f"{model}: {r.status_code} {r.text[:200]}"
                    break
                data = r.json()
                self.tokens += data.get("usageMetadata", {}).get("totalTokenCount", 0)
                try:
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    answer = parse_json(text)
                    if not isinstance(answer, dict):
                        raise ValueError("answer was not a JSON object")
                    self.calls += 1
                    return answer
                except (KeyError, IndexError, ValueError) as e:
                    last_error = f"{model}: unreadable answer ({e})"
                    continue
        if "free limit" in last_error and not lite:
            self.quota_hit = True
            raise OutOfRequests(last_error)
        raise RuntimeError(last_error)


def ask_grounded(brain, prompt, system="", label=""):
    """One request with Google Search grounding (free on Gemini 2.5 Flash, if available).
    Returns (answer_dict, [(source_url, source_site)], []) or (None, [], []) if search isn't available."""
    if brain.practice:
        brain._spend()
        print(f"  AI request {brain.requests}/{brain.allowance} (practice, search) {label}", flush=True)
        return None, [], []
    if brain.quota_hit:
        raise OutOfRequests("Google's free limit was reached earlier this run")
    wait = brain.gap - (time.time() - brain._last)
    if wait > 0:
        time.sleep(wait)
    brain._spend()
    brain._last = time.time()
    print(f"  AI request {brain.requests}/{brain.allowance} {label} (gemini-2.5-flash + Google Search)", flush=True)
    system = brain.with_skills(system, label)
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        r = requests.post(API.format(model="gemini-2.5-flash"), json=body, timeout=120,
                          headers={"x-goog-api-key": brain.key, "Content-Type": "application/json"})
    except requests.RequestException:
        return None, [], []
    if r.status_code != 200:
        print(f"  search not available ({r.status_code})", flush=True)
        return None, [], []
    data = r.json()
    brain.tokens += data.get("usageMetadata", {}).get("totalTokenCount", 0)
    cand = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
    pairs = [(c["web"].get("uri", ""), c["web"].get("title", "")) for c in chunks if isinstance(c.get("web"), dict) and c["web"].get("uri")]
    try:
        ans = parse_json(text)
        if isinstance(ans, dict) and pairs:
            brain.calls += 1
            return ans, pairs, []
    except ValueError:
        pass
    return None, [], []


def parse_json(text):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    return json.loads(text)


def run_allowance(budget_state, today, afternoon, daily, morning_share, per_run_cap):
    """How many requests this run may send. budget_state = {"date": ..., "used": ...}."""
    used = budget_state.get("used", 0) if budget_state.get("date") == today else 0
    if afternoon:
        allowed = daily - used
    else:
        allowed = int(daily * morning_share) - used
    return max(0, min(allowed, per_run_cap)), used
