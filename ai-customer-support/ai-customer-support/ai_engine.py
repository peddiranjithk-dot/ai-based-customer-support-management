"""Lightweight, dependency-free NLP engine for the support bot.

It provides:
  * FAQ retrieval   - TF-IDF + cosine similarity over the knowledge base
  * Intent detection - keyword / phrase scoring
  * Sentiment       - small lexicon with negation and intensifier handling
  * Priority        - rule-based urgency scoring
  * Escalation      - decides when a human agent (ticket) is needed
"""
import json
import math
import re
from collections import Counter
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "faqs.json"

FAQ_THRESHOLD = 0.30  # minimum cosine similarity to trust an FAQ answer

STOPWORDS = set(
    """a an the is are was were be been am i me my we our you your it its to of in on at
    for with and or but if then so do does did can could would should will just please
    about this that these those there here as by from up out how what when where why
    which who""".split()
)


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def stem(word):
    """Very small suffix stripper; only needs to be *consistent*, not linguistic."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix) and not word.endswith("ss"):
            word = word[: -len(suffix)]
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    if len(word) > 2 and word[-1] == word[-2]:
        word = word[:-1]
    return word


def tokenize(text):
    words = re.findall(r"[a-z0-9']+", text.lower())
    return [stem(w) for w in words if w not in STOPWORDS]


# --------------------------------------------------------------------------- #
# FAQ retrieval (TF-IDF cosine similarity)
# --------------------------------------------------------------------------- #
class FAQRetriever:
    def __init__(self, faqs):
        self.faqs = faqs
        docs = []
        for faq in faqs:
            text = " ".join([faq["question"]] * 2 + faq.get("keywords", []))
            docs.append(Counter(tokenize(text)))

        n = len(docs)
        df = Counter()
        for d in docs:
            df.update(d.keys())
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.unknown_idf = math.log(1 + n) + 1
        self.vectors = [self._vectorize(d) for d in docs]

    def _vectorize(self, counts, is_query=False):
        vec = {}
        for term, count in counts.items():
            idf = self.idf.get(term)
            if idf is None:
                if not is_query:
                    continue
                idf = self.unknown_idf  # unknown query words dilute the match
            vec[term] = (1 + math.log(count)) * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def search(self, query):
        """Return (score, faq) for the best match, or (0.0, None)."""
        q = self._vectorize(Counter(tokenize(query)), is_query=True)
        best_score, best_faq = 0.0, None
        for faq, vec in zip(self.faqs, self.vectors):
            score = sum(weight * vec.get(term, 0.0) for term, weight in q.items())
            if score > best_score:
                best_score, best_faq = score, faq
        return best_score, best_faq


# --------------------------------------------------------------------------- #
# Intent detection
# --------------------------------------------------------------------------- #
# (intent, keywords, allow_suffix). Order matters: earlier = more specific on ties.
DOMAIN_INTENTS = [
    ("cancellation", ["cancel", "unsubscribe", "terminate", "close my account", "delete my account"], True),
    ("refund", ["refund", "money back", "reimburse", "return", "paid"], True),
    ("shipping", ["ship", "shipping", "delivery", "deliver", "track", "tracking", "package",
                  "parcel", "courier", "arrive", "order status", "where is my order"], True),
    ("billing", ["bill", "billing", "invoice", "charge", "payment", "pay", "price",
                 "subscription", "receipt", "card", "overcharged"], True),
    ("account", ["account", "password", "login", "log in", "sign in", "sign up", "register",
                 "username", "profile", "2fa", "two-factor", "verification", "verify", "locked out"], True),
    ("technical", ["error", "bug", "crash", "not working", "doesn't work", "won't load", "slow",
                   "app", "website", "install", "update", "broken", "freeze", "glitch", "outage"], True),
    ("product", ["feature", "product", "size", "color", "stock", "available", "availability",
                 "warranty", "specification", "compatible"], True),
]
SMALLTALK_INTENTS = [
    ("thanks", ["thanks", "thank you", "thx", "appreciate"]),
    ("goodbye", ["bye", "goodbye", "see you", "that's all", "that is all"]),
    ("greeting", ["hello", "hi", "hey", "good morning", "good afternoon", "good evening", "greetings"]),
]
HUMAN_KEYWORDS = ["human", "agent", "representative", "real person", "speak to someone",
                  "talk to someone", "supervisor", "manager"]


def _compile(keywords, allow_suffix):
    suffix = r"(?:s|es|ed|ing)?" if allow_suffix else ""
    return [re.compile(r"\b" + re.escape(k) + suffix + r"\b") for k in keywords]


_DOMAIN_PATTERNS = [(name, _compile(kws, suf)) for name, kws, suf in DOMAIN_INTENTS]
_SMALLTALK_PATTERNS = [(name, _compile(kws, False)) for name, kws in SMALLTALK_INTENTS]
_HUMAN_PATTERNS = _compile(HUMAN_KEYWORDS, False)


def detect_intent(text):
    """Return the best intent name, or 'unknown'."""
    t = text.lower()
    if any(p.search(t) for p in _HUMAN_PATTERNS):
        return "human"

    best, best_score = "unknown", 0
    for name, patterns in _DOMAIN_PATTERNS:
        score = sum(1 for p in patterns if p.search(t))
        if score > best_score:
            best, best_score = name, score
    if best_score:
        return best

    for name, patterns in _SMALLTALK_PATTERNS:
        if any(p.search(t) for p in patterns):
            return name
    return "unknown"


# --------------------------------------------------------------------------- #
# Sentiment analysis
# --------------------------------------------------------------------------- #
POSITIVE = {
    "good": 1, "great": 2, "excellent": 2, "amazing": 2, "awesome": 2, "love": 2,
    "thanks": 1, "thank": 1, "happy": 2, "perfect": 2, "helpful": 1, "fast": 1,
    "easy": 1, "nice": 1, "wonderful": 2, "pleased": 1, "satisfied": 1, "resolved": 1,
}
NEGATIVE = {
    "bad": -1, "terrible": -2, "awful": -2, "horrible": -2, "worst": -3, "angry": -2,
    "furious": -3, "upset": -2, "annoyed": -2, "annoying": -2, "disappointed": -2,
    "disappointing": -2, "frustrated": -2, "frustrating": -2, "useless": -2,
    "broken": -2, "slow": -1, "late": -1, "damaged": -2, "wrong": -1, "missing": -1,
    "failed": -2, "fail": -2, "error": -1, "problem": -1, "issue": -1, "scam": -3,
    "fraud": -3, "unacceptable": -3, "ridiculous": -2, "hate": -2, "stuck": -1,
    "rude": -2, "waste": -2, "never": -1,
}
NEGATIONS = {"not", "no", "isn't", "don't", "doesn't", "didn't", "wasn't", "won't",
             "can't", "cannot", "couldn't", "never"}
INTENSIFIERS = {"very", "really", "extremely", "so", "totally", "absolutely", "completely"}


def analyze_sentiment(text):
    """Return {'score': -1..1, 'label': 'positive'|'neutral'|'negative'}."""
    words = re.findall(r"[a-z']+", text.lower())
    total = 0.0
    for i, w in enumerate(words):
        weight = POSITIVE.get(w) or NEGATIVE.get(w)
        if not weight:
            continue
        window = words[max(0, i - 2): i]
        if w != "never" and any(x in NEGATIONS for x in window):
            weight = -weight * 0.75
        if i > 0 and words[i - 1] in INTENSIFIERS:
            weight *= 1.5
        total += weight

    if total < 0:
        if text.count("!") >= 2:
            total -= 0.5
        shouting = [w for w in re.findall(r"[A-Za-z']+", text) if len(w) > 2 and w.isupper()]
        if len(shouting) >= 3:
            total -= 1

    score = round(math.tanh(total / 2.5), 2)
    label = "positive" if score >= 0.4 else "negative" if score <= -0.4 else "neutral"
    return {"score": score, "label": label}


# --------------------------------------------------------------------------- #
# Priority
# --------------------------------------------------------------------------- #
CRITICAL_TERMS = ["fraud", "hacked", "unauthorized", "unauthorised", "stolen",
                  "security breach", "data breach", "identity theft", "account compromised"]
HIGH_TERMS = ["urgent", "asap", "immediately", "emergency", "charged twice", "double charged",
              "overcharged", "locked out", "cannot access", "can't access", "can't log in",
              "cant login", "is down", "are down", "outage", "lost money", "lawyer",
              "legal action", "chargeback"]
_CRITICAL = [re.compile(r"\b" + re.escape(t) + r"\b") for t in CRITICAL_TERMS]
_HIGH = [re.compile(r"\b" + re.escape(t) + r"\b") for t in HIGH_TERMS]
PRIORITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def assess_priority(text, intent, sentiment):
    t = text.lower()
    level = "low"
    if intent in ("billing", "refund"):
        level = "medium"
    if sentiment["label"] == "negative":
        level = max(level, "medium", key=PRIORITY_ORDER.get)
    if sentiment["score"] <= -0.6 or any(p.search(t) for p in _HIGH):
        level = "high"
    if any(p.search(t) for p in _CRITICAL):
        level = "critical"
    return level


# --------------------------------------------------------------------------- #
# The bot
# --------------------------------------------------------------------------- #
SMALLTALK_REPLIES = {
    "greeting": "Hello! I'm the virtual support assistant. How can I help you today?",
    "thanks": "You're welcome! Is there anything else I can help you with?",
    "goodbye": "Thanks for chatting with us. Have a great day!",
    "human": "Of course - I'm passing your conversation to a human agent.",
}
FALLBACK_REPLY = (
    "I'm not sure I understood that. Could you rephrase it? You can ask about orders, "
    "refunds, billing, your account or technical problems."
)
NO_ANSWER_REPLY = (
    "I couldn't find a reliable answer to that in my knowledge base, so I'm "
    "passing it to a human specialist."
)


class SupportBot:
    def __init__(self, faq_file=DATA_FILE):
        with open(faq_file, encoding="utf-8") as fh:
            self.faqs = json.load(fh)
        self.retriever = FAQRetriever(self.faqs)

    def analyze(self, text):
        """Intent, sentiment and priority for any text (used for manual tickets)."""
        sentiment = analyze_sentiment(text)
        intent = detect_intent(text)
        if intent in SMALLTALK_REPLIES:
            intent = "unknown"
        priority = assess_priority(text, intent, sentiment)
        return {"intent": intent, "sentiment": sentiment, "priority": priority}

    def respond(self, message, previous_fallbacks=0):
        sentiment = analyze_sentiment(message)
        intent = detect_intent(message)
        priority = assess_priority(message, intent, sentiment)
        confidence = 1.0
        escalate = False

        if intent in SMALLTALK_REPLIES:
            reply = SMALLTALK_REPLIES[intent]
            escalate = intent == "human"
            if escalate:
                priority = max(priority, "medium", key=PRIORITY_ORDER.get)
        else:
            score, faq = self.retriever.search(message)
            confidence = round(score, 2)
            if faq and score >= FAQ_THRESHOLD:
                intent = faq["category"]
                reply = faq["answer"]
                if sentiment["label"] == "negative":
                    reply = "I'm sorry for the trouble. " + reply
            elif intent != "unknown":
                reply = NO_ANSWER_REPLY
                escalate = True
            elif previous_fallbacks >= 1:
                reply = NO_ANSWER_REPLY
                escalate = True
            else:
                reply = FALLBACK_REPLY

        if priority in ("high", "critical"):
            escalate = True

        return {
            "reply": reply,
            "intent": intent,
            "sentiment": sentiment,
            "priority": priority,
            "confidence": confidence,
            "escalate": escalate,
        }
