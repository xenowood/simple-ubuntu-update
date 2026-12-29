"""Running and parsing sudo/apt commands for Simple Ubuntu Update. No GUI code here."""

import os
import re
import shutil
import subprocess

__version__ = "1.1.0"
APP_NAME = "Simple Ubuntu Update"
APP_ID = "io.github.xenowood.SimpleUbuntuUpdate"
ICON_NAME = "simple-ubuntu-update"
REPO_URL = "https://github.com/xenowood/simple-ubuntu-update"
COPYRIGHT = "© 2026 xenowood"
COMMENTS = "Update, upgrade and clean up Ubuntu with one click, and see every command as it runs."
CLAUDE_NOTE = ("The code was generated with the help of Claude (claude.ai), "
               "an AI assistant made by Anthropic.")
LICENSE_TEXT = """MIT License

Copyright (c) 2026 xenowood

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."""

STEPS = ("Update", "Upgrade", "Phased", "Autoremove", "Snaps")
REBOOT_FLAG = "/var/run/reboot-required"

# Headings under which apt lists packages that "apt upgrade" left behind.
# The first two are apt 3.x, the last two older releases.
NOT_UPGRADED_HEADINGS = (
    "Not upgrading yet due to phasing:",
    "Not upgrading:",
    "The following upgrades have been deferred due to phasing:",
    "The following packages have been kept back:",
)
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9+.\-]*(:[a-z0-9\-]+)?$")
ANSI_RE = re.compile(r"\x1b(\[[0-9;?]*[ -/]*[@-~]|[@-Z\\-_78])")
PROMPT = "[Y/n]"

APT_OPTIONS = [
    "-o", "APT::Color=0",
    "-o", "Apt::Cmd::Disable-Script-Warning=true",
    "-o", "Dpkg::Progress-Fancy=0",
    # Never stop at a config file question: keep the file that is on disk.
    "-o", "Dpkg::Options::=--force-confdef",
    "-o", "Dpkg::Options::=--force-confold",
]
ENVIRONMENT = ["LC_ALL=C.UTF-8", "DEBIAN_FRONTEND=noninteractive"]


def parse_not_upgraded(output):
    """Package names that "apt upgrade" reports as not upgraded."""
    packages, collecting = [], False
    for line in output.splitlines():
        if line.strip() in NOT_UPGRADED_HEADINGS and not line[:1].isspace():
            collecting = True
        elif collecting and line[:1].isspace():
            for word in line.split():
                if PACKAGE_RE.match(word) and word not in packages:
                    packages.append(word)
        else:
            collecting = False
    return packages


def parse_upgradable(output):
    """Package names from "apt list --upgradable"."""
    packages = []
    for line in output.splitlines():
        if "/" in line and "[upgradable from:" in line:
            name = line.split("/", 1)[0]
            if PACKAGE_RE.match(name) and name not in packages:
                packages.append(name)
    return packages


def parse_snap_updates(output):
    """Snap names from "snap refresh --list". Without updates it prints no table to stdout."""
    lines = output.splitlines()
    if not lines or lines[0].split()[:2] != ["Name", "Version"]:
        return []
    return [line.split()[0] for line in lines[1:] if line.strip()]


class AuthError(Exception):
    pass


