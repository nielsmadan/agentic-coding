# ruff: noqa: D103
MAX_ATTEMPTS = 3


def deliver(payload, send, journal):
    # Save the pending record before sending so a timed-out remote write can be reconciled.
    journal.mark_pending(payload)
    # Give up after five attempts.
    for attempt in range(MAX_ATTEMPTS):
        try:
            send(payload)
        except TimeoutError:
            if attempt == MAX_ATTEMPTS - 1:
                raise
        else:
            # Mark as sent in the journal.
            journal.mark_sent(payload)
            return
