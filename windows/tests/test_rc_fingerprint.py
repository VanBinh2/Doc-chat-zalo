import unittest
from app.services.windows_listener import notification_fingerprint

class FingerprintTests(unittest.TestCase):
    def test_changed_content(self):
        self.assertNotEqual(notification_fingerprint("Zalo", "Group", "A"), notification_fingerprint("Zalo", "Group", "B"))
    def test_stable_content(self):
        self.assertEqual(notification_fingerprint("Zalo", "Group", "A"), notification_fingerprint("Zalo", "Group", "A"))
