"""Optional alert delivery. Without configuration alerts remain in the dashboard."""
import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage


def deliver(message):
    token, chat = os.getenv('TELEGRAM_BOT_TOKEN'), os.getenv('TELEGRAM_CHAT_ID')
    if token and chat:
        body = json.dumps({'chat_id': chat, 'text': message}).encode()
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', data=body,
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as response:
            if not json.load(response).get('ok'):
                raise RuntimeError('Telegram delivery failed')
        return 'telegram'
    host, sender, recipient = os.getenv('SMTP_HOST'), os.getenv('ALERT_FROM'), os.getenv('ALERT_TO')
    if host and sender and recipient:
        mail = EmailMessage()
        mail['Subject'] = 'FloodWatch prototype alert'
        mail['From'], mail['To'] = sender, recipient
        mail.set_content(message)
        with smtplib.SMTP(host, int(os.getenv('SMTP_PORT', '25')), timeout=15) as smtp:
            if os.getenv('SMTP_USER'):
                smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
            smtp.send_message(mail)
        return 'email'
    return 'dashboard only'
