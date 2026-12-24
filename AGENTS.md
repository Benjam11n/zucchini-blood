# Zucchini Blood

Use the pinned Blood toolchain: from this checkout, `export PATH="$PWD/.tools/bin:$PATH"`. Consult `blood guide` and `blood show` for the installed APIs.

Keep `rules/` pure where possible and pass in the day and time. It and `store/` never use `app/`, `screens/` or `kit/`, except for the `Icon` names. Save changes before replacing what is on screen. Draw from the state without doing I/O. Never point tests or experiments at the installed Zucchini database, or at the one in `~/Library/Application Support/Zucchini Blood`: use `--data`.

In a container, call `v.on_click` and `v.describe` before drawing its children: they apply to the node declared last.

Mark what other files use `pub` and the rest `priv`. A card hands its body the palette for drawing in it: call it `p` too, so that nothing inside is drawn with the colors of the page. That is why `blood-lint.json` allows `shadowed_param`; do not shadow anything else. It allows `silent_catch` for the three places that turn any failure into a message to the user: `main`, `update` and `App.manage_data`. Elsewhere, name the failures.

Run `blood test` while iterating, then `blood check`, `blood lint zucchini` and `./build-mac.sh`. Verify UI changes in Zucchini Blood, bundle ID `local.zucchini.blood`. The installed Zucchini app is a separate product.
