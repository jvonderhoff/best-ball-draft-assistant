---
description: Rebuild Fantasy HQ's News tab from the news archive — your rostered players and your waiver targets — as news_interests.json says.
---

# /news — refresh the News tab

The archive fills itself: launchd job `com.bba.newsarchive` runs
`projections/tools/news_archive.py` every 3 hours into `projections/data/news.db`
(tagged to `sleeper_id`s and teams, never pruned). This command only turns the last few
days of it into the tab. It fetches nothing from Sleeper and never changes a league.

What shows is set in `sleeper/news_interests.json` (days, teams, extra players by
`sleeper_id`, how many waiver targets per league, the cap per section). Edit that file,
not this one, to change what you read.

## 1. Build the rows

```bash
projections/.venv/bin/python projections/tools/export_practice.py
cd sleeper && .venv/bin/python tools/dashboard_news.py
```

The first line refreshes the official practice report (nflverse, the latest week's
Wed/Thu/Fri participation) into `projections/data/practice.json`. If it fails, carry on:
the watch prints "practice: NONE" and still shows statuses, teammates and role news.

The build also writes `watch.json`, the Snap watch: players whose availability or role
moved this week (status change, practice, a bigger-role teammate out or back, role news).
It prints `role watch: <n> players to check, <n> likely out or fewer snaps`.

It prints the three section counts and how old the archive's newest story is. If that
age is over ~6 hours, the launchd job has stopped: say so, with
`launchctl list | grep newsarchive` and the tail of
`projections/data/nightly/newsarchive.err`, and still refresh the tab. If it exits 2
(no archive), stop and say so.

Rosters come from the store, so run it after a `cli.py sync` (the start/sit and
waivers runs do one). Watching reads `data/waivers.json`, the Tuesday run's.

## 2. Put it on Fantasy HQ

Fantasy HQ: https://claude.ai/artifact/V29D8kzo8Qenzr8U7nnAvq. Datasets `news_run`,
`news` and `watch`, files `sleeper/data/dashboard/news_run.json`, `news.json` and
`watch.json`. Everything below applies to all three.

1. Read the three dataset documents (collection `datasets`) for their `source.url` and `version`.
2. Upload the three files as assets of the dashboard.
3. One batch of three `update`s pinned with `if_version`, setting `source` to
   `{kind: "file", url: <new /_blob/ url>, name: "<file>.json", format: "json"}` and
   `updated` to `{at: <now, ISO with offset>, by: "Claude (<which run>)"}`.
4. Delete the three OLD assets, and only those.

Never touch `files/index.html` or another tab's datasets. If a step fails or needs an
approval nobody is there to give, leave the tab as it was and say so in one line.

## Report

One footer line: `> News tab: <n> my players / <n> watching, archive <h>h old; snap watch <n> (<n> out/fewer snaps)`
(or why not). Then list each Snap watch row with level 2 on one of YOUR STARTERS, one
line each: those are the ones that can change this week's lineup. A story is reading material, never a reason on its own to change a
lineup or make a claim: the market and LateRound still decide.
