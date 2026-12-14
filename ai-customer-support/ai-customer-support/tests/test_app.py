import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        os.environ["SUPPORT_DB"] = self.tmp.name
        from app import create_app
        self.client = create_app().test_client()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def chat(self, message, sid="s1", **extra):
        return self.client.post("/api/chat", json={"message": message, "session_id": sid, **extra})

    def test_pages_render(self):
        for url in ("/", "/tickets", "/dashboard"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_chat_validation(self):
        self.assertEqual(self.chat("").status_code, 400)
        self.assertEqual(self.chat("x" * 1001).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", json={"message": "hi"}).status_code, 400)

    def test_chat_answers_without_ticket(self):
        data = self.chat("How do I reset my password?").get_json()
        self.assertFalse(data["escalated"])
        self.assertEqual(self.client.get("/api/tickets").get_json(), [])

    def test_escalation_creates_single_ticket_per_session(self):
        first = self.chat("My account was hacked, urgent!", name="Ann", email="ann@example.com").get_json()
        self.assertTrue(first["escalated"])
        second = self.chat("Please hurry, I need a human agent").get_json()
        self.assertEqual(first["ticket_id"], second["ticket_id"])
        tickets = self.client.get("/api/tickets").get_json()
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["priority"], "critical")
        self.assertEqual(tickets[0]["email"], "ann@example.com")
        self.assertEqual(self.client.get(f"/tickets/{tickets[0]['id']}").status_code, 200)

    def test_ticket_update_and_stats(self):
        created = self.client.post("/api/tickets", json={
            "subject": "Late parcel", "description": "My package is late and I am frustrated."
        })
        self.assertEqual(created.status_code, 201)
        tid = created.get_json()["id"]

        bad = self.client.patch(f"/api/tickets/{tid}", json={"status": "nonsense"})
        self.assertEqual(bad.status_code, 400)
        ok = self.client.patch(f"/api/tickets/{tid}", json={"status": "resolved", "agent_response": "Sent."})
        self.assertEqual(ok.get_json()["status"], "resolved")
        self.assertEqual(self.client.patch("/api/tickets/9999", json={"status": "open"}).status_code, 404)

        stats = self.client.get("/api/stats").get_json()
        self.assertEqual(stats["total_tickets"], 1)
        self.assertEqual(stats["by_status"], {"resolved": 1})

    def test_html_is_escaped(self):
        self.client.post("/api/tickets", json={"subject": "<script>alert(1)</script>", "description": "x"})
        html = self.client.get("/tickets").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)


if __name__ == "__main__":
    unittest.main()
