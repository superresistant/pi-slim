terminal (ex pi-slim) — Kitty tooling for aa on this desktop (Kitty, GNOME X11). The Pi extension (slim chrome, `index.ts`) was retired 2026-12-04 (aa/Pi separation).

`notify/` `gnome-notification-limit/` GNOME46 extension caps notification history at 10 with compact cards (Pi-window notifications and Kitty `pi_state`/`pi_session` vars retired 2026-11-01: agents run in aa, aa has its own feed)
`notify/bin/kitty-save-session` Kitty session save on change (`notify/bin/kitty_session_watcher.py`, kitty.conf `watcher`) and Ctrl+Shift+S: verified Pi panes restore as `pi --session FILE`
`clip/` `clipclean` cleans padded TUI copies in the clipboard (watch service retired 2026-11-08: 0 cleanings in a week, aa copies clean text); `kitty-paste` (Ctrl+V/right-click) cleans then sends one bracketed paste, images forward Ctrl+V to Pi; Rust port `clip/rs` (crate `clipclean`, no deps, golden parity via `clip/gen_golden.py`) for aa
`note/store.mjs` per-folder note storage (`~/.local/share/pi-notes/`: path, `.lock`, atomic writes, legacy merge), shared with aa's note view (harness-lab `rust/test_note.py` imports it); the Pi-runtime editor `note.mjs` was retired 2026-12-04
`open/kitty-open-file [--elsewhere] [--window ID] REF` opens path[:line[:col]] / file:// refs: text → `aa view` split next to window (editor `$VISUAL`/`$EDITOR`/micro when `aa` is not the program), images → `kitten icat` split, else or `--elsewhere` → xdg-open; Kitty `detect_url_regex` + `open-actions.conf` `protocol file` make paths clickable in shell windows; aa calls it for its file links
`ppp/ppp` fzf picker over session text; `pp` in `~/.bash_aliases`; both open via `bus open` (focus live agent, else aa wake); `pp update` asks pi-local via `bus ask --wait`

Tests: `npm test` (unit + real-Kitty/Xvfb watcher); `npm run test:helper` (Kitty layout restore); `tools/mutate.py` (named hand mutations, run under `mutants-slot --run`)
