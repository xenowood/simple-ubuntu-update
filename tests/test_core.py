import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import simple_ubuntu_update_core as core  # noqa: E402

# Layout printed by apt 3.2.0 on Ubuntu 26.04.
APT3 = """Calculating upgrade...
Upgrading:
  t-normal

Not upgrading yet due to phasing:
  libfprint-2-2  libfprint-2-tod1
  libbsd0:i386

Not upgrading:
  t-held

Summary:
  Upgrading: 1, Installing: 0, Removing: 0, Not Upgrading: 4
"""

OLD = """The following upgrades have been deferred due to phasing:
  file-roller libbsd0
The following packages will be upgraded:
  curl
1 upgraded, 0 newly installed, 0 to remove and 2 not upgraded.
"""


class ParseTests(unittest.TestCase):
    def test_apt3(self):
        self.assertEqual(core.parse_not_upgraded(APT3),
                         ["libfprint-2-2", "libfprint-2-tod1", "libbsd0:i386", "t-held"])

    def test_older_apt(self):
        self.assertEqual(core.parse_not_upgraded(OLD), ["file-roller", "libbsd0"])

    def test_nothing_left_behind(self):
        self.assertEqual(core.parse_not_upgraded("Upgrading:\n  curl\n"), [])

    def test_options_are_never_taken_for_packages(self):
        self.assertEqual(core.parse_not_upgraded("Not upgrading:\n  --force-yes ok\n"), ["ok"])

    def test_upgradable(self):
        text = "Listing...\ncurl/resolute 8.1 amd64 [upgradable from: 8.0]\n"
        self.assertEqual(core.parse_upgradable(text), ["curl"])

    def test_snap_updates(self):
        table = "Name     Version  Rev   Size\nfirefox  140.0    6000  250MB\n"
        self.assertEqual(core.parse_snap_updates(table), ["firefox"])
        self.assertEqual(core.parse_snap_updates(""), [])
        self.assertEqual(core.parse_snap_updates("All snaps up to date.\n"), [])


if __name__ == "__main__":
    unittest.main()
