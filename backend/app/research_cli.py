"""One-command reproducible research; start the local database/application first."""

import argparse
import json
import uuid
from datetime import timedelta

from app.config import DATA
from app.db import initialize, now
from app.market_forecasts import ingest_forecasts
from app.studies import load_demand, research_brief, run_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, choices=[14, 28, 56], default=28)
    parser.add_argument(
        "--collect",
        action="store_true",
        help="Archive public forecasts for the stored demand evaluation range",
    )
    args = parser.parse_args()
    initialize()

    def progress(amount, message):
        print(f"{amount}% {message}", flush=True)

    if args.collect:
        demand = load_demand()
        end = min(now(), demand.time.max().to_pydatetime() + timedelta(minutes=30))
        result = ingest_forecasts(str(uuid.uuid4()), end - timedelta(days=args.days + 8), end, progress)
        print(json.dumps(result, indent=2))
        if result["failures"]:
            raise SystemExit(
                "Public forecast archive is partial. Inspect source events and retry before claiming benchmark coverage."
            )
    report = run_study(args.days, progress)
    destination = DATA / "models" / f"study-{report['id']}.md"
    destination.write_text(research_brief(report), encoding="utf-8")
    print(
        json.dumps(
            {"study_id": report["id"], "summary": report["aggregate"], "brief": str(destination)}, indent=2
        )
    )


if __name__ == "__main__":
    main()
