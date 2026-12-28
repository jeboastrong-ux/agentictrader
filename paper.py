from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from spy_agent.store import connect, event
from spy_agent.risk import snapshot, validate_entry
from spy_agent.notify import send


def _notify(subject, body):
    # In-app audit events are authoritative; email is an optional secondary alert.
    send(subject, body)


def open_paper_trade(cfg, side, premium, quantity=1, contract="DEMO-SPY-0DTE"):
    now = datetime.now(timezone.utc)
    side = str(side).upper()
    if side not in cfg["options"]["allowed_sides"]:
        return False, "Only long CALL or PUT paper positions are allowed"
    if not contract or "0DTE" not in contract.upper():
        return False, "Contract label must identify a 0DTE contract"

    snap = snapshot(now, cfg)
    estimated_fill = float(premium) + float(cfg["execution"]["simulated_slippage_per_contract"])
    ok, reason = validate_entry(now, cfg, estimated_fill, quantity, snap["daily_pnl"], snap["buying_power"])
    if not ok:
        event(now.isoformat(), "ENTRY_REJECTED", "BLOCKED", reason)
        return False, reason
    if snap["open_positions"] >= cfg["risk"]["max_open_positions"]:
        return False, "Maximum open positions reached"
    if snap["trades"] >= cfg["risk"]["max_trades_per_day"]:
        return False, "Maximum daily trades reached"
    if snap["consecutive_losses"] >= cfg["risk"]["max_consecutive_losses"]:
        return False, "Consecutive-loss halt reached"

    slip = float(cfg["execution"]["simulated_slippage_per_contract"])
    fill = round(float(premium) + slip, 2)
    stop = round(fill * (1 - cfg["risk"]["stop_loss_pct"]), 2)
    target = round(fill * (1 + cfg["risk"]["profit_target_pct"]), 2)
    local_day = now.astimezone(ZoneInfo(cfg["timezone"])).date().isoformat()
    con = connect()
    con.execute(
        """INSERT INTO trades(trade_date,side,contract,quantity,entry,mark,stop,target,status,opened_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (local_day, side, contract, int(quantity), fill, fill, stop, target, "OPEN", now.isoformat()),
    )
    trade_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.commit()
    con.close()
    detail = f"trade={trade_id} {side} {contract} qty={quantity} fill={fill:.2f} stop={stop:.2f} target={target:.2f}"
    event(now.isoformat(), "PAPER_ENTRY", "FILLED_SIMULATED", detail)
    _notify("SPY paper trade opened", detail)
    return True, f"Simulated {side} entry at ${fill:.2f}; stop ${stop:.2f}; target ${target:.2f}; trade #{trade_id}"


def update_mark(trade_id, premium, cfg):
    now = datetime.now(timezone.utc)
    premium = float(premium)
    if premium < 0:
        return False, "Premium cannot be negative"
    con = connect()
    t = con.execute("SELECT * FROM trades WHERE id=? AND status='OPEN'", (trade_id,)).fetchone()
    if not t:
        con.close()
        return False, "Open trade not found"
    stop_hit = premium <= float(t["stop"])
    target_hit = premium >= float(t["target"])
    exit_reason = "STOP" if stop_hit else "TARGET" if target_hit else None
    if exit_reason:
        exit_price = max(0.01, premium - float(cfg["execution"]["simulated_slippage_per_contract"]))
        fees = float(cfg["execution"]["simulated_commission_per_contract"]) * int(t["quantity"]) * 2
        pnl = (exit_price - float(t["entry"])) * 100 * int(t["quantity"]) - fees
        con.execute(
            "UPDATE trades SET mark=?,status='CLOSED',realized_pnl=?,closed_at=? WHERE id=?",
            (exit_price, pnl, now.isoformat(), trade_id),
        )
    else:
        con.execute("UPDATE trades SET mark=? WHERE id=?", (premium, trade_id))
    con.commit()
    con.close()
    if exit_reason:
        detail = f"trade={trade_id} exit={exit_price:.2f} pnl={pnl:.2f} reason={exit_reason}"
        event(now.isoformat(), "PAPER_EXIT", "CLOSED_SIMULATED", detail)
        _notify("SPY paper trade closed", detail)
        return True, f"{exit_reason} triggered; simulated exit ${exit_price:.2f}; P/L ${pnl:.2f}"
    event(now.isoformat(), "PAPER_MARK", "UPDATED", f"trade={trade_id} mark={premium:.2f}")
    return True, f"Mark updated to ${premium:.2f}"


def close_trade(trade_id, premium, cfg, reason="MANUAL_PAPER_EXIT"):
    now = datetime.now(timezone.utc)
    premium = float(premium)
    if premium < 0:
        return False, "Premium cannot be negative"
    con = connect()
    t = con.execute("SELECT * FROM trades WHERE id=? AND status='OPEN'", (trade_id,)).fetchone()
    if not t:
        con.close()
        return False, "Open trade not found"
    exit_price = max(0.01, premium - float(cfg["execution"]["simulated_slippage_per_contract"]))
    fees = float(cfg["execution"]["simulated_commission_per_contract"]) * int(t["quantity"]) * 2
    pnl = (exit_price - float(t["entry"])) * 100 * int(t["quantity"]) - fees
    con.execute(
        "UPDATE trades SET mark=?,status='CLOSED',realized_pnl=?,closed_at=? WHERE id=?",
        (exit_price, pnl, now.isoformat(), trade_id),
    )
    con.commit()
    con.close()
    detail = f"trade={trade_id} reason={reason} exit={exit_price:.2f} pnl={pnl:.2f}"
    event(now.isoformat(), "PAPER_EXIT", "CLOSED_SIMULATED", detail)
    _notify("SPY paper trade closed", detail)
    return True, f"Closed simulated position at ${exit_price:.2f}; P/L ${pnl:.2f}"
