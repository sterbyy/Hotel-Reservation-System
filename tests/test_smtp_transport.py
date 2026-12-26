"""Local SMTP transport test. No network connection to an external provider."""
from email import policy
from email.parser import BytesParser
from socketserver import StreamRequestHandler, TCPServer
from threading import Thread

from app.emailing import SmtpEmailSender


class Mailbox(StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        self.wfile.write(b"220 localhost ready\r\n")
        while line := self.rfile.readline():
            verb = line.split()[0].upper()
            if verb == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            if verb == b"RCPT":
                self.server.recipients.append(line.strip().lower())
            if verb == b"DATA":
                self.wfile.write(b"354 go ahead\r\n")
                data = []
                while chunk := self.rfile.readline():
                    if chunk == b".\r\n":
                        break
                    data.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                self.server.messages.append(BytesParser(policy=policy.default).parsebytes(b"".join(data)))
            self.wfile.write(b"250 OK\r\n")


def test_guest_receives_exact_downloadable_pdf(client, room_id, postgres):
    with TCPServer(("127.0.0.1", 0), Mailbox) as server:
        server.messages = []
        server.recipients = []
        settings = postgres[1].model_copy(update={
            "smtp_host": "127.0.0.1", "smtp_port": server.server_address[1],
            "smtp_use_tls": False, "smtp_from_email": "hotel@example.org",
        })
        client.app.state.booking_service.email_service.sender = SmtpEmailSender(settings)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            booking = client.post("/api/bookings", json={
                "room_id": room_id, "check_in": "2030-06-10", "check_out": "2030-06-13",
                "guests": 2, "email": "guest+hotel@example.com",
            }).json()
            assert booking["confirmation_email_sent"]
            url = f"/api/bookings/{booking['id']}"
            headers = {"X-Booking-Access-Token": booking["access_token"]}
            for _ in range(2):
                result = client.post(url + "/payment", headers=headers, json={"outcome": "SUCCEEDED"})
                assert result.json()["receipt_email_sent"]
            pdf = client.get(url + "/receipt", headers=headers).content
            assert pdf.startswith(b"%PDF")
            assert server.recipients == [b"rcpt to:<guest+hotel@example.com>"] * 2
            confirmation, receipt = server.messages
            assert not list(confirmation.iter_attachments())
            assert receipt["To"] == "guest+hotel@example.com"
            assert receipt["Date"] and receipt["Message-ID"] != confirmation["Message-ID"]
            attachment, = receipt.iter_attachments()
            assert attachment.get_content_type() == "application/pdf"
            assert attachment.get_payload(decode=True) == pdf
        finally:
            server.shutdown()
            worker.join()
