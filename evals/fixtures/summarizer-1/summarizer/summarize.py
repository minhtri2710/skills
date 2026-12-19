"""Posts a summary of each new support ticket to the on-call channel."""
from pathlib import Path

from llm_client import complete  # internal wrapper
from tickets import fetch_new_tickets, post_to_channel

SYSTEM = (Path(__file__).parent / "prompts" / "system.txt").read_text()


def summarize(ticket: dict) -> str:
    user = "Ticket #%s from %s\nSubject: %s\n\n%s" % (ticket["id"], ticket["customer"], ticket["subject"], ticket["body"])
    return complete(system=SYSTEM, user=user, max_tokens=1200)


def main() -> None:
    for t in fetch_new_tickets():
        post_to_channel("#support-oncall", summarize(t))


if __name__ == "__main__":
    main()
