#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
<input>/<id>.in and writes {"ranked": [...]} to <output>/<id>.out.
Only Python 3.13 standard library, fully deterministic, no network,
no randomness, no wall-clock use.

How it forecasts
----------------
A game breaks out when its visits plus its visits over the 30 days after
the snapshot reach 100,000, so an eligible game (under 25,000 visits)
needs roughly 75,000+ more visits. The forecaster estimates each eligible
game's 30-day forward visits from its daily history:

* Spike removal. A one-day spike (a single day many times the recent
  level, fading within days) is not growth. Any day jumping to more than
  4x the median of the previous five cleaned days is replaced by that
  median, so a spike can never ratchet the estimated level up.
* Level and trend. The current level is the median of the last three
  cleaned days; the growth rate is the log-linear slope of the last ten
  cleaned days (floored, so a fading game is treated as flat).
* Projection. Daily visits keep growing at that rate for up to 16 days
  (capped at 8x the current level), then hold flat, for 30 days.
* Staying power. The projection is scaled by a quality factor from the
  favorites share and the average session length, both noisy signals
  that a growing game keeps its players.
* Breakout probability. A logistic curve on log(projected / needed)
  turns the projection into a probability; games are ranked by it.

How many to pick, and when to pick none
----------------------------------------
The week kind is not in the snapshot, but it shows in the data: the
median game in a viral week keeps drifting up, in a quiet week it drifts
down, and in a week where nothing broke out it drifts down further. The
median ratio of each game's recent week to its earlier week (on cleaned
series) estimates the kind, and the number of picks follows it: 2 in a
quiet week, 5 in a normal week, 10 in a viral week. A quiet week only
has 2-4 breakouts, so a third pick is usually a miss that dilutes the
score (it grows the denominator without adding to the numerator). Emitting more picks
than there are breakouts dilutes the score, so marginal picks below a
probability of 0.5 are dropped. In a week that looks like nothing will
break out, the answer is the empty list -- unless one game looks very
strong, in which case it is picked alone.

