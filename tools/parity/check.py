"""Replays random use of the app through the Electron service and through Blood, and compares both.

Usage: python3 tools/parity/check.py [runs] [first seed]
Every other run starts from .tools/fixtures/demo.db, the rest from an empty database.
"""
import difflib, json, os, random, shutil, sqlite3, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.environ.get("ZUCCHINI", os.path.join(ROOT, "../Zucchini/apps/desktop"))
DEMO = os.path.join(ROOT, ".tools/fixtures/demo.db")
LIMIT = {"daily": 1, "weekly": 7, "monthly": 31}


def make_script(r, demo):
    """Tracks just enough state to write commands that the app's own screens could send."""
    now = datetime(2026, 12, 23, 9) if demo else datetime(2026, 9, 1, 9)
    habits, steps, goals, sets, next_id = {}, [], 0, 0, 1
    if demo:
        db = sqlite3.connect(DEMO)
        for id, frequency, target, days in db.execute(
                "select id, frequency, target_count, selected_weekdays from habits where is_archived=0 order by sort_order"):
            habits[id] = dict(frequency=frequency, target=target, days=sum(1 << d for d in json.loads(days)) if days else 127, paused=False)
        next_id = db.execute("select max(id)+1 from habits").fetchone()[0]
        goals = db.execute("select count(*) from focus_quota_goals").fetchone()[0]
        steps = [id for (id,) in db.execute("select id from wind_down_actions")]
        db.close()
    archived, lines, last_step = [], [], max(steps, default=0)

    def say(*words):
        lines.append("|".join([now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000), *map(str, words)]))

    for _ in range(r.randint(40, 160)):
        if r.random() < .22:
            now = (now + timedelta(days=r.choice([1, 1, 1, 1, 2, 3, 8]))).replace(hour=r.randint(5, 21))
        else:
            now += timedelta(minutes=r.randint(1, 40), milliseconds=r.randint(0, 999))
        act = r.choices(["toggle", "adjust", "create", "edit", "pause", "archive", "unarchive", "reorder", "status", "carry",
                         "goal", "ungoal", "step", "toggle-step", "delete-step", "session"],
                        [40, 10, 6, 6, 3, 2, 2, 2, 3, 8, 2, 1, 2, 4, 1, 6])[0]
        id = r.choice(list(habits)) if habits else None
        if act == "create" or id is None:
            f = r.choice(["daily", "daily", "daily", "weekly", "monthly"])
            days = r.choice([127, 127, 62, r.randint(1, 126)]) if f == "daily" else 127
            target = r.randint(1, LIMIT[f])
            say("create", f"Habit {next_id}", r.choice(["fitness", "nutrition", "productivity"]), f, days, target)
            habits = {next_id: dict(frequency=f, target=target, days=days, paused=False), **habits}
            next_id += 1
        elif act == "toggle":
            say("toggle", id)
        elif act == "adjust" and habits[id]["frequency"] != "daily":
            say("adjust", id, r.choice([1, 1, -1]))
        elif act == "edit":
            h, field = habits[id], r.choice(["name", "category", "frequency", "weekdays", "target"])
            if field == "name":
                say("edit", id, "name", f"Renamed {r.randint(1, 99)}")
            elif field == "category":
                say("edit", id, "category", r.choice(["fitness", "nutrition", "productivity"]))
            elif field == "frequency":
                f = r.choice([x for x in LIMIT if x != h["frequency"]])
                h.update(frequency=f, target=r.randint(1, LIMIT[f]), days=127)
                say("edit", id, "frequency", f, h["target"])
            elif field == "weekdays" and h["frequency"] == "daily":
                days = r.choice([d for d in (62, 65, 127, 21) if d != h["days"]])
                h["days"] = days
                say("edit", id, "weekdays", days)
            elif field == "target" and h["frequency"] != "daily":
                h["target"] = r.choice([n for n in range(1, LIMIT[h["frequency"]] + 1) if n != h["target"]])
                say("edit", id, "target", h["target"])
        elif act == "pause":
            say("resume" if habits[id]["paused"] else "pause", id)
            habits[id]["paused"] = not habits[id]["paused"]
        elif act == "archive":
            say("archive", id)
            archived.append((id, habits.pop(id)))
        elif act == "unarchive" and archived:
            id, h = archived.pop()
            say("unarchive", id)
            habits[id] = h
        elif act == "reorder":
            order = list(habits)
            r.shuffle(order)
            habits = {id: habits[id] for id in order}
            say("reorder", ",".join(map(str, order)))
        elif act == "status":
            say("status", r.choice(["sick", "rest", ""]))
        elif act == "carry":
            say("carry", id, (now - timedelta(days=1)).strftime("%Y-%m-%d"))
        elif act == "goal":
            say("goal", r.choice(["weekly", "monthly"]), r.randint(3, 60) * 10)
            goals += 1
        elif act == "ungoal" and goals:
            say(r.choice(["ungoal", "regoal"]), r.randint(1, goals))
        elif act == "step":
            last_step += 1
            steps.append(last_step)
            say("step", f"Step {last_step}")
        elif act == "toggle-step" and steps:
            say("toggle-step", r.choice(steps))
        elif act == "delete-step" and steps:
            say("delete-step", steps.pop(r.randrange(len(steps))))
        elif act == "session":
            sets += 1
            say("session", f"set-{sets}", r.choice(["completed", "partial"]), r.randint(1, 3600))
    return lines


