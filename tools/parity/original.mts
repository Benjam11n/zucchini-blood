// Runs a parity script through the Electron app's own service and prints what its screens show.
// Usage: tsx --tsconfig <app>/tsconfig.json original.mts <app> <database> <script>
import fs from "node:fs";
import path from "node:path";

const [app, database, script] = process.argv.slice(2) as [string, string, string];
const load = (file: string) => import(path.join(app, "src", file));
const { AppApplicationService } = await load("main/app/application-service.ts");
const { SqliteAppRepository } = await load("main/infra/persistence/sqlite-app-repository.ts");
const { toDateKeyInTimeZone, getSystemTimeZone } = await load("shared/domain/date-key.ts");

let now = new Date();
const timezone = getSystemTimeZone();
const clock = { now: () => now, timezone: () => timezone, todayKey: () => toDateKeyInTimeZone(now, timezone) };
const repository = new SqliteAppRepository({ databasePath: database });

// The app looks up pauses with `habit_id = "id"`, which SQLite reads as the pause's own id. A pause
// then shows on the wrong habits. Blood looks up the habit, so the comparison has to as well.
const { getHabits } = repository.habits;
repository.habits.getHabits = () =>
  getHabits.call(repository.habits).map((habit: { id: number }) => ({
    ...habit,
    pausedAt: repository.habits.getPausePeriods().find((p: { habitId: number; resumedAt: string | null }) =>
      p.habitId === habit.id && p.resumedAt === null)?.pausedAt ?? null,
  }));

const service = new AppApplicationService(repository, clock);
const weekdays = (mask: number) => [0, 1, 2, 3, 4, 5, 6].filter((day) => mask & (1 << day));

const commands: Record<string, (w: string[]) => object> = {
  adjust: ([id, delta]) => ({
    payload: { habitId: Number(id) },
    type: Number(delta) > 0 ? "habit.incrementProgress" : "habit.decrementProgress",
  }),
  archive: ([id]) => ({ payload: { habitId: Number(id) }, type: "habit.archive" }),
  carry: ([id, sourceDate]) => ({ payload: { habitId: Number(id), sourceDate }, type: "today.toggleCarryover" }),
  create: ([name, category, frequency, mask, target]) => ({
    payload: { category, frequency, name, selectedWeekdays: weekdays(Number(mask)), targetCount: Number(target) },
    type: "habit.create",
  }),
  "delete-step": ([id]) => ({ payload: { actionId: Number(id) }, type: "windDown.deleteAction" }),
  edit: ([id, field, value, target]) => {
    const habitId = Number(id);
    return {
      category: { payload: { category: value, habitId }, type: "habit.updateCategory" },
      frequency: { payload: { frequency: value, habitId, targetCount: Number(target) }, type: "habit.updateFrequency" },
      name: { payload: { habitId, name: value }, type: "habit.rename" },
      target: { payload: { habitId, targetCount: Number(value) }, type: "habit.updateTargetCount" },
      weekdays: { payload: { habitId, selectedWeekdays: weekdays(Number(value)) }, type: "habit.updateWeekdays" },
    }[field as "name"];
  },
  goal: ([frequency, target]) => ({
    payload: { frequency, targetMinutes: Number(target) },
    type: "focusQuotaGoal.upsert",
  }),
  pause: ([id]) => ({ payload: { habitId: Number(id) }, type: "habit.pause" }),
  regoal: ([id]) => ({ payload: { goalId: Number(id) }, type: "focusQuotaGoal.unarchive" }),
  "rename-step": ([id, name]) => ({ payload: { actionId: Number(id), name }, type: "windDown.renameAction" }),
  reorder: ([ids = ""]) => ({ payload: { habitIds: ids.split(",").map(Number) }, type: "habit.reorder" }),
  resume: ([id]) => ({ payload: { habitId: Number(id) }, type: "habit.resume" }),
  session: ([timerSessionId, entryKind, seconds]) => ({
    payload: {
      completedAt: now.toISOString(),
      durationSeconds: Number(seconds),
      entryKind,
      startedAt: new Date(now.getTime() - Number(seconds) * 1000).toISOString(),
      timerSessionId,
    },
    type: "focusSession.record",
  }),
  status: ([kind]) => ({ payload: { kind: kind || null }, type: "today.setDayStatus" }),
  step: ([name]) => ({ payload: { name }, type: "windDown.createAction" }),
  toggle: ([id]) => ({ payload: { habitId: Number(id) }, type: "habit.toggle" }),
  "toggle-step": ([id]) => ({ payload: { actionId: Number(id) }, type: "windDown.toggleAction" }),
  unarchive: ([id]) => ({ payload: { habitId: Number(id) }, type: "habit.unarchive" }),
  ungoal: ([id]) => ({ payload: { goalId: Number(id) }, type: "focusQuotaGoal.archive" }),
};

