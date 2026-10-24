"""Send one Sentry test event. Prints whether it was accepted, never the DSN.

    python -m app.jobs.sentry_check
"""

import json

from app.core.config import settings
from app.integrations.sentry import capture_test_event, init_sentry


def main() -> int:
    enabled = init_sentry(settings)
    if not enabled:
        print(json.dumps({"configured": False, "detail": "SENTRY_DSN is not set, or APP_ENV=test."}))
        return 0
    event_id = capture_test_event()
    print(json.dumps({"configured": True, "event_id": event_id}))
    return 0 if event_id else 1


if __name__ == "__main__":
    raise SystemExit(main())
