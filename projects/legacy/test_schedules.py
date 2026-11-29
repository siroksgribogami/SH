import json
from datetime import datetime, timedelta
import re
import heapq
import copy
from pathlib import Path

# Import functions from utils.py
from core.utils import generate_schedule, extract_weight

# Test Data
test_tournament = {
    "categories": {
        "U12 М 30-35 кг": {"matches": [{"id": "m1", "wrestler1": "A1", "wrestler2": "A2", "round": 1}, {"id": "m2", "wrestler1": "A3", "wrestler2": "A4", "round": 1}, {"id": "m3", "wrestler1": "A1", "wrestler2": "A3", "round": 2}, {"id": "m4", "wrestler1": "A2", "wrestler2": "A4", "round": 2}]},
        "U12 М 35-40 кг": {"matches": [{"id": "m5", "wrestler1": "B1", "wrestler2": "B2", "round": 1}, {"id": "m6", "wrestler1": "B3", "wrestler2": "B4", "round": 1}, {"id": "m7", "wrestler1": "B1", "wrestler2": "B3", "round": 2}]},
        "U12 М 40-45 кг": {"matches": [{"id": "m8", "wrestler1": "C1", "wrestler2": "C2", "round": 1}, {"id": "m9", "wrestler1": "C3", "wrestler2": "C4", "round": 1}]}
    },
    "participants": [
        {"name": "A1", "club": "ClubA"}, {"name": "A2", "club": "ClubA"}, {"name": "A3", "club": "ClubA"}, {"name": "A4", "club": "ClubA"},
        {"name": "B1", "club": "ClubB"}, {"name": "B2", "club": "ClubB"}, {"name": "B3", "club": "ClubB"}, {"name": "B4", "club": "ClubB"},
        {"name": "C1", "club": "ClubC"}, {"name": "C2", "club": "ClubC"}, {"name": "C3", "club": "ClubC"}, {"name": "C4", "club": "ClubC"},
    ]
}

# Add participants from the archived tournament example.
sample = Path(__file__).resolve().parents[2] / "samples" / "tournaments" / "tournament-2026-03-04.json"
with sample.open(encoding="utf-8") as f:
    qqq_data = json.load(f)
if "participants" in qqq_data:
    test_tournament["participants"].extend(qqq_data["participants"])

strategies = ['sequential', 'interleave', 'balanced_rounds', 'priority_queue']
for strategy_name in strategies:
    print(f"--- Strategy: {strategy_name} ---")
    
    # Make a deep copy to avoid modifying the original test_tournament data
    temp_tournament_data = copy.deepcopy(test_tournament)
    
    schedule = generate_schedule(temp_tournament_data, n_mats=2, strategy=strategy_name)
    print(json.dumps(schedule, indent=2, ensure_ascii=False))
    print("\n")
