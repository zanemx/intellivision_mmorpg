"""Player analytics for the dashboard's Analytics tab (GET /v1/admin/analytics).

Migration 037 records what heroes do (analytics_events) and how long players
spend in the world (analytics_sessions, from the presence heartbeat). This
module turns those into one report: who plays and when, how long, who comes
back, where new players stop, and how classes, rooms, quests and the economy
are used. Days are counted in INTV_ANALYTICS_TZ (default America/New_York).
"""
import os

KEEP_DAYS = 180          # detailed events; older ones become daily totals
LAPSED_DAYS = 3          # a player unseen this long counts as having stopped
LEVEL_STEPS = (2, 3, 5, 10)


def timezone() -> str:
    return os.environ.get("INTV_ANALYTICS_TZ", "America/New_York")


def rows(db, sql: str, params=()) -> list[dict]:
    cursor = db.execute(sql, params)
    names = [column.name for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def one(db, sql: str, params=()) -> dict:
    found = rows(db, sql, params)
    return found[0] if found else {}


def record_client(db, player: int, client: str) -> None:
    """How the player is entering the world now ('web' or 'desktop')."""
    db.execute("""INSERT INTO analytics_clients (player_id, client) VALUES (%s, %s)
                  ON CONFLICT (player_id) DO UPDATE SET client = excluded.client, updated_at = now()""",
               (player, client))


def prune(db) -> None:
    """Fold events older than KEEP_DAYS into daily totals, then delete them."""
    db.execute("""
        WITH old AS (
            DELETE FROM analytics_events WHERE at < now() - make_interval(days => %s)
            RETURNING (at AT TIME ZONE %s)::date AS day, kind)
        INSERT INTO analytics_daily (day, kind, events)
        SELECT day, kind, count(*) FROM old GROUP BY day, kind
        ON CONFLICT (day, kind) DO UPDATE SET events = analytics_daily.events + excluded.events
    """, (KEEP_DAYS, timezone()))


def report(db, days: int, names: dict) -> dict:
    """Everything the Analytics tab shows for the last `days` days.

    `names` maps codes to labels: classes, races, specializations (lists by
    code), areas and quests (dicts by id).
    """
    tz = timezone()
    # Sessions with their length in minutes and their local day.
    sessions_cte = """
        sessions AS (
            SELECT s.*, extract(epoch FROM s.last_seen - s.started_at)::float / 60 AS minutes,
                   (s.started_at AT TIME ZONE %(tz)s)::date AS day
            FROM analytics_sessions s),
        firsts AS (
            SELECT player_id, min(day) AS first_day FROM sessions GROUP BY player_id)
    """
    args = {"days": days, "tz": tz, "lapsed": LAPSED_DAYS}
    window = "now() - make_interval(days => %(days)s)"
    today = "(now() AT TIME ZONE %(tz)s)::date"

    summary = one(db, f"""
        WITH {sessions_cte}
        SELECT
            (SELECT count(*) FROM room_presence WHERE last_seen > extract(epoch FROM now()) - 10) AS online_now,
            (SELECT count(DISTINCT player_id) FROM characters) AS players_total,
            (SELECT count(*) FROM characters) AS heroes_total,
            (SELECT count(DISTINCT player_id) FROM sessions
              WHERE (last_seen AT TIME ZONE %(tz)s)::date = {today}) AS active_today,
            (SELECT count(DISTINCT player_id) FROM sessions WHERE last_seen > now() - interval '7 days') AS active_7d,
            (SELECT count(DISTINCT player_id) FROM sessions WHERE last_seen > now() - interval '30 days') AS active_30d,
            (SELECT count(*) FROM firsts WHERE first_day > {today} - %(days)s) AS new_players,
            (SELECT count(*) FROM sessions WHERE started_at > {window}) AS sessions,
            (SELECT coalesce(sum(minutes), 0) / 60 FROM sessions WHERE started_at > {window}) AS play_hours,
            (SELECT avg(minutes) FROM sessions WHERE started_at > {window}) AS avg_session_minutes,
            (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY minutes) FROM sessions
              WHERE started_at > {window}) AS median_session_minutes,
            (SELECT count(DISTINCT player_id) FROM sessions WHERE started_at > {window}) AS active_players
    """, args)
    if summary.get("active_players"):
        summary["sessions_per_player"] = summary["sessions"] / summary["active_players"]
        summary["hours_per_player"] = summary["play_hours"] / summary["active_players"]

    daily = rows(db, f"""
        WITH {sessions_cte},
        calendar AS (SELECT generate_series({today} - %(days)s + 1, {today}, interval '1 day')::date AS day)
        SELECT c.day,
               (SELECT count(DISTINCT player_id) FROM sessions s WHERE s.day = c.day) AS active_players,
               (SELECT count(*) FROM firsts f WHERE f.first_day = c.day) AS new_players,
               (SELECT count(*) FROM sessions s WHERE s.day = c.day) AS sessions,
               (SELECT coalesce(sum(minutes), 0) FROM sessions s WHERE s.day = c.day) AS minutes
        FROM calendar c ORDER BY c.day
    """, args)

    hours = rows(db, f"""
        SELECT extract(hour FROM started_at AT TIME ZONE %(tz)s)::int AS hour,
               count(*) AS sessions, count(DISTINCT player_id) AS players
        FROM analytics_sessions WHERE started_at > {window}
        GROUP BY 1 ORDER BY 1
    """, args)

    # Retention: players grouped by the day they first played. Day N counts
    # players who played again exactly N days later (shown once that day has
    # passed); "returned" is any later day at all.
    cohorts = rows(db, f"""
        WITH {sessions_cte},
        played AS (SELECT DISTINCT player_id, day FROM sessions)
        SELECT f.first_day AS day, count(*) AS players,
               CASE WHEN f.first_day + 1 <= {today} THEN count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM played p WHERE p.player_id = f.player_id AND p.day = f.first_day + 1)) END AS d1,
               CASE WHEN f.first_day + 7 <= {today} THEN count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM played p WHERE p.player_id = f.player_id AND p.day = f.first_day + 7)) END AS d7,
               CASE WHEN f.first_day + 30 <= {today} THEN count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM played p WHERE p.player_id = f.player_id AND p.day = f.first_day + 30)) END AS d30,
               count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM played p WHERE p.player_id = f.player_id AND p.day > f.first_day)) AS returned
        FROM firsts f WHERE f.first_day > {today} - %(days)s
        GROUP BY f.first_day ORDER BY f.first_day DESC
    """, args)

    # The first-hour funnel for players who started in the window.
    funnel_row = one(db, f"""
        WITH {sessions_cte},
        newcomers AS (
            SELECT DISTINCT c.player_id FROM characters c
            LEFT JOIN firsts f USING (player_id)
            WHERE f.first_day IS NULL OR f.first_day > {today} - %(days)s),
        totals AS (
            SELECT n.player_id,
                   (SELECT coalesce(sum(minutes), 0) FROM sessions s WHERE s.player_id = n.player_id) AS minutes,
                   (SELECT count(DISTINCT day) FROM sessions s WHERE s.player_id = n.player_id) AS days,
                   (SELECT max(level) FROM characters c WHERE c.player_id = n.player_id) AS level,
                   EXISTS (SELECT 1 FROM analytics_events e WHERE e.player_id = n.player_id
                           AND e.kind = 'quest_accept') AS accepted,
                   EXISTS (SELECT 1 FROM analytics_events e WHERE e.player_id = n.player_id
                           AND e.kind = 'quest_complete') AS completed
            FROM newcomers n)
        SELECT count(*) AS created_hero,
               count(*) FILTER (WHERE minutes > 0 OR days > 0) AS entered_world,
               count(*) FILTER (WHERE minutes >= 10) AS played_10_minutes,
               count(*) FILTER (WHERE accepted) AS accepted_quest,
               count(*) FILTER (WHERE completed) AS completed_quest,
               count(*) FILTER (WHERE level >= 2) AS level_2,
               count(*) FILTER (WHERE level >= 3) AS level_3,
               count(*) FILTER (WHERE level >= 5) AS level_5,
               count(*) FILTER (WHERE level >= 10) AS level_10,
               count(*) FILTER (WHERE days >= 2) AS came_back
        FROM totals
    """, args)
    funnel_labels = [
        ("created_hero", "Made a hero"), ("entered_world", "Entered the world"),
        ("played_10_minutes", "Played 10+ minutes"), ("accepted_quest", "Accepted a quest"),
        ("completed_quest", "Finished a quest"), ("level_2", "Reached level 2"),
        ("level_3", "Reached level 3"), ("level_5", "Reached level 5"),
        ("level_10", "Reached level 10"), ("came_back", "Came back another day"),
    ]
    funnel = [{"step": label, "players": funnel_row.get(key, 0)} for key, label in funnel_labels]

    # Where players stopped: everyone not seen for LAPSED_DAYS, with their
    # hero, room and open quests at the end of their last session.
    stopped = rows(db, f"""
        WITH {sessions_cte},
        last_session AS (
            SELECT DISTINCT ON (player_id) player_id, character_id, last_seen
            FROM sessions ORDER BY player_id, last_seen DESC),
        per_player AS (
            SELECT player_id, count(*) AS sessions, coalesce(sum(minutes), 0) AS minutes,
                   count(DISTINCT day) AS days FROM sessions GROUP BY player_id)
        SELECT l.player_id, c.name, c.class, c.level, l.last_seen, p.sessions, p.minutes, p.days,
               (SELECT e.area_id FROM analytics_events e WHERE e.player_id = l.player_id AND e.kind = 'room'
                  AND e.at <= l.last_seen + interval '1 minute' ORDER BY e.at DESC LIMIT 1) AS area_id,
               (SELECT array_agg(q.quest_id ORDER BY q.entry_id) FROM character_quests q
                 WHERE q.character_id = l.character_id AND NOT q.completed) AS open_quests,
               b.label AS tester
        FROM last_session l
        JOIN per_player p USING (player_id)
        LEFT JOIN characters c ON c.character_id = l.character_id
        LEFT JOIN beta_pins b ON b.player_id = l.player_id
        WHERE l.last_seen < now() - make_interval(days => %(lapsed)s)
          AND l.last_seen > {window} - make_interval(days => %(lapsed)s)
        ORDER BY l.last_seen DESC
    """, args)

    classes = rows(db, f"""
        WITH {sessions_cte},
        hero_time AS (SELECT character_id, sum(minutes) AS minutes, count(DISTINCT day) AS days
                      FROM sessions GROUP BY character_id)
        SELECT c.class, count(*) AS heroes, avg(c.level)::float AS avg_level, max(c.level) AS max_level,
               coalesce(sum(t.minutes), 0) / 60 AS play_hours,
               count(*) FILTER (WHERE t.days >= 2) AS played_2_days,
               (SELECT count(*) FROM analytics_events e JOIN characters h USING (character_id)
                 WHERE e.kind = 'death' AND h.class = c.class AND e.at > {window}) AS deaths,
               (SELECT count(*) FROM analytics_events e JOIN characters h USING (character_id)
                 WHERE e.kind = 'kill' AND h.class = c.class AND e.at > {window}) AS kills
        FROM characters c LEFT JOIN hero_time t USING (character_id)
        GROUP BY c.class ORDER BY c.class
    """, args)
    makeup = {
        "races": rows(db, "SELECT race AS code, count(*) AS heroes FROM characters GROUP BY 1 ORDER BY 1"),
        "specializations": rows(db, """SELECT specialization AS code, count(*) AS heroes
                                       FROM characters GROUP BY 1 ORDER BY 1"""),
        "talents": rows(db, f"""SELECT detail->>'talent' AS talent, count(DISTINCT character_id) AS heroes
                                FROM analytics_events WHERE kind = 'talent' AND at > {window}
                                GROUP BY 1 ORDER BY 2 DESC LIMIT 15""", args),
    }

    # Play time each level took: the hero's session minutes before the level.
    progression = rows(db, """
        WITH levels AS (
            SELECT character_id, (detail->>'level')::int AS level, at
            FROM analytics_events WHERE kind = 'level_up'),
        timed AS (
            SELECT l.level, l.character_id,
                   (SELECT coalesce(sum(extract(epoch FROM least(s.last_seen, l.at) - s.started_at)), 0)::float / 60
                      FROM analytics_sessions s WHERE s.character_id = l.character_id
                       AND s.started_at <= l.at) AS minutes,
                   (SELECT count(*) FROM analytics_sessions s WHERE s.character_id = l.character_id
                       AND s.started_at <= l.at) AS sessions
            FROM levels l)
        SELECT level, count(DISTINCT character_id) AS heroes,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY minutes) AS median_minutes,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY sessions) AS median_sessions
        FROM timed GROUP BY level ORDER BY level
    """)

    # Time in each room comes from the heartbeat (analytics_room_time, UTC
    # days); visits count room changes.
    rooms = rows(db, f"""
        WITH timed AS (
            SELECT area_id, sum(seconds) / 60 AS minutes, count(DISTINCT character_id) AS heroes
            FROM analytics_room_time WHERE day > (now() AT TIME ZONE 'UTC')::date - %(days)s
            GROUP BY area_id),
        happenings AS (
            SELECT area_id, count(*) FILTER (WHERE kind = 'room') AS visits,
                   count(*) FILTER (WHERE kind = 'death') AS deaths,
                   count(*) FILTER (WHERE kind = 'kill') AS kills,
                   coalesce(sum((detail->>'count')::int) FILTER (WHERE kind = 'fish'), 0) AS fish
            FROM analytics_events WHERE at > {window} AND area_id IS NOT NULL GROUP BY area_id)
        SELECT area_id, coalesce(t.minutes, 0) AS minutes, coalesce(h.visits, 0) AS visits,
               coalesce(t.heroes, 0) AS heroes, coalesce(h.deaths, 0) AS deaths,
               coalesce(h.kills, 0) AS kills, coalesce(h.fish, 0) AS fish
        FROM timed t FULL JOIN happenings h USING (area_id)
        ORDER BY 2 DESC, 3 DESC
    """, args)

    quests = rows(db, f"""
        WITH accepted AS (
            SELECT character_id, detail->>'quest' AS quest, at FROM analytics_events
            WHERE kind = 'quest_accept' AND at > {window}),
        done AS (
            SELECT character_id, detail->>'quest' AS quest, at FROM analytics_events WHERE kind = 'quest_complete'),
        dropped AS (
            SELECT character_id, detail->>'quest' AS quest FROM analytics_events WHERE kind = 'quest_abandon')
        SELECT a.quest, count(*) AS accepted,
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM done d WHERE d.character_id = a.character_id
                                              AND d.quest = a.quest AND d.at >= a.at)) AS completed,
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM dropped x WHERE x.character_id = a.character_id
                                              AND x.quest = a.quest)) AS abandoned,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY (
                   SELECT extract(epoch FROM min(d.at) - a.at)::float / 60 FROM done d
                   WHERE d.character_id = a.character_id AND d.quest = a.quest AND d.at >= a.at)) AS median_minutes
        FROM accepted a GROUP BY a.quest ORDER BY accepted DESC
    """, args)

    activity = rows(db, f"""
        SELECT kind, count(*) AS events, count(DISTINCT character_id) AS heroes,
               coalesce(sum(CASE WHEN kind = 'fish' THEN (detail->>'count')::int END), 0) AS fish
        FROM analytics_events WHERE at > {window} GROUP BY kind ORDER BY events DESC
    """, args)
    items = rows(db, f"""
        SELECT * FROM (
            SELECT detail->>'item' AS item,
                   coalesce(sum((detail->>'delta')::bigint) FILTER (WHERE (detail->>'delta')::bigint > 0), 0) AS gained,
                   coalesce(-sum((detail->>'delta')::bigint) FILTER (WHERE (detail->>'delta')::bigint < 0), 0) AS lost
            FROM analytics_events WHERE kind = 'item' AND at > {window} GROUP BY 1) t
        ORDER BY gained + lost DESC LIMIT 20
    """, args)
    economy = rows(db, f"""
        WITH calendar AS (SELECT generate_series({today} - %(days)s + 1, {today}, interval '1 day')::date AS day),
        money AS (
            SELECT (at AT TIME ZONE %(tz)s)::date AS day, kind, (detail->>'delta')::bigint AS delta
            FROM analytics_events WHERE kind IN ('gold', 'silver') AND at > {window})
        SELECT c.day,
               coalesce(sum(delta) FILTER (WHERE kind = 'gold' AND delta > 0), 0) AS gold_earned,
               coalesce(-sum(delta) FILTER (WHERE kind = 'gold' AND delta < 0), 0) AS gold_spent,
               coalesce(sum(delta) FILTER (WHERE kind = 'silver' AND delta > 0), 0) AS silver_earned,
               coalesce(-sum(delta) FILTER (WHERE kind = 'silver' AND delta < 0), 0) AS silver_spent
        FROM calendar c LEFT JOIN money m USING (day) GROUP BY c.day ORDER BY c.day
    """, args)
    wealth = one(db, """SELECT coalesce(sum(gold), 0) AS gold_held,
                               (SELECT coalesce(sum(quantity), 0) FROM character_inventory
                                 WHERE item_id = 'silver') AS silver_held FROM characters""")

    clients = rows(db, f"""
        SELECT client, count(*) AS sessions, count(DISTINCT player_id) AS players,
               coalesce(sum(extract(epoch FROM last_seen - started_at)), 0)::float / 3600 AS hours
        FROM analytics_sessions WHERE started_at > {window} GROUP BY client ORDER BY sessions DESC
    """, args)

    players = rows(db, f"""
        WITH {sessions_cte},
        per_player AS (
            SELECT player_id, count(*) AS sessions, coalesce(sum(minutes), 0) AS minutes,
                   count(DISTINCT day) AS days, min(started_at) AS first_seen, max(last_seen) AS last_seen,
                   (array_agg(client ORDER BY session_id DESC))[1] AS client
            FROM sessions GROUP BY player_id)
        SELECT c.player_id, b.label AS tester, b.revoked_at IS NOT NULL AS revoked,
               array_agg(json_build_object('name', c.name, 'class', c.class, 'level', c.level)
                         ORDER BY c.level DESC, c.name) AS heroes,
               max(p.sessions) AS sessions, max(p.minutes) AS minutes, max(p.days) AS days,
               max(p.first_seen) AS first_seen, max(p.last_seen) AS last_seen, max(p.client) AS client,
               (SELECT area_id FROM player_positions pp WHERE pp.player_id = c.player_id) AS area_id
        FROM characters c
        LEFT JOIN per_player p USING (player_id)
        LEFT JOIN beta_pins b USING (player_id)
        GROUP BY c.player_id, b.label, b.revoked_at
        ORDER BY max(p.last_seen) DESC NULLS LAST LIMIT 300
    """, args)

    return {
        "days": days, "timezone": tz, "lapsed_days": LAPSED_DAYS, "names": names,
        "summary": summary, "daily": daily, "hours": hours, "cohorts": cohorts, "funnel": funnel,
        "stopped": stopped, "classes": classes, "makeup": makeup, "progression": progression,
        "rooms": rooms, "quests": quests, "activity": activity, "items": items,
        "economy": economy, "wealth": wealth, "clients": clients, "players": players,
    }
