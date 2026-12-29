# Simple Ubuntu Update 1.1.0

- New step 5: `sudo snap refresh`, after autoremove.
- In step-by-step mode with no apt upgrades, the app asks before refreshing snaps.

## 1.0.0

First release.

- One-click update, upgrade and autoremove.
- Step-by-step mode that asks before installing.
- Detects packages that `apt upgrade` left behind (phased updates) and installs them.
- Built-in console showing every command and its output.
