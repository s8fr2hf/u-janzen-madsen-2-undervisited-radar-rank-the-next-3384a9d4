# Undervisited Radar — rank the next Roblox breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/s8fr2hf/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/s8fr2hf/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A Python 3.13 standard-library forecaster that reads one snapshot of
Roblox games and ranks the under-25,000-visit games most likely to pass
100,000 visits within the next 30 days, likeliest first.

## How it works

- **Spike removal.** A one-day spike (a single day many times the recent
  level, fading within days) is not growth: any day jumping to more than
  4x the median of the previous five cleaned days is replaced by that
  median, so a spike can never ratchet the estimated level up.
- **Level and trend.** The current level is the median of the last three
  cleaned days; the growth rate is the log-linear slope of the last ten
  cleaned days, floored so a fading game is treated as nearly flat. A
  slope fitted to only a few days of history is mostly noise, so it is
  shrunk toward flat by sqrt(min(1, days / 7)): a 3–4 day launch is not
  projected as if its early burst lasts. A game with a single day of
  history takes that day as its level instead of scoring nothing.
- **Projection.** Daily visits keep growing at that rate for up to 16
  days (capped at 8x the current level), then hold flat, for 30 days.
  The projection is scaled by staying power — favorites share and
  average session length — and turned into a breakout probability with
  a logistic curve on log(projected / needed).
- **How many to pick.** The week kind shows in the data: the median
  game's recent week vs its earlier week drifts up in a viral week,
  down in a quiet week, and down further when nothing breaks out. The
  pick count follows it (2 quiet, 5 normal, 10 viral) — a quiet week
  only has 2–4 breakouts, so a third pick usually dilutes the score.
  Marginal picks below 0.5 probability are dropped, and a week that
  looks like nothing will break out gets an empty list. Leftover slots
  in normal and viral weeks go to the new-launch lottery: 1–2 day old
  games with a strong first day.

Tuned on the kit's 12 public practice snapshots: it scores 0.47–1.00 on
each (bar 0.4), 9.0 of 12 in total, including 1.00 on all three
no-breakout weeks.

## Run it

`main.py` reads the snapshot from `/input/<id>.in` (or
`$MAKEFUN_INPUT_DIR`) and writes `{"ranked": [...]}` to
`/output/<id>.out` (or `$MAKEFUN_OUTPUT_DIR`). Fully deterministic:
same input, same bytes, every run. No network, no third-party imports.

Run it locally with `python3 main.py <input-file> <output-file>`, or
point it at a directory of `.in` files with
`MAKEFUN_INPUT_DIR=... MAKEFUN_OUTPUT_DIR=... python3 main.py`.

## Bounty

[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) — $500 in USDC, top 15 paid.

Optional: earn referral rewards, a second way to make money — [join make.fun with my referral link](https://make.fun/?ref=hwnj64tj).
