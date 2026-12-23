# Zucchini Blood

The Zucchini habit tracker, rewritten in Blood 0.0.19 with its native UI toolkit and SQLite. It has the pages of the Electron app: Today, Focus, Wind Down, Insights, History with the weekly review, and Settings, plus the habit manager and the floating focus widget.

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

The files at the root hold the rules and the SQL, and know nothing of windows. `kit/` draws general parts such as buttons and charts, `screens/` draws the pages, and `app/` holds the state, the messages and the main loop. `native/mac.m` has what the toolkit lacks: tray, notifications, dialogs and login item. `dev/` has tools to draw pages without a window, run scripted clicks and compare the rules with the Electron service (`tools/parity/check.py`).

## Differences

- macOS only. Windows has not been tried.
- There is no updater. The Electron app's only works on Windows.
- Restoring and clearing data take effect at once, without a restart.
- The year in History opens at the chosen day instead of in January.
- Pausing a habit pauses only that habit, and every completed focus block is recorded. The Electron app gets both wrong.