class Workflow:
    """One run of update / upgrade / phased packages / autoremove / snap refresh.

    log(text, kind)     kind is "out", "cmd", "answer", "note" or "error"
    step(index, state)  state is "running", "waiting", "done", "skipped", "nothing" or "failed"
    ask(kind, packages) returns True to go on; only used in step-by-step mode
    """

    def __init__(self, log, step, ask, password="", needs_password=True,
                 sudo=("sudo",), query_env=None):
        self.log = log
        self.step = step
        self.ask = ask
        self.password = password
        self.needs_password = needs_password
        self.sudo = list(sudo)
        self.env = dict(os.environ, LC_ALL="C.UTF-8") if query_env is None else query_env
        self.busy = False       # True while a command that must not be interrupted runs

    # ------------------------------------------------------------ sudo

    def password_needed(self):
        """False if sudo runs commands for this user without a password."""
        result = subprocess.run(self.sudo + ["-k", "-n", "true"], stdin=subprocess.DEVNULL,
                                capture_output=True, env=self.env)
        return result.returncode != 0

    def check_password(self):
        """Raise AuthError if sudo rejects the password."""
        self.needs_password = self.password_needed()
        if not self.needs_password:
            return
        # stdin is closed after one line, so a wrong password cannot leave sudo waiting.
        result = subprocess.run(self.sudo + ["-k", "-S", "-p", "", "true"],
                                input=(self.password + "\n").encode(),
                                capture_output=True, env=self.env)
        if result.returncode != 0:
            message = result.stderr.decode(errors="replace").strip()
            raise AuthError(message or "sudo rejected the password.")

    # ------------------------------------------------------------ commands

    def query(self, args):
        """Run a command without sudo and return its output."""
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, env=self.env)
        return result.stdout.decode(errors="replace")

    def run(self, shown, command, answer="y"):
        """Run "command" with sudo, stream its output and answer apt's [Y/n] prompt.

        "shown" is the short form printed in the console. Returns (exit code, output).
        """
        self.log(f"$ {shown}", "cmd")
        # -k makes sudo read the password every time, so it is never left over for apt.
        args = list(self.sudo)
        if self.needs_password:
            args += ["-k", "-S", "-p", ""]
        args += ["env"] + ENVIRONMENT + command

        self.busy = True
        collected, line = [], ""
        try:
            process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, env=self.env,
                                       start_new_session=True)
            if self.needs_password:
                self._send(process, self.password)
            answered = False
            echo = None     # the terminal sudo provides repeats the answer on its own line
            fd = process.stdout.fileno()
            pending = b""
            while True:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                data = pending + chunk
                # Keep an incomplete UTF-8 character for the next read.
                try:
                    text, pending = data.decode(), b""
                except UnicodeDecodeError as error:
                    if error.start >= len(data) - 3:
                        text, pending = data[:error.start].decode(errors="replace"), data[error.start:]
                    else:
                        text, pending = data.decode(errors="replace"), b""
                parts = (line + text).split("\n")
                line = parts.pop()
                for part in parts:
                    if echo is not None and part.strip() == echo:
                        echo = None
                        continue
                    echo = None
                    self._emit(part, collected)
                    answered = False
                if PROMPT in line and not answered:
                    self._emit(line, collected)
                    line = ""
                    self._send(process, answer)
                    self.log(f"{answer}   (answered automatically)", "answer")
                    answered = True
                    echo = answer
            if line.strip():
                self._emit(line, collected)
            try:
                process.stdin.close()
            except OSError:
                pass
            code = process.wait()
        except OSError as error:
            self.log(str(error), "error")
            return 127, ""
        finally:
            self.busy = False
        if code != 0:
            self.log(f"Command failed with exit code {code}.", "error")
        return code, "\n".join(collected)

    @staticmethod
    def _send(process, text):
        try:
            process.stdin.write((text + "\n").encode())
            process.stdin.flush()
        except OSError:
            pass    # the process has already ended

    def _emit(self, raw, collected):
        clean = ANSI_RE.sub("", raw).rstrip("\r")
        clean = clean.rsplit("\r", 1)[-1]    # progress lines overwrite themselves
        if not clean.strip():
            return
        collected.append(clean)
        self.log(clean, "out")

    # ------------------------------------------------------------ workflow

    def execute(self, automatic):
        """Run the whole sequence. Returns a one line summary for the status bar."""
        apt = ["apt"] + APT_OPTIONS
        problems = []

        self.step(0, "running")
        code, _ = self.run("sudo apt update", apt + ["update"])
        if code != 0:
            self.step(0, "failed")
            return "apt update failed. See the console."
        self.step(0, "done")

        upgradable = parse_upgradable(self.query(["apt", "list", "--upgradable"]))
        not_upgraded = []
        if not upgradable:
            self.log("No upgrades available.", "note")
            self.step(1, "nothing")
            self.step(2, "nothing")
            if not automatic:
                self.step(3, "skipped")
                return self._snaps_without_apt_upgrades(problems)
        else:
            if not automatic:
                self.step(1, "waiting")
                if not self.ask("upgrade", upgradable):
                    for index in (1, 2, 3, 4):
                        self.step(index, "skipped")
                    return "Stopped before the upgrade. Nothing was installed."
            self.step(1, "running")
            code, output = self.run("sudo apt upgrade", apt + ["upgrade"], "y")
            if code != 0:
                self.step(1, "failed")
                return "apt upgrade failed. See the console."
            self.step(1, "done")
            not_upgraded = parse_not_upgraded(output)
            self._install_left_behind(apt, not_upgraded, automatic, problems)

        self.step(3, "running")
        code, _ = self.run("sudo apt autoremove", apt + ["autoremove"], "Y")
        self.step(3, "done" if code == 0 else "failed")
        if code != 0:
            problems.append("autoremove")
        self._refresh_snaps(problems)
        return self._summary("Finished.", problems)

    def _snaps_without_apt_upgrades(self, problems):
        """Step-by-step mode with nothing for apt to do: ask before refreshing snaps."""
        snaps = parse_snap_updates(self.query(["snap", "refresh", "--list"])) \
            if shutil.which("snap") else []
        if not snaps:
            self.step(4, "nothing")
            return self._summary("Your system is up to date.", problems)
        self.step(4, "waiting")
        if not self.ask("snaps", snaps):
            self.step(4, "skipped")
            return self._summary("No apt upgrades. Snaps were not refreshed.", problems)
        self._refresh_snaps(problems)
        return self._summary("Finished.", problems)

    def _refresh_snaps(self, problems):
        if not shutil.which("snap"):
            self.log("snap is not installed, so there is nothing to refresh.", "note")
            self.step(4, "skipped")
            return
        self.step(4, "running")
        code, _ = self.run("sudo snap refresh", ["snap", "refresh"])
        self.step(4, "done" if code == 0 else "failed")
        if code != 0:
            problems.append("snap refresh")

    def _install_left_behind(self, apt, packages, automatic, problems):
        held = set(self.query(["apt-mark", "showhold"]).split())
        for name in [p for p in packages if p in held]:
            self.log(f"{name} is on hold, so it is left alone.", "note")
        packages = [p for p in packages if p not in held]
        if not packages:
            self.step(2, "nothing")
            return
        if not automatic:
            self.step(2, "waiting")
            if not self.ask("phased", packages):
                self.step(2, "skipped")
                return
        self.step(2, "running")
        # Remember which were installed automatically, so autoremove can still clean them up.
        automatic_before = self.query(["apt-mark", "showauto"] + packages).split()
        shown = "sudo apt install --only-upgrade " + " ".join(packages)
        # --no-remove: stop instead of removing other packages to make room.
        code, _ = self.run(shown, apt + ["install", "--only-upgrade", "--no-remove"] + packages, "y")
        if automatic_before:
            automatic_after = set(self.query(["apt-mark", "showauto"] + automatic_before).split())
            changed = [p for p in automatic_before if p not in automatic_after]
            if changed:
                self.run("sudo apt-mark auto " + " ".join(changed), ["apt-mark", "auto"] + changed)
        self.step(2, "done" if code == 0 else "failed")
        if code != 0:
            problems.append("phased packages")

    @staticmethod
    def _summary(text, problems):
        if problems:
            text = f"Finished with problems in: {', '.join(problems)}. See the console."
        restart = "Restart required." if os.path.exists(REBOOT_FLAG) else "No restart needed."
        return f"{text} {restart}"
