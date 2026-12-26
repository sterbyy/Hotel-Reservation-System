"""Configure a local mail account without printing or sending its credentials to chat."""
import getpass
import smtplib
import ssl
from pathlib import Path

from dotenv import set_key
from email_validator import EmailNotValidError, validate_email

from app.config import Settings
from app.emailing import EmailContent, SmtpEmailSender

GMAIL = "smtp.gmail.com"


def normalize_google_password(value: str) -> str:
    return "".join(c for c in value if not c.isspace() and c not in "\u200b\ufeff")


def ask_address(prompt: str, default: str | None = None) -> str:
    while True:
        value = input(prompt).strip() or default or ""
        try:
            return validate_email(value, check_deliverability=False).normalized
        except EmailNotValidError:
            print("Нужен полный адрес, например name@gmail.com. Название пароля приложения сюда не подходит.")


def ask_password(gmail: bool) -> str:
    while True:
        password = getpass.getpass("Пароль приложения (ввод скрыт, Enter для выхода): ")
        if not password.strip():
            raise SystemExit("Файл не изменён.")
        if not gmail:
            return password
        password = normalize_google_password(password)
        if len(password) != 16:
            print(f"Получено символов без пробелов: {len(password)}. Нужно 16. Попробуйте ещё раз.")
        elif not password.isascii() or not password.isalnum():
            print("Проверьте английскую раскладку и лишние знаки.")
        else:
            return password


def try_login(path: Path, values: dict[str, str], ports: list[str]) -> SmtpEmailSender | None:
    """Return a sender that has logged in, or None when the server rejected the credentials."""
    for port in ports:
        values["smtp_port"] = port
        sender = SmtpEmailSender(Settings(_env_file=path, **values))
        print(f"Проверяю вход через SMTP, порт {port}…")
        try:
            with sender.connect():
                return sender
        except smtplib.SMTPAuthenticationError as error:
            print(f"Сервер отклонил вход для {values['smtp_user']} (SMTP {error.smtp_code}).")
            return None
        except ssl.SSLCertVerificationError:
            raise SystemExit("Не удалось проверить сертификат сервера. Файл не изменён.") from None
        except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError) as error:
            print(f"Соединение прервано ({type(error).__name__}).")
        except (OSError, ValueError) as error:
            raise SystemExit(
                f"Ошибка {type(error).__name__}, SMTP {getattr(error, 'smtp_code', '-')}. Файл не изменён."
            ) from None
    raise SystemExit("Сервер не ответил. Файл не изменён.")


def main():
    path = Path(__file__).resolve().parent / ".env"
    if not path.is_file():
        raise SystemExit("Сначала создайте .env по .env.example и задайте DATABASE_URL.")
    current = Settings(_env_file=path)
    default_host = current.smtp_host or GMAIL
    host = (input(f"SMTP-сервер [Enter = {default_host}]: ").strip() or default_host).lower()
    gmail = host == GMAIL
    if gmail:
        ports = ["465", "587"]
    else:
        port = input("Порт, 587 или 465 [Enter = 587]: ").strip() or "587"
        if port not in ("587", "465"):
            raise SystemExit("Укажите порт 587 либо 465.")
        ports = [port]

    default_address = current.smtp_from_email
    while True:
        hint = f" [Enter = {default_address}]" if default_address else ""
        address = ask_address(f"Адрес отправителя{hint}: ", default_address)
        user = address if gmail else input("Логин [Enter = адрес]: ").strip() or address
        values = dict(smtp_host=host, smtp_user=user, smtp_password=ask_password(gmail),
                      smtp_from_email=address, smtp_use_tls="true")
        sender = try_login(path, values, ports)
        if sender is not None:
            break
        if gmail:
            print("Адрес должен быть тем аккаунтом Google, в котором создан пароль приложения.")
            print("Проверьте адрес по буквам или создайте новый пароль: https://myaccount.google.com/apppasswords")
        default_address = address
        print("Попробуйте ещё раз.\n")

    for key, value in values.items():
        set_key(str(path), key.upper(), value)
    print("Вход выполнен. Настройки записаны в .env.")

    recipient = input("Куда отправить тестовое письмо [Enter = не отправлять]: ").strip()
    if recipient:
        text = "Почта системы бронирования «Морской бриз» настроена."
        sent = sender.send(EmailContent(recipient, "Проверка почты — Морской бриз", text, f"<p>{text}</p>", "test", 0))
        print("Письмо принято сервером. Проверьте входящие и спам." if sent else "Письмо не отправлено.")
    print("Перезапустите API.")


if __name__ == "__main__":
    main()
