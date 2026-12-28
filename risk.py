from datetime import datetime
from zoneinfo import ZoneInfo
from spy_agent.store import connect


def snapshot(now, cfg):
    con = connect()
    day = now.astimezone(ZoneInfo(cfg["timezone"])).date().isoformat()
    closed = con.execute(
        "SELECT COUNT(*) n, COALESCE(SUM(realized_pnl),0) pnl FROM trades WHERE trade_date=? AND status='CLOSED'",
        (day,),
    ).fetchone()
    opened = con.execute("SELECT * FROM trades WHERE status='OPEN'").fetchall()
    recent = con.execute(
        "SELECT realized_pnl FROM trades WHERE trade_date=? AND status='CLOSED' ORDER BY id DESC",
        (day,),
    ).fetchall()
    all_realized = con.execute(
        "SELECT COALESCE(SUM(realized_pnl),0) pnl FROM trades WHERE status='CLOSED'"
    ).fetchone()["pnl"]
    con.close()

    unrealized = sum((float(t["mark"]) - float(t["entry"])) * 100 * int(t["quantity"]) for t in opened)
    open_cost = sum(float(t["entry"]) * 100 * int(t["quantity"]) for t in opened)
    streak = 0
    for t in recent:
        if float(t["realized_pnl"]) < 0:
            streak += 1
        else:
            break

    starting_balance = float(cfg["account_size"])
    daily_realized = float(closed["pnl"])
    daily_pnl = daily_realized + unrealized
    equity = starting_balance + float(all_realized) + unrealized
    buying_power = max(0.0, starting_balance + float(all_realized) - open_cost)
    return {
        "starting_balance": starting_balance,
        "equity": equity,
        "buying_power": buying_power,
        "open_cost": open_cost,
        "trades": int(closed["n"]) + len(opened),
        "realized": daily_realized,
        "unrealized": unrealized,
        "daily_pnl": daily_pnl,
        "open_positions": len(opened),
        "consecutive_losses": streak,
    }


def validate_entry(now, cfg, premium, quantity, current_day_pnl, buying_power=None):
    r = cfg["risk"]
    tz = ZoneInfo(cfg["timezone"])
    local = now.astimezone(tz)
    if local.strftime("%H:%M") >= r["no_new_entries_after"]:
        return False, "Entry cutoff reached"
    if quantity < 1 or int(quantity) != quantity:
        return False, "Quantity must be a positive whole number"
    if premium <= 0:
        return False, "Option premium must be positive"
    position_cost = quantity * premium * 100
    if position_cost > cfg["options"]["max_contract_cost"]:
        return False, "Position exceeds maximum contract-cost allocation"
    if buying_power is not None and position_cost > buying_power:
        return False, f"Insufficient virtual buying power (${buying_power:.2f} available)"
    planned_loss = position_cost * r["stop_loss_pct"]
    if planned_loss > r["max_planned_loss_per_trade"]:
        return False, f"Planned loss ${planned_loss:.2f} exceeds per-trade cap"
    if current_day_pnl <= -r["max_daily_loss"]:
        return False, "Daily loss limit reached"
    return True, "Risk checks passed"
