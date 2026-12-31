from django.test import Client, TestCase, override_settings

KEY = ":".join(["AB"] * 32)


class AndroidAppTests(TestCase):
    def test_asset_links_are_public_and_name_the_app(self):
        with override_settings(ANDROID_CERT_SHA256=[KEY]):
            page = Client().get("/.well-known/assetlinks.json")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page["Content-Type"], "application/json")
        target = page.json()[0]["target"]
        self.assertEqual(target["package_name"], "net.newsoftplc.learnapp")
        self.assertEqual(target["sha256_cert_fingerprints"], [KEY])

    def test_no_key_claims_nothing(self):
        with override_settings(ANDROID_CERT_SHA256=[]):
            self.assertEqual(Client().get("/.well-known/assetlinks.json").json(), [])

    def test_pages_google_play_needs_open_without_an_account(self):
        for path, words in (
            ("/privacy/", "Privacy notice"),
            ("/account-deletion/", "Delete my Learn App account"),
        ):
            self.assertContains(Client().get(path), words)
        self.assertNotContains(Client().get("/login/"), "/account-deletion/")
