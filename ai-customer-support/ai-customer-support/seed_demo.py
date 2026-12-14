"""Populate the database with a few demo tickets:  python seed_demo.py"""
import database as db
from ai_engine import SupportBot

DEMO = [
    ("Asha Rao", "asha@example.com", "Charged twice for order",
     "I was charged twice for my order and this is unacceptable. Please fix it urgently!"),
    ("Liam Chen", "liam@example.com", "Cannot log in",
     "I can't log in to my account after changing my phone."),
    ("Priya Nair", "priya@example.com", "Parcel is late",
     "My package is late and the tracking has not updated for a week."),
    ("Omar Khan", "omar@example.com", "Unauthorized transaction",
     "There is an unauthorized transaction on my card, I think my account was hacked."),
    ("Sara Lee", "sara@example.com", "Great service",
     "Just wanted to say thanks, the support was great and my issue is resolved."),
]


def main():
    db.init_db()
    bot = SupportBot()
    for name, email, subject, description in DEMO:
        a = bot.analyze(f"{subject}. {description}")
        tid = db.create_ticket(subject, description, a["intent"], a["sentiment"]["label"],
                               a["priority"], customer_name=name, email=email)
        print(f"Created ticket #{tid}: {subject} [{a['priority']}]")


if __name__ == "__main__":
    main()