for (const line of fs.readFileSync(script, "utf8").trim().split("\n")) {
  const [at = "", name = "", ...rest] = line.split("|");
  now = new Date(at);
  try {
    service.execute(commands[name]!(rest) as never);
  } catch (error) {
    if (!String((error as Error).cause ?? error).includes("not scheduled")) throw error;
  }
}

const count = (days: { categoryProgress: { completed: number; total: number }[] }) =>
  ["completed", "total"]
    .map((key) => days.categoryProgress.reduce((sum, c) => sum + c[key as "total"], 0))
    .join("/");
const print = (text: string) => process.stdout.write(`${text}\n`);
const today = service.read({ type: "today.get" });
print(`streak ${today.streak.currentStreak} ${today.streak.bestStreak} ${today.streak.availableFreezes}`);
for (const habit of today.habits) {
  print(`habit ${habit.id} ${habit.name} ${habit.completedCount}/${habit.targetCount}`);
  const run = today.habitStreaks[habit.id];
  if (run) print(`run ${habit.id} ${run.currentStreak}`);
}
for (const category of ["nutrition", "productivity", "fitness"])
  print(`category ${category} ${today.categoryStreaks[category].currentStreak}`);
for (const c of today.habitCarryovers) print(`carry ${c.id} ${c.sourceDate} ${c.completed}`);
for (const g of today.focusQuotaGoals) print(`goal ${g.frequency} ${g.completedMinutes}/${g.targetMinutes}`);
for (const a of today.windDown.actions) print(`step ${a.id} ${a.name} ${a.completed}`);
for (const day of service.read({ type: "history.summary" })) {
  const s = day.summary;
  const verdict =
    s.dayStatus ?? (s.freezeUsed ? "freeze" : s.allCompleted ? "complete" : s.date === today.date ? "in-progress" : "missed");
  print(`day ${day.date} ${verdict} ${count(day)} ${day.focusMinutes}m ${s.streakCountAfterDay}`);
}
for (const rangeDays of [7, 30, 90, 180, 365]) {
  const x = service.read({ payload: { rangeDays }, type: "insights.dashboard" });
  print(`insights ${rangeDays} ${x.isEmpty} ${x.momentum.score} ${x.momentum.label} [${x.momentum.sparkline.join(" ")}]`);
  for (const [name, key] of [["completed", "completed"], ["focus", "focus"], ["perfect", "perfectDays"], ["saved", "savedStreaks"]]) {
    const m = x.summary[key!];
    const minutes = (text: string) =>
      [...text.matchAll(/(\d+)([hm])/gu)].reduce((sum, [, n, unit]) => sum + Number(n) * (unit === "h" ? 60 : 1), 0);
    const value = name === "focus" ? minutes(m.value) : Number(m.value.replaceAll(",", ""));
    const change = m.deltaLabel.startsWith("No change") ? 0 : Number(m.deltaLabel.split(" ")[0].replaceAll(/[+,]/gu, ""));
    print(` ${name} ${value} ${change} [${m.trend.join(" ")}]`);
  }
  for (const w of x.weeklyCompletion) print(` bar ${w.weekStart} ${w.completedCount} ${w.partialCount} ${w.missedCount}`);
  for (let row = 0; row < 4; row += 1)
    print(` rhythm ${x.weekdayRhythm.cells.slice(row * 7, row * 7 + 7).map((c: { completionCount: number }) => c.completionCount).join(" ")}`);
  for (const l of x.habitLeaderboard) print(` leader ${l.name} ${l.completedCount}/${l.totalCount} [${l.trend.join(" ")}]`);
  for (const h of x.smartInsights) print(` hint ${h.severity === "positive"} ${h.title} ${h.body}`);
}
for (const week of service.read({ type: "weeklyReview.overview" }).availableWeeks) {
  const r = service.read({ payload: { weekStart: week.weekStart }, type: "weeklyReview.get" });
  print(`week ${week.weekStart} ${week.completionRate}% ${r.focusMinutes}m tracked ${r.trackedDays} perfect ${r.completedDays} frozen ${r.freezeDays}`);
  print(
    ` days ${r.dailyCadence
      .map((d: { completedHabitCount: number; completionRate: number | null; date: string; status: string }) => {
        const total = r.habitHeatmapRows.filter((h: { cells: { date: string; status: string }[] }) =>
          h.cells.some((c) => c.date === d.date && c.status !== "not-scheduled")).length;
        return `${d.status}:${d.completedHabitCount}/${total}`;
      })
      .join(" ")}`
  );
  for (const h of r.habitMetrics) print(` habit ${h.name} ${h.completedOpportunities}/${h.opportunities}`);
  for (const h of r.mostMissedHabits) print(` missed ${h.name}`);
  for (const h of r.habitHeatmapRows) print(` grid ${h.name} ${h.cells.map((c: { status: string }) => c.status).join(" ")}`);
}
repository.client.close();
