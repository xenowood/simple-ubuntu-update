# CLAUDE.md

This project was created and tested with the help of Claude (claude.ai), an AI
assistant made by Anthropic.

## What Claude did

- Designed the user interface with the project owner: a mockup first, the build after approval.
- Wrote the application code, icon, desktop entry, Debian packaging, tests and documentation.

## How it was tested

In an Ubuntu 26.04 chroot (apt 3.2.0, sudo-rs 0.2.13, GTK 4.22) with a local test repository containing a
normal, a phased, a held and an orphaned package:

- Full runs with sudo-rs, with classic sudo (`sudo.ws`) and with NOPASSWD, plus a wrong password.
- The step-by-step flow and the About window, driven by a script under Xvfb.
- Start-up of the installed `.deb` on a headless Weston (Wayland) compositor.
- Unit tests for the output parsers in `tests/`.
- Step 5 (snaps) was run against a stand-in `snap` script, because snapd cannot run in the chroot.

Not tested: a real GNOME desktop, real Ubuntu mirrors, clicking by hand, declining the dialogs, closing the
window during a run, a config file conflict and the "Restart required" message.

## Notes for working on this code

- `src/simple_ubuntu_update_core.py` has no GUI imports. Keep logic there.
- The parsers depend on apt's English output; `LC_ALL=C.UTF-8` must stay.
- The version is in `packaging/control` and `__version__`; `build-deb.sh` checks that they match.
- For UI changes, show the owner a mockup first.
