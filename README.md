# Zucchini Blood

[Zucchini](https://github.com/Benjam11n/zucchini), written in [Blood](https://blood-lang.org).

## Compared with Zucchini

| | Zucchini (Electron) | Zucchini Blood |
|---|---|---|
| Zipped size | 124 MB | **5 MB** |
| Launch | 741 ms | **341 ms** |
| Memory, idle | 233 MB | **about 90 MB** |
| Memory, focus timer running | 348 MB | **231 MB** |
| CPU, idle | 0.29% | 0.2–0.3% |
| CPU, focus timer running | **1.6%** | about 5% |
| Wakeups per second, idle | 3 | **1–2** |
| Wakeups per second, focus timer running | **43** | 62 |
| Load the weekly review, 5 years of data | 28.6 ms | **9.8 ms** |
| Platforms | macOS, Windows | macOS |

Measured in December 2026 on an M3 Pro Mac, using release builds with the same demo data. CPU is a share of one core.

- Launch times are for an app that was opened recently. The first launch after a restart is slower.
- Blood's CPU with the timer running is approximate: runs ranged from 4.7% to 11.7%. Its UI toolkit wakes about 60 times a second while the Focus Widget is showing.
- Blood's idle figures come from short checks on the finished build. The rest were measured just before a final cleanup and not repeated.
- Weekly review times cover loading the data, not drawing the page.

## License

[MIT](LICENSE). The fonts and icons in `assets/fonts` keep their own licenses, which are in that folder.
