from __future__ import annotations

import copy
from collections.abc import Callable, Mapping, Sequence
from typing import Any


class NotificationValidationError(ValueError):
    """Raised when a notification payload or dispatcher configuration is invalid."""


class UnsupportedChannelError(ValueError):
    """Raised when dispatching to an unsupported notification channel."""


class DeliveryError(RuntimeError):
    """Raised when a channel handler fails to deliver a notification."""


class NotificationDispatcher:
    """Monolithic dispatcher containing duplicated channel validation and delivery branches."""

    def __init__(
        self,
        handlers: Mapping[str, Callable[[dict[str, Any]], dict[str, Any]]] | None = None,
    ) -> None:
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self._delivery_log: list[dict[str, Any]] = []

        if handlers is not None:
            if not isinstance(handlers, Mapping):
                raise NotificationValidationError(
                    "handlers must be a mapping of channel to callable."
                )
            for channel_name, handler in handlers.items():
                if not isinstance(channel_name, str) or not channel_name.strip():
                    raise NotificationValidationError(
                        "Handler channel names must be non-empty strings."
                    )
                if not callable(handler):
                    raise NotificationValidationError(
                        f"Handler for channel '{channel_name}' must be callable."
                    )
                self._handlers[channel_name.strip().lower()] = handler

    def dispatch(self, notification: dict[str, Any]) -> dict[str, Any]:
        """Validate and dispatch a single notification."""

        if not isinstance(notification, dict):
            raise NotificationValidationError("Notification must be a dictionary.")

        raw_channel = notification.get("channel")
        if not isinstance(raw_channel, str) or not raw_channel.strip():
            raise NotificationValidationError("Notification 'channel' must be a non-empty string.")
        channel = raw_channel.strip().lower()

        if channel == "email":
            raw_recipient = notification.get("recipient")
            if not isinstance(raw_recipient, str) or not raw_recipient.strip():
                raise NotificationValidationError("Email recipient must be a non-empty string.")
            recipient = raw_recipient.strip()
            if any(ch.isspace() for ch in recipient) or recipient.count("@") != 1:
                raise NotificationValidationError("Email recipient must be a valid email address.")
            local_part, domain_part = recipient.split("@")
            if (
                not local_part
                or not domain_part
                or "." not in domain_part
                or domain_part.startswith(".")
                or domain_part.endswith(".")
            ):
                raise NotificationValidationError("Email recipient must be a valid email address.")

            raw_message = notification.get("message")
            if not isinstance(raw_message, str) or not raw_message.strip():
                raise NotificationValidationError(
                    "Notification 'message' must be a non-empty string."
                )

            if "subject" in notification:
                raw_subject = notification["subject"]
                if not isinstance(raw_subject, str) or not raw_subject.strip():
                    raise NotificationValidationError("Email 'subject' must be a non-empty string.")
                subject = raw_subject.strip()
            else:
                subject = "Notification"

            payload = copy.deepcopy(notification)
            payload["channel"] = "email"
            payload["recipient"] = recipient
            payload["message"] = raw_message
            payload["subject"] = subject

            if "email" in self._handlers:
                try:
                    raw_result = self._handlers["email"](copy.deepcopy(payload))
                except DeliveryError:
                    raise
                except Exception as exc:
                    raise DeliveryError(f"Email delivery failed: {exc}") from exc
                if not isinstance(raw_result, dict):
                    raise DeliveryError("Email handler must return a dictionary.")
                handler_result = copy.deepcopy(raw_result)
            else:
                handler_result = {
                    "channel": "email",
                    "recipient": recipient,
                    "subject": subject,
                    "status": "sent",
                    "provider": "email_gateway",
                }

            sequence = len(self._delivery_log) + 1
            record = {
                "status": "sent",
                "channel": "email",
                "recipient": recipient,
                "sequence": sequence,
                "result": handler_result,
            }
            self._delivery_log.append(copy.deepcopy(record))
            return record

        elif channel == "sms":
            raw_recipient = notification.get("recipient")
            if not isinstance(raw_recipient, str) or not raw_recipient.strip():
                raise NotificationValidationError("SMS recipient must be a non-empty string.")
            recipient = raw_recipient.strip()
            compact = recipient.replace(" ", "").replace("-", "")
            digits = compact[1:] if compact.startswith("+") else compact
            if not digits.isascii() or not digits.isdigit() or not (7 <= len(digits) <= 15):
                raise NotificationValidationError(
                    "SMS recipient must be a valid phone number with 7 to 15 digits."
                )

            raw_message = notification.get("message")
            if not isinstance(raw_message, str) or not raw_message.strip():
                raise NotificationValidationError(
                    "Notification 'message' must be a non-empty string."
                )
            if len(raw_message) > 160:
                raise NotificationValidationError("SMS message must be at most 160 characters.")

            payload = copy.deepcopy(notification)
            payload["channel"] = "sms"
            payload["recipient"] = recipient
            payload["message"] = raw_message

            if "sms" in self._handlers:
                try:
                    raw_result = self._handlers["sms"](copy.deepcopy(payload))
                except DeliveryError:
                    raise
                except Exception as exc:
                    raise DeliveryError(f"SMS delivery failed: {exc}") from exc
                if not isinstance(raw_result, dict):
                    raise DeliveryError("SMS handler must return a dictionary.")
                handler_result = copy.deepcopy(raw_result)
            else:
                handler_result = {
                    "channel": "sms",
                    "recipient": recipient,
                    "status": "sent",
                    "provider": "sms_gateway",
                }

            sequence = len(self._delivery_log) + 1
            record = {
                "status": "sent",
                "channel": "sms",
                "recipient": recipient,
                "sequence": sequence,
                "result": handler_result,
            }
            self._delivery_log.append(copy.deepcopy(record))
            return record

        elif channel == "push":
            raw_recipient = notification.get("recipient")
            if not isinstance(raw_recipient, str) or not raw_recipient.strip():
                raise NotificationValidationError("Push recipient must be a non-empty string.")
            recipient = raw_recipient.strip()
            if any(ch.isspace() for ch in recipient) or len(recipient) < 8:
                raise NotificationValidationError(
                    "Push recipient must be a device token of at least 8 non-whitespace chars."
                )

            raw_message = notification.get("message")
            if not isinstance(raw_message, str) or not raw_message.strip():
                raise NotificationValidationError(
                    "Notification 'message' must be a non-empty string."
                )

            if "title" in notification:
                raw_title = notification["title"]
                if not isinstance(raw_title, str) or not raw_title.strip():
                    raise NotificationValidationError("Push 'title' must be a non-empty string.")
                title = raw_title.strip()
            else:
                title = "Alert"

            payload = copy.deepcopy(notification)
            payload["channel"] = "push"
            payload["recipient"] = recipient
            payload["message"] = raw_message
            payload["title"] = title

            if "push" in self._handlers:
                try:
                    raw_result = self._handlers["push"](copy.deepcopy(payload))
                except DeliveryError:
                    raise
                except Exception as exc:
                    raise DeliveryError(f"Push delivery failed: {exc}") from exc
                if not isinstance(raw_result, dict):
                    raise DeliveryError("Push handler must return a dictionary.")
                handler_result = copy.deepcopy(raw_result)
            else:
                handler_result = {
                    "channel": "push",
                    "recipient": recipient,
                    "title": title,
                    "status": "sent",
                    "provider": "push_gateway",
                }

            sequence = len(self._delivery_log) + 1
            record = {
                "status": "sent",
                "channel": "push",
                "recipient": recipient,
                "sequence": sequence,
                "result": handler_result,
            }
            self._delivery_log.append(copy.deepcopy(record))
            return record

        else:
            raise UnsupportedChannelError(f"Unsupported notification channel: '{channel}'.")

    def dispatch_batch(
        self,
        notifications: Sequence[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Dispatch a sequence of notifications sequentially preserving input order."""

        if not isinstance(notifications, (list, tuple)):
            raise NotificationValidationError("notifications must be a list or tuple.")

        results: list[dict[str, Any]] = []
        for item in notifications:
            results.append(self.dispatch(item))
        return results

    def get_delivery_history(self) -> list[dict[str, Any]]:
        """Return an independent copy of successful dispatches recorded by this instance."""

        return copy.deepcopy(self._delivery_log)
