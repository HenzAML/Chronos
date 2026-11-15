"""Make an account an academic coordinator. For the first one: after that,
coordinators promote others on the Users screen.

The person signs up on the website first, then:
    python scripts/make_coordinator.py someone@kmutt.ac.th
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

from app import create_app
from app.extensions import db
from app.models import User


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    email = sys.argv[1].strip().lower()
    with create_app().app_context():
        user = db.session.query(User).filter_by(email=email).first()
        if user is None:
            sys.exit(f"No account with email {email}. Sign up on the website first, "
                     f"and open it once while signed in.")
        user.role = "coordinator"
        db.session.commit()
        print(f"{user.name} <{email}> is now a coordinator.")


if __name__ == "__main__":
    main()
