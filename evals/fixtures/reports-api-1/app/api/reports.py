from flask import Blueprint, jsonify, request

from app.db import session
from app.models import Account, Invoice, Region

bp = Blueprint("reports", __name__)


@bp.get("/api/reports/summary")
def summary():
    org_id = request.args.get("org", type=int)
    accounts = session.query(Account).filter(Account.org_id == org_id).all()
    out = {"accounts": len(accounts), "revenue_cents": 0, "by_region": {}}
    for acct in accounts:
        invoices = session.query(Invoice).filter(Invoice.account_id == acct.id, Invoice.status == "paid").all()
        total = sum(i.amount_cents for i in invoices)
        out["revenue_cents"] += total
        region = session.query(Region).get(acct.region_id)
        out["by_region"].setdefault(region.name, 0)
        out["by_region"][region.name] += total
    return jsonify(out)
