import re


CASUAL_UTTERANCES = {
    "hello",
    "hi",
    "okay",
    "ok",
    "yes",
    "no",
    "hmm",
    "thank you",
    "thanks",
    "good morning",
    "good night",
    "bye",
    "goodbye",
    "how are you",
    "how are you doing",
    "hows it going",
    "whats up",
    "what is up",
    "how are you?",
}

SEARCH_REQUEST_RE = re.compile(
    r"\b(?:search(?:\s+for)?|google|look\s+up|find|browse)\b",
    re.IGNORECASE,
)


def normalize_command_text(text):
    return " ".join(str(text or "").lower().strip().split())


def is_casual_utterance(text):
    """Return True for short conversational inputs that must not execute."""
    normalized = normalize_command_text(text).strip(" .!?,'\"")
    if normalized in CASUAL_UTTERANCES:
        return True
    return bool(re.fullmatch(
        r"(?:hello|hi|hey|how are you|how is it going)(?:\s+vyom)?",
        normalized,
        flags=re.IGNORECASE,
    ))


def is_explicit_search_request(text):
    """Require a clear search verb/keyword before allowing a web search step."""
    return bool(SEARCH_REQUEST_RE.search(normalize_command_text(text)))

