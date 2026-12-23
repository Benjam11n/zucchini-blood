# Zucchini Blood

Use the pinned Blood toolchain: from this checkout, `export PATH="$PWD/.tools/bin:$PATH"`. Consult `blood guide` and `blood show` for the installed APIs.

Keep the rules at the root pure where possible and pass in the day and time. Save changes before replacing what is on screen. Draw from the state without doing I/O. Never point tests or experiments at the installed Zucchini database, or at the one in `~/Library/Application Support/Zucchini Blood`: use `--data`.

In a container, call `v.on_click` and `v.describe` before drawing its children: they apply to the node declared last.

Run `blood test` while iterating, then `blood check`, `blood lint` and `./build-mac.sh`. Verify UI changes in Zucchini Blood, bundle ID `local.zucchini.blood`. The installed Zucchini app is a separate product.
