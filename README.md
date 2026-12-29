# Simple Ubuntu Update

A small GTK 4 app for Ubuntu 26.04 (Wayland) that updates your system and shows every command in a built-in console.

<p align="center">
  <img src="docs/screenshot.png" alt="Simple Ubuntu Update after a finished run" width="860">
</p>
<p align="center"><em>Captured on an Ubuntu 26.04 test system with sample packages.</em></p>

## What it does

| Button | Behaviour |
|--------|-----------|
| **Update everything** | Asks for your password once, then runs update, upgrade, installs what upgrade left behind, autoremove and snap refresh. No further questions. |
| **Check for updates** | Runs update. If there are upgrades it asks before `apt upgrade`, asks again before installing held back packages, then runs autoremove and snap refresh. If apt has nothing to upgrade but snaps do, it asks before `snap refresh`. **Not now** stops the run without installing anything. |

The commands:

```bash
sudo apt update
sudo apt upgrade                          # answered "y"
sudo apt install --only-upgrade <pkgs>    # only if apt left packages behind
sudo apt autoremove                       # answered "Y"
sudo snap refresh                         # skipped if snap is not installed
```

## Packages left behind

The app reads the lists under `Not upgrading yet due to phasing:` and `Not upgrading:` in the output of
`sudo apt upgrade` and installs those packages by name.

- **Phased updates** are rolled out to a share of machines at a time, so that a faulty update can be stopped
  early. Installing them right away skips that protection. Use **Check for updates** and press **Skip** if you
  would rather wait.
- Packages you put on hold (`apt-mark hold`) are left alone.
- `--no-remove` is used: if installing would remove other packages, apt stops and nothing is removed.
- Packages that were installed automatically stay marked that way, so autoremove can still clean them up.

## Other behaviour worth knowing

- The console shows the short command. The app also passes `DEBIAN_FRONTEND=noninteractive`, `LC_ALL=C.UTF-8`
  (so the output can be read reliably, in English) and dpkg options that **keep your existing configuration
  files** when a package ships a new version.
- `apt autoremove` is confirmed automatically, in both modes.
- Your password is passed to `sudo` through its standard input. It is not written to disk or to the console.
- The window cannot be closed while a command is running.

## Install

```bash
sudo apt install ./simple-ubuntu-update_1.1.0_all.deb
```

Start **Simple Ubuntu Update** from the app grid, or run `simple-ubuntu-update`.

## Build and test

```bash
./build-deb.sh
python3 -m unittest discover -s tests
```

Run from source: `python3 src/simple_ubuntu_update.py`

## Credits

The code was generated with the help of [Claude](https://claude.ai), an AI assistant made by Anthropic.
See [CLAUDE.md](CLAUDE.md).

## License

Released under the [MIT License](LICENSE).
