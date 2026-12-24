#!/usr/bin/env python3
"""Daily snapshot of BBNEXDO消消乐 hidden counters. One JSON line per day in
stats/stats_daily.jsonl: that day's new players/games + cumulative.

Counters live in MantleDB namespaces hardcoded in the game code:
  visits:  bbnexdo-match3-visits-4454d585                 visits/s{0..19} count sum
  players: bbnexdo-match3-players1-35572c-{0..127}       players/u- entries (body.first)
  games:   bbnexdo-match3-games1-230838-s{0..255}        g- entries (body.t, body.m)
  events:  bbnexdo-match3-events1-e37bbb-s{0..255}       lf- 关卡打完 / lc- 通关 / cs- 挑战成绩提交

零点口径: GitHub Actions 常把 23:59 的任务延迟到次日凌晨才跑,所以
players/games/events 按条目自己的时间戳切分:*_today 只数目标日当天
(Asia/Shanghai),*_total 只数时间戳 <= 目标日 24:00 的条目。
visits 只存了总数、没有逐次时间戳,延迟跑时 visits_today/visits_total
记 null,另记 visits_total_at_run,不拿凌晨的数冒充零点的数。
"""
import concurrent.futures
import datetime
import json
import os
import sys
import time
import urllib.request

UA = {'User-Agent': 'Mozilla/5.0'}
TZ = datetime.timezone(datetime.timedelta(hours=8))


def fetch(ns, tries=3):
    for i in range(tries):
        req = urllib.request.Request(f'https://mantledb.sh/v2/export/{ns}', headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r).get('entries', {})
        except Exception as e:
            print(f'fetch {ns} try {i + 1} failed: {e}', file=sys.stderr)
            time.sleep(0.6 * (i + 1))
    return None


def entry_date(body):
    if not isinstance(body, dict):
        return None
    ts = body.get('t')
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.datetime.fromtimestamp(ts / 1000, TZ).strftime('%Y-%m-%d')
    first = body.get('first')
    if first:
        try:
            dt = datetime.datetime.fromisoformat(str(first).replace('Z', '+00:00'))
            return dt.astimezone(TZ).strftime('%Y-%m-%d')
        except Exception:
            return str(first)[:10]
    return None


def count_asof(namespaces, prefixes, target_date):
    """({prefix: total}, failed_shards, {prefix: today_count}) as of
    target_date 24:00. Entries after the cutoff are excluded."""
    totals = {p: 0 for p in prefixes}
    today_counts = {p: 0 for p in prefixes}
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(16) as ex:
        for entries in ex.map(fetch, namespaces):
            if entries is None:
                failed += 1
                continue
            for path, body in entries.items():
                base = path.split('/')[-1]
                for p in prefixes:
                    if base.startswith(p):
                        d = entry_date(body)
                        if d is not None and d > target_date:
                            break
                        totals[p] += 1
                        if d == target_date:
                            today_counts[p] += 1
                        break
    return totals, failed, today_counts


def main():
    now = datetime.datetime.now(TZ)
    target = now - datetime.timedelta(days=1) if now.hour < 12 else now
    today = target.date().isoformat()
    players, pf, players_today = count_asof(
        [f'bbnexdo-match3-players1-35572c-{i}' for i in range(128)], ['u-'], today)
    games, gf, games_today = count_asof(
        [f'bbnexdo-match3-games1-230838-s{i}' for i in range(256)], ['g-'], today)
    events, ef, events_today = count_asof(
        [f'bbnexdo-match3-events1-e37bbb-s{i}' for i in range(256)],
        ['lf-', 'lc-', 'cs-'], today)
    ventries = fetch('bbnexdo-match3-visits-4454d585')
    vf = 0 if ventries is not None else 1
    visits_at_run = sum(v.get('count', 0) for v in (ventries or {}).values()
                        if isinstance(v, dict))
    failed = pf + gf + ef + vf
    print(f"players={players['u-']} games={games['g-']} "
          f"visits_at_run={visits_at_run} failed_shards={failed}")
    path = 'stats/stats_daily.jsonl'
    rows = []
    if os.path.exists(path):
        rows = [json.loads(l) for l in open(path).read().strip().splitlines()
                if l.strip()]
    rows = [r for r in rows if r.get('date') != today]
    prev = rows[-1] if rows else {'players_total': 0, 'games_total': 0,
                                   'visits_total': 0}
    if failed > 38 or (failed and (players['u-'] < prev['players_total']
                                    or games['g-'] < prev['games_total'])):
        print(f'ERROR: {failed} shard reads failed, snapshot not written',
              file=sys.stderr)
        sys.exit(1)
    prev_visits = prev.get('visits_total')
    if prev_visits is None:
        prev_visits = prev.get('visits_total_at_run')
    if now.date().isoformat() == today and prev_visits is not None and not vf:
        visits_today = max(0, visits_at_run - prev_visits)
        visits_total = visits_at_run
    else:
        visits_today = None
        visits_total = None
    row = {'date': today, 'players_today': players_today['u-'],
           'games_today': games_today['g-'], 'visits_today': visits_today,
           'level_finish_today': events_today['lf-'],
           'level_clear_today': events_today['lc-'],
           'challenge_submit_today': events_today['cs-'],
           'players_total': players['u-'], 'games_total': games['g-'],
           'visits_total': visits_total,
           'visits_total_at_run': visits_at_run,
           'level_finish_total': events['lf-'],
           'level_clear_total': events['lc-'],
           'challenge_submit_total': events['cs-'],
           'failed_shards': failed}
    rows.append(row)
    rows.sort(key=lambda r: r.get('date', ''))
    os.makedirs('stats', exist_ok=True)
    open(path, 'w').write('\n'.join(json.dumps(r, ensure_ascii=False)
                                    for r in rows) + '\n')
    print(row)


if __name__ == '__main__':
    main()
