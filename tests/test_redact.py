from __future__ import annotations

import unittest

from nudge.redact import MASK, redact


class RedactTest(unittest.TestCase):
    def test_provider_keys_and_tokens_are_masked(self) -> None:
        samples = [
            "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
            "sk-or-v1-0123456789abcdef0123",
            "ghp_0123456789abcdefghijABCDEFGHIJ",
            "glpat-abcdefghij0123456789",
            "AKIAABCDEFGHIJKLMNOP",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N",
        ]
        for secret in samples:
            with self.subTest(secret=secret[:8]):
                self.assertEqual(redact(f"key {secret} end"), f"key {MASK} end")

    def test_other_services_and_authorization_headers_are_masked(self) -> None:
        # Joined here: a hosting service would take the whole text for a leaked key.
        samples = [
            "sk_" + "live_0123456789abcdef",
            "AIza" + "0123456789abcdefghijABCDEFGHIJ01234",
            "xoxb" + "-0123456789-abcdefghij",
        ]
        for secret in samples:
            with self.subTest(secret=secret[:5]):
                self.assertEqual(redact(f"key {secret} end"), f"key {MASK} end")
        self.assertEqual(
            redact("curl -H 'Authorization: Bearer 3f9a0c1d2e4b5a69'"),
            f"curl -H 'Authorization: Bearer {MASK}'",
        )

    def test_only_the_value_of_a_secret_assignment_is_masked(self) -> None:
        self.assertEqual(redact("password=hunter22"), f"password={MASK}")
        self.assertEqual(redact('API_KEY: "abcd1234"'), f'API_KEY: "{MASK}"')

    def test_passwords_are_masked_however_they_are_written(self) -> None:
        secret = "Uydurma-48x"
        samples = [
            f"Parola: {secret}",
            f"ŞİFRE = {secret}",
            f"SIFRE={secret}",
            f"s\u0327ifre: {secret}",
            f"Veritabanı şifresi = {secret}",
            f"**Parola:** {secret}",
            f"**Şifre**: `{secret}`",
            f'{{"password": "{secret}"}}',
            f"DB_PASSWORD={secret}",
            f"dbPassword: {secret}",
            f"pass: {secret}",
            f"şifre (test ortamı): {secret}",
            f"şifre -> {secret}",
            f"parola {secret}",
            f"Şifreniz: {secret}",
            f"parolanız = {secret}",
            f"şifren: {secret}",
            f"password is {secret}",
            f"Parola:\n- {secret}",
            f"API anahtarı: {secret}",
            f"parola: '{secret} ve devamı'",
            f"| Parola | {secret} |",
            f"| Ad | Şifre | Not |\n|---|---|---|\n| demo | {secret} | test |",
        ]
        for sample in samples:
            with self.subTest(sample):
                masked = redact(sample)
                self.assertNotIn(secret, masked)
                self.assertNotIn("devamı", masked)
                self.assertIn(MASK, masked)
                self.assertEqual(redact(masked), masked)

    def test_only_the_secret_column_of_a_table_is_masked(self) -> None:
        table = "| Ad | Şifre |\n|---|---|\n| demo | abc123 |\n\n| Ad | Not |\n|---|---|\n| a | b |"

        self.assertEqual(redact(table), table.replace("abc123", MASK))

    def test_credentials_in_urls_are_masked(self) -> None:
        self.assertEqual(
            redact("postgres://admin:s3cret@db:5432/app"), f"postgres://{MASK}@db:5432/app"
        )

    def test_private_key_block_is_masked(self) -> None:
        block = "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----"
        self.assertEqual(redact(block), MASK)

    def test_ordinary_text_is_unchanged(self) -> None:
        texts = [
            "Commit the logback fix and ask Ayşe about the token refresh design.",
            "- [ ] Parola sıfırlama ekranını düzelt",
            "Şifreleme yöntemini seç: AES",
            "Şifre politikası 90 gün, kullanıcıya hatırlatılacak.",
            "Total tokens: 167000",
            "Bearer authentication-and-authorization notları",
            "The password is written down elsewhere.",
            "pass-through modu, compass: kuzey",
            "| Konu | Sonuç |\n|---|---|\n| Yedekleme | Çalışıyor |",
        ]
        for text in texts:
            with self.subTest(text):
                self.assertEqual(redact(text), text)


if __name__ == "__main__":
    unittest.main()