New launches are a lottery: a game one or two days old with a strong
first day sometimes explodes and sometimes stalls. The leftover slots in
a normal or viral week go to the strongest such launches, best first.
"""
import json
import math
import os
import statistics
import sys

# Tuned on the 12 public practice snapshots (see README).
SPIKE_JUMP = 4.0       # a day > this x the recent median is a spike
SLOPE_WINDOW = 10      # days of cleaned history for the growth slope
MIN_SLOPE = -0.02      # fading games are treated as nearly flat
FAV_WEIGHT = 0.15      # quality: favorites share
SESS_WEIGHT = 0.5      # quality: average session length
GROW_DAYS = 16         # days the trend keeps compounding in the projection
LEVEL_CAP = 8.0        # projected daily visits never exceed this x level
SIGMA = 0.6            # logistic width on log(projected / needed)
PICK_PROB = 0.5        # minimum probability to emit a pick
EMPTY_PROB = 0.85      # a lone pick in a no-breakout-looking week needs this
DRIFT_NONE = 0.92      # median platform drift below this: nothing breaks out
DRIFT_QUIET = 1.00     # below this: quiet week
DRIFT_VIRAL = 1.15     # above this: viral week
PICKS_QUIET = 2
PICKS_NORMAL = 5
PICKS_VIRAL = 10
LOTTERY_FIRST_DAY = 500  # a 1-2 day old launch needs this first day to be a ticket
TARGET_VISITS = 100000
ELIGIBLE_VISITS = 25000
FORWARD_DAYS = 30


def clean_series(daily):
    """Remove one-day spikes: a day far above its recent level is replaced
    by that level, so the spike neither inflates the level nor the slope."""
    cleaned = []
    for i, value in enumerate(daily):
        prev = [v for v in cleaned[max(0, i - 5):i] if v > 0]
        if prev:
            level = statistics.median(prev)
            if level > 0 and value > SPIKE_JUMP * level:
                value = level
        cleaned.append(value)
    return cleaned


def log_slope(values):
    """Log-linear slope per day over the given positive values."""
    if len(values) < 3:
        return 0.0
    logs = [math.log(v) for v in values]
    n = len(logs)
    mean_x = (n - 1) / 2.0
    mean_y = sum(logs) / n
    denom = sum((x - mean_x) ** 2 for x in range(n))
    if denom == 0:
        return 0.0
    return sum((x - mean_x) * (y - mean_y)
               for x, y in zip(range(n), logs)) / denom


def project_forward(level, slope, quality):
    """Projected visits over the next 30 days: grow at `slope` for up to
    GROW_DAYS days (capped at LEVEL_CAP x level), then hold flat."""
    total = 0.0
    for day in range(1, FORWARD_DAYS + 1):
        mult = math.exp(slope * min(day, GROW_DAYS))
        if mult > LEVEL_CAP:
            mult = LEVEL_CAP
        total += level * mult
    return total * quality


def breakout_probability(game):
    """Estimated probability this eligible game breaks out, or None when
    it has no usable history. Returns (probability, days_since_release,
    first_day_visits) for the new-launch lottery."""
    daily = game.get("daily_visits") or []
    cleaned = clean_series(daily)
    nonzero = [v for v in cleaned if v > 0]
    if not nonzero:
        return None
    level = statistics.median(cleaned[-3:])
    if level <= 0:
        # A game with a single day of history has a zero median: its
        # level is that one day, not zero (else it could never be scored).
        level = nonzero[-1]
        if level <= 0:
            return None
    recent = [v for v in cleaned[-SLOPE_WINDOW:] if v > 0]
    # A slope fitted to only a few days of history is mostly noise:
    # shrink it toward flat in proportion to how much history backs it,
    # so a 3-4 day launch is not projected as if its early burst lasts.
    slope = max(log_slope(recent), MIN_SLOPE) * (min(1.0, len(recent) / 7.0) ** 0.5)
    visits = game.get("visits", 0)
    favorites = game.get("favorites", 0)
    fav_share = favorites / visits if visits > 0 else 0.0
    session = game.get("avg_session_min", 0) or 0
    quality = (1.0 + FAV_WEIGHT * (fav_share - 0.05) * 10.0) * \
              (1.0 + SESS_WEIGHT * (session - 13.0) / 20.0)
    quality = max(0.5, min(1.6, quality))
    forward = project_forward(level, slope, quality)
    need = TARGET_VISITS - visits
    if need <= 0:
        return None
    log_ratio = math.log(max(forward, 1.0) / need)
    prob = 1.0 / (1.0 + math.exp(-log_ratio / SIGMA))
    return (prob, game.get("days_since_release", 0), nonzero[0])


def platform_drift(games):
    """Median across games of (recent week / earlier week) on cleaned
    series: the week kind shows up here before it shows up anywhere."""
    drifts = []
    for game in games:
        cleaned = clean_series(game.get("daily_visits") or [])
        if len(cleaned) < 7:
            continue
        early = sum(cleaned[:7]) / 7.0
        late = sum(cleaned[-7:]) / 7.0
        if early > 0:
            drifts.append(late / early)
    return statistics.median(drifts) if drifts else 1.0


def forecast(snapshot):
    """Rank the eligible games likeliest to break out, likeliest first."""
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    if drift < DRIFT_NONE:
        pick_count = 0
    elif drift < DRIFT_QUIET:
        pick_count = PICKS_QUIET
    elif drift < DRIFT_VIRAL:
        pick_count = PICKS_NORMAL
    else:
        pick_count = PICKS_VIRAL

    scored = []
    for game in games:
        visits = game.get("visits", 0)
        if visits >= ELIGIBLE_VISITS:
            continue
        est = breakout_probability(game)
        if est is None:
            continue
        prob, age, first_day = est
        scored.append((prob, str(game.get("id")), age, first_day))
    # Highest probability first; id breaks ties so the order is stable.
    scored.sort(key=lambda item: (-item[0], item[1]))

    if pick_count == 0:
        # A week where nothing looks like breaking out: stay silent,
        # unless a single game looks overwhelmingly strong.
        if scored and scored[0][0] >= EMPTY_PROB:
            return [scored[0][1]]
        return []

    picks = []
    for prob, gid, age, first_day in scored:
        if len(picks) >= pick_count:
            break
        if prob < PICK_PROB:
            break
        picks.append(gid)
    if len(picks) < pick_count:
        # Leftover slots go to the new-launch lottery: 1-2 day old games
        # with a strong first day, best first day first.
        taken = set(picks)
        lottery = [s for s in scored
                   if s[1] not in taken and s[2] <= 2
                   and s[3] >= LOTTERY_FIRST_DAY]
        lottery.sort(key=lambda item: (-item[3], item[1]))
        for _prob, gid, _age, _first in lottery:
            if len(picks) >= pick_count:
                break
            picks.append(gid)
    return picks


def run_case(input_path, output_path):
    with open(input_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = forecast(snapshot)
    text = json.dumps({"ranked": ranked}, separators=(",", ":"))
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def main(argv):
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    cases = []
    if len(argv) > 1 and os.path.isfile(argv[1]):
        out = argv[2] if len(argv) > 2 else None
        stem = os.path.splitext(os.path.basename(argv[1]))[0]
        if out is None:
            out = os.path.join(output_dir, stem + ".out")
        cases.append((argv[1], out))
    else:
        if len(argv) > 1:
            input_dir = argv[1]
        if len(argv) > 2:
            output_dir = argv[2]
        for name in sorted(os.listdir(input_dir)):
            if name.endswith(".in"):
                stem = name[:-3]
                cases.append((os.path.join(input_dir, name),
                              os.path.join(output_dir, stem + ".out")))
    for input_path, output_path in cases:
        run_case(input_path, output_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
