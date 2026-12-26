"""The mail wizard with scripted input. No network and no real .env."""
import smtplib
from contextlib import contextmanager

import setup_mail
from dotenv import dotenv_values


def test_wizard_retries_with_another_address_and_sends_a_test(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text(
        "DATABASE_URL=postgresql+psycopg://u:p@127.0.0.1/hotel\n"
        "SMTP_HOST=smtp.gmail.com\nSMTP_USER=wrong@example.com\nSMTP_FROM_EMAIL=wrong@example.com\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(setup_mail, "__file__", str(tmp_path / "setup_mail.py"))
    answers = iter(["", "", "Label_Only", "right@example.com", "guest@example.com"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    monkeypatch.setattr(setup_mail.getpass, "getpass", lambda _prompt: "abcd efgh ijkl mnop")
    sent = []

    @contextmanager
    def connect(sender):
        if sender.user != "right@example.com":
            raise smtplib.SMTPAuthenticationError(535, b"rejected")
        yield None

    monkeypatch.setattr(setup_mail.SmtpEmailSender, "connect", connect)
    monkeypatch.setattr(setup_mail.SmtpEmailSender, "send", lambda _s, content: sent.append(content) or True)
    setup_mail.main()

    saved = dotenv_values(env)
    assert saved["SMTP_USER"] == saved["SMTP_FROM_EMAIL"] == "right@example.com"
    assert saved["SMTP_PASSWORD"] == "abcdefghijklmnop"
    assert saved["DATABASE_URL"].endswith("/hotel")
    assert [content.recipient for content in sent] == ["guest@example.com"]
    assert "abcdefghijklmnop" not in capsys.readouterr().out
