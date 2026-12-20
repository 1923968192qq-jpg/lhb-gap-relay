# -*- coding: utf-8 -*-
"""Configuration loading with clean defaults (no local secrets required)."""

import copy
import json
import os
from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "strategy_name": "lhb-gap-relay (no-weekly-trend, public-data edition)",
    "max_positions": 2,
    "max_new_per_day": 1,
    "position_weight": 0.5,
    "sort_mode": "call_turnover_desc",
    "exclude_yizi_tzi": False,
    "filters": {
        "mainboard_only": True,
        "allowed_boards": [1, 2],
        "min_lhb_net_wan": 0.0,
        "min_mv_yi": 30.0,
        "max_mv_yi": 100.0,
        "new_high_window": 250,
        "min_open_gap_pct": 4.0,
        "min_call_turnover_pct": 1.0,
        "min_call_amt_wan": 3000.0,
    },
    "sell_checkpoints": [
        "11:00",
        "11:29",
        "13:00",
        "13:30",
        "14:00",
        "14:30",
        "14:45",
        "14:55",
    ],
    "buy_limit_buffer_pct": 1.8,
    "notification": {
        "bark_enabled": False,
        "bark_url": "",
        "bark_group": "lhb-gap-relay",
    },
}


def load_config(path: str = "config.json") -> Dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            for k, v in loaded.items():
                if k in ("filters", "notification") and isinstance(v, dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
    return cfg
