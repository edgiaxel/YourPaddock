"""Sentry setup. Disabled when SENTRY_DSN is empty, including in tests."""

import logging

import sentry_sdk

from app.core.config import Settings
from app.integrations.scrub import scrub_event

logger = logging.getLogger(__name__)

_started = False


def init_sentry(settings: Settings) -> bool:
    """Initialise the SDK once. Returns whether events will be sent."""
    global _started
    if settings.app_env == "test":
        return False
    dsn = settings.sentry_dsn.get_secret_value() if settings.sentry_dsn else ""
    if not dsn.strip():
        return False
    if _started:
        return True
    sentry_sdk.init(
        dsn=dsn,
        environment=settings.sentry_environment or settings.app_env,
        release=settings.sentry_release,
        send_default_pii=False,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        before_send=scrub_event,
        before_send_transaction=scrub_event,
        max_request_body_size="never",
    )
    _started = True
    logger.info("Sentry enabled environment=%s release=%s", settings.sentry_environment or settings.app_env, settings.sentry_release)
    return True


def capture_test_event() -> str | None:
    """Send one identifiable test error. The message contains no request data."""
    if not _started:
        return None
    event_id = sentry_sdk.capture_message("Your Paddock sentry connectivity check", level="error")
    sentry_sdk.flush(timeout=10)
    return str(event_id) if event_id else None
