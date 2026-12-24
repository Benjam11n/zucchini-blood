# Zucchini Blood

Use the pinned Blood toolchain: from this checkout, `export PATH="$PWD/.tools/bin:$PATH"`. Consult `blood guide` and `blood show` for the installed APIs.

Keep `rules/` pure where possible and pass in the day and time. It and `store/` never use `app/`, `screens/` or `kit/`, except for the `Icon` names. Save changes before replacing what is on screen. Draw from the state without doing I/O. Never point tests or experiments at the installed Zucchini database, or at the one in `~/Library/Application Support/Zucchini Blood`: use `--data`.

In a container, call `v.on_click` and `v.describe` before drawing its children: they apply to the node declared last.

Mark what other files use `pub` and the rest `priv`. A card hands its body the palette for drawing in it: call it `p` too, so that nothing inside is drawn with the colors of the page. That is why `blood-lint.json` allows `shadowed_param`; do not shadow anything else. It allows `silent_catch` for the three places that turn any failure into a message to the user: `main`, `update` and `App.manage_data`. Elsewhere, name the failures.

Run `blood test` while iterating, then `blood check`, `blood lint zucchini` and `./build-mac.sh`. Verify UI changes in Zucchini Blood, bundle ID `local.zucchini.blood`. The installed Zucchini app is a separate product.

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

## Fonts

`tools/build_fonts.py` makes the text faces from DM Sans and the icon face from Lucide. Both licenses allow that and are in `assets/fonts`. Do not use Satoshi, the Electron app's font: its license forbids changing the files and sharing them.

## Differences from the Electron app

- The text is in DM Sans instead of Satoshi.
- macOS only. Windows has not been tried.
- There is no updater. The Electron app's only works on Windows.
- Restoring and clearing data take effect at once, without a restart.
- The year in History opens at the chosen day instead of in January.
- Pausing a habit pauses only that habit, and every completed focus block is recorded. The Electron app gets both wrong.
