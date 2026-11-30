SUPPORTED_SITES = {
    "google",
    "youtube",
    "spotify",
    "chatgpt",
    "claude",
    "gemini",
    "github",
    "gmail",
}


def normalize_site(site):
    value = str(site or "").lower().strip()
    value = value.replace(".", " ").replace("-", " ")
    value = " ".join(value.split())

    aliases = {
        "chat gpt": "chatgpt",
        "open ai": "chatgpt",
        "spotify web": "spotify",
        "git hub": "github",
        "google mail": "gmail",
    }

    value = aliases.get(value, value)

    return value if value in SUPPORTED_SITES else ""
