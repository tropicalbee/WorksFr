"""Errors raised while turning a tutorial into an Extraction."""

AUTOMATED_READING_BLOCKED = (
    "The site blocks automated reading. Use the bookmarklet or Paste code, or upload the notebook."
)


class ExtractionError(Exception):
    """The tutorial could not be fetched or parsed. The message is safe to show to the user."""
