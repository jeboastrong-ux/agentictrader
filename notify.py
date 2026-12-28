import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv
load_dotenv()

def send(subject, body):
    host = os.getenv("SMTP_HOST")
    required = [host, os.getenv("EMAIL_FROM"), os.getenv("EMAIL_TO")]
    if not all(required):
        return False, "Email not configured"
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ["EMAIL_FROM"], os.environ["EMAIL_TO"]
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
            s.starttls()
            user, password = os.getenv("SMTP_USERNAME"), os.getenv("SMTP_PASSWORD")
            if user and password: s.login(user, password)
            s.send_message(msg)
        return True, "Sent"
    except Exception as e:
        return False, str(e)
