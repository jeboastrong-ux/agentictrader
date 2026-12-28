import argparse
from datetime import datetime, timezone
from spy_agent.config import load_config
from spy_agent.data import demo_candles, load_csv
from spy_agent.indicators import enrich, evaluate
from spy_agent.store import trades
from spy_agent.risk import snapshot

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--csv")
    args = p.parse_args()
    cfg = load_config()
    candles = load_csv(args.csv) if args.csv else demo_candles(cfg)
    signal = evaluate(enrich(candles, cfg), cfg)
    print("PAPER MODE ONLY | DEMO DATA IS SYNTHETIC" if not args.csv else "PAPER MODE ONLY | CSV DATA")
    print(signal)
    print("Trades:", trades())
    print("Risk snapshot:", snapshot(datetime.now(timezone.utc), cfg))
if __name__ == "__main__": main()
