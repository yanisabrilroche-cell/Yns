"""Alertes Telegram / e-mail et bouton d'arrêt d'urgence Telegram."""
from __future__ import annotations

import json
import logging
import smtplib
from email.message import EmailMessage
from typing import Callable

import httpx

log = logging.getLogger(__name__)

KILL_CALLBACK = "KILL_SWITCH"
EMERGENCY_KEYBOARD = {"inline_keyboard": [[{"text": "🛑 ARRÊT D'URGENCE", "callback_data": KILL_CALLBACK}]]}


class Notifier:
    def __init__(self, settings, http: httpx.Client | None = None, smtp_factory: Callable = smtplib.SMTP):
        self.s = settings
        self.http = http or httpx.Client(timeout=15)
        self.smtp_factory = smtp_factory
        self._offset = 0

    @property
    def telegram_on(self) -> bool:
        return bool(self.s.telegram_bot_token and self.s.telegram_chat_id)

    @property
    def email_on(self) -> bool:
        return bool(self.s.smtp_host and self.s.email_to and self.s.email_from)

    def _tg(self, method: str, **payload) -> dict:
        url = f"https://api.telegram.org/bot{self.s.telegram_bot_token}/{method}"
        r = self.http.post(url, json=payload)
        r.raise_for_status()
        return r.json()

    def send(self, text: str, subject: str = "Bot de trading (démo)", with_kill_button: bool = True) -> None:
        """Envoie sur tous les canaux configurés ; n'échoue jamais."""
        if self.telegram_on:
            try:
                payload = {"chat_id": self.s.telegram_chat_id, "text": text[:4000]}
                if with_kill_button:
                    payload["reply_markup"] = EMERGENCY_KEYBOARD
                self._tg("sendMessage", **payload)
            except Exception as exc:
                log.warning("Telegram : %s", exc)
        if self.email_on:
            try:
                msg = EmailMessage()
                msg["Subject"], msg["From"], msg["To"] = subject, self.s.email_from, self.s.email_to
                msg.set_content(text)
                with self.smtp_factory(self.s.smtp_host, self.s.smtp_port, timeout=15) as smtp:
                    smtp.starttls()
                    if self.s.smtp_user:
                        smtp.login(self.s.smtp_user, self.s.smtp_password)
                    smtp.send_message(msg)
            except Exception as exc:
                log.warning("E-mail : %s", exc)
        if not (self.telegram_on or self.email_on):
            log.info("ALERTE : %s", text)

    def poll_commands(self) -> list[str]:
        """Lit les mises à jour Telegram et renvoie les commandes du chat autorisé.

        Seul TELEGRAM_CHAT_ID est écouté : tout autre expéditeur est ignoré.
        Renvoie des commandes normalisées : "kill", "status", "resume".
        """
        if not self.telegram_on:
            return []
        try:
            data = self._tg("getUpdates", offset=self._offset, timeout=0,
                            allowed_updates=["message", "callback_query"])
        except Exception as exc:
            log.warning("Telegram getUpdates : %s", exc)
            return []
        cmds = []
        for upd in data.get("result", []):
            self._offset = max(self._offset, upd["update_id"] + 1)
            if cq := upd.get("callback_query"):
                chat = str((cq.get("message") or {}).get("chat", {}).get("id", ""))
                if chat == str(self.s.telegram_chat_id) and cq.get("data") == KILL_CALLBACK:
                    cmds.append("kill")
                    try:
                        self._tg("answerCallbackQuery", callback_query_id=cq["id"], text="Arrêt d'urgence activé")
                    except Exception:
                        pass
            elif msg := upd.get("message"):
                if str(msg.get("chat", {}).get("id", "")) != str(self.s.telegram_chat_id):
                    continue
                text = (msg.get("text") or "").strip().lower()
                if text in ("/stop", "/kill", "/arret"):
                    cmds.append("kill")
                elif text == "/status":
                    cmds.append("status")
                elif text in ("/resume", "/reprendre"):
                    cmds.append("resume")
        return cmds


def fmt(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str)
