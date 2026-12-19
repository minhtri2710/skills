import requests

PSP_URL = "https://psp.example.net/v1/charges"


def charge(card, amount_cents):
    for attempt in range(3):
        try:
            r = requests.post(PSP_URL, json={"card": card, "amount": amount_cents}, timeout=10)
            r.raise_for_status()
            return type("Charge", (), {"reference": r.json()["id"]})
        except requests.Timeout:
            continue
    raise RuntimeError("payment provider unavailable")
