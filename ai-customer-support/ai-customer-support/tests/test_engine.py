import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai_engine import SupportBot, analyze_sentiment, detect_intent  # noqa: E402


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bot = SupportBot()

    def test_intents(self):
        self.assertEqual(detect_intent("Hello there"), "greeting")
        self.assertEqual(detect_intent("I want a refund"), "refund")
        self.assertEqual(detect_intent("where is my package"), "shipping")
        self.assertEqual(detect_intent("please cancel my subscription"), "cancellation")
        self.assertEqual(detect_intent("I need to talk to a human"), "human")
        self.assertEqual(detect_intent("purple elephants dance"), "unknown")

    def test_sentiment(self):
        self.assertEqual(analyze_sentiment("This is terrible and unacceptable")["label"], "negative")
        self.assertEqual(analyze_sentiment("Great service, I love it")["label"], "positive")
        self.assertLess(analyze_sentiment("not good")["score"], 0)
        self.assertEqual(analyze_sentiment("What are your opening hours")["label"], "neutral")

    def test_faq_answers(self):
        r = self.bot.respond("How do I reset my password?")
        self.assertEqual(r["intent"], "account")
        self.assertIn("Forgot password", r["reply"])
        self.assertFalse(r["escalate"])

        r = self.bot.respond("How can I track my order?")
        self.assertEqual(r["intent"], "shipping")
        self.assertFalse(r["escalate"])

    def test_escalation(self):
        self.assertTrue(self.bot.respond("I want to speak to a human agent")["escalate"])
        r = self.bot.respond("My account was hacked and there is an unauthorized charge")
        self.assertEqual(r["priority"], "critical")
        self.assertTrue(r["escalate"])
        r = self.bot.respond("I was charged twice and this is unacceptable!!")
        self.assertIn(r["priority"], ("high", "critical"))
        self.assertTrue(r["escalate"])

    def test_fallback_then_escalate(self):
        first = self.bot.respond("purple elephants dance")
        self.assertFalse(first["escalate"])
        second = self.bot.respond("purple elephants dance", previous_fallbacks=1)
        self.assertTrue(second["escalate"])

    def test_smalltalk_not_escalated(self):
        for msg in ("hi", "thanks a lot", "bye"):
            self.assertFalse(self.bot.respond(msg)["escalate"], msg)


if __name__ == "__main__":
    unittest.main()