def tables(path):
    """All rows as text. No command touches the reminder logs, which Blood creates up front."""
    db = sqlite3.connect(path)
    names = [n for (n,) in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")
             if n != "__drizzle_migrations" and not n.endswith("runtime_state")]
    out = []
    for name in sorted(names):
        cursor = db.execute(f'select * from "{name}"')
        columns = [c[0] for c in cursor.description]
        rows = [", ".join(f"{c}={str(v).removesuffix('Z') if name == 'day_status' else v}" for c, v in zip(columns, row)) for row in cursor]
        out += [f"{name}: {row}" for row in sorted(rows)]
    db.close()
    return out


def replay(lines, demo, folder):
    """The output of the original app and of Blood for the same commands."""
    script = os.path.join(folder, "script")
    open(script, "w").write("\n".join(lines) + "\n")
    original = [os.path.join(APP, "node_modules/.bin/tsx"), "--tsconfig", os.path.join(APP, "tsconfig.json"),
                os.path.join(ROOT, "tools/parity/original.mts"), APP]
    results = []
    for name, command, cwd in (("original", original, APP), ("blood", [os.path.join(ROOT, ".tools/dev"), "replay"], ROOT)):
        path = os.path.join(folder, name + ".db")
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.remove(path + suffix)
        if demo:
            shutil.copyfile(DEMO, path)
        done = subprocess.run([*command, path, script], capture_output=True, text=True, cwd=cwd)
        if done.returncode:
            results.append([f"{name} failed", *done.stderr.splitlines()[-30:]])
        else:
            results.append(done.stdout.splitlines() + tables(path))
    return results


def disagree(original, blood):
    """False when a command no longer makes sense without the ones dropped before it."""
    return original != blood and not blood[0].endswith("failed") and not original[0].endswith("failed")


def shrink(lines, demo, folder):
    """Drops commands for as long as both apps still disagree."""
    size = len(lines) // 2
    while size:
        at = 0
        while at < len(lines):
            shorter = lines[:at] + lines[at + size:]
            if shorter and disagree(*replay(shorter, demo, folder)):
                lines = shorter
            else:
                at += size
        size //= 2
    return lines


def run(seed):
    r, demo = random.Random(seed), seed % 2 == 1
    lines = make_script(r, demo)
    with tempfile.TemporaryDirectory() as folder:
        original, blood = replay(lines, demo, folder)
        if original == blood:
            return len(lines), len(original)
        lines = shrink(lines, demo, folder)
        original, blood = replay(lines, demo, folder)
    print(f"seed {seed} differs after these commands:", *lines, "", sep="\n")
    sys.exit("\n".join(difflib.unified_diff(original, blood, "original", "blood", lineterm="", n=0)))


subprocess.run(["blood", "build", "zucchini_dev.main", "--dev", "-o", ".tools/dev"], cwd=ROOT, check=True,
               env={**os.environ, "PATH": os.path.join(ROOT, ".tools/bin") + ":" + os.environ["PATH"]})
first = int(sys.argv[2]) if len(sys.argv) > 2 else 0
for seed in range(first, first + (int(sys.argv[1]) if len(sys.argv) > 1 else 10)):
    commands, lines = run(seed)
    print(f"seed {seed}: {commands} commands, {lines} equal lines", flush=True)
