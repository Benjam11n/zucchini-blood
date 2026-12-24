# Zucchini Blood

The Zucchini habit tracker, rewritten in Blood 0.0.19 with its native UI toolkit and SQLite. It has the pages of the Electron app: Today, Focus, Insights, History with the weekly review, and Settings, plus the habit manager and the floating focus widget.

## Run

On this machine the pinned compiler is in the ignored `.tools` folder. A fresh checkout needs Blood 0.0.19 on PATH and the Xcode Command Line Tools.

```sh
export PATH="$PWD/.tools/bin:$PATH"
blood pkg fetch
./build-mac.sh
open "Zucchini Blood.app"
```

Quit the app before rebuilding. `zucchini --data FOLDER` keeps its data in another folder, for tests.

## Data

The app has its own database, `~/Library/Application Support/Zucchini Blood/zucchini.db`. It never opens the one of the Electron app. To bring data over, use Export backup in the Electron app's settings and Choose backup in this one. The data that a restore replaces stays beside the database as `zucchini-before-import-….db`.

## Layout

| Folder | What is in it |
| --- | --- |
| `rules/` | Habits, streaks, goals, the timer, reminders, reviews and settings, each with its queries. Knows nothing of windows. |
| `store/` | The database connection, migrations, backups and the CSV export. |
| `app/` | The state, the messages, and what happens for each of them. |
| `screens/` | The pages and dialogs. Pages with several parts have a folder. |
| `kit/` | General parts such as buttons, cards and charts, and the colors and type. |
| `native/` | What the toolkit lacks: tray, notifications, file dialogs, login item, and the bridge to SQLite. |
| `dev/` | A tool to draw pages without a window, run scripted clicks and replay commands. `tools/parity/check.py` uses it to compare the rules with the Electron service. |

`main.blood` opens the data and runs the loop. Tests are beside what they test, in `*_tests.blood`.

## Differences

- macOS only. Windows has not been tried.
- There is no updater. The Electron app's only works on Windows.
- Restoring and clearing data take effect at once, without a restart.
- The year in History opens at the chosen day instead of in January.
- Pausing a habit pauses only that habit, and every completed focus block is recorded. The Electron app gets both wrong.
