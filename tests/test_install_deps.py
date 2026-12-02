# -*- coding: utf-8 -*-
"""כל חבילה ב-requirements.txt חייבת להופיע ב-install.MODULES, אחרת install.bat
מדווח "הכול מותקן" על סביבה שחסרה בה ספרייה (כך קרה עם cryptography)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import install  # noqa: E402


class InstallModulesMatchRequirements(unittest.TestCase):
    def test_every_requirement_is_checked(self):
        with open(os.path.join(HERE, "requirements.txt"), encoding="utf-8") as f:
            reqs = {re.split(r"[<>=!~\[; ]", ln.strip(), 1)[0].lower()
                    for ln in f if ln.strip() and not ln.startswith("#")}
        checked = {pkg.lower() for pkg, _ in install.MODULES}
        self.assertEqual(reqs - checked, set(), "חסר ב-install.MODULES")


if __name__ == "__main__":
    unittest.main()
