# Zucchini Blood

A local macOS prototype of Zucchini, built with Blood 0.0.19, its native UI toolkit and sql.sqlite. The app tracks daily habits. Type a name and press Return or click Add habit. Toggle the row to complete or undo it.

## Run

On this machine the pinned compiler is installed under the ignored .tools directory. A fresh checkout needs Blood 0.0.19 on PATH and Xcode Command Line Tools.

```sh
export PATH="$PWD/.tools/bin:$PATH"
blood pkg fetch
blood test
blood check
blood lint
./build-mac.sh
open "Zucchini Blood.app"
```

The build script creates an ad hoc signed development bundle for local testing. Quit the app before rebuilding. The app keeps its own SQLite database under `~/Library/Application Support/Zucchini Blood/prototype.sqlite`. Use disposable data. The schema is experimental and the app never opens or imports the Electron database.

## Behavior

The current streak includes a preview for today when every daily habit is complete. Unchecking a habit removes that preview. Past days are replayed against the habits that existed on each day. Every seventh and thirtieth completion in a streak earns a freeze, with both awards on day 210. A missed day spends one available freeze on an active streak before it can reset. The app checks the local date every 30 seconds and before changes.

## Scope

The prototype supports creating daily habits and toggling completion. Editing, archiving, other schedules, excused-day controls, history, focus, reminders, backups, updates and migration of existing data are future work. Windows support has not been tested. Before importing real data, test migration and round trips against copies of historical databases and compare outputs with the Electron implementation.
