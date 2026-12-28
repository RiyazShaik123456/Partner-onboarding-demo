"""One place that builds the language model: Google Gemini first, otherwise Azure OpenAI."""
import base64

from . import config

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"


def gemini_key() -> str:
    return config.env("GEMINI_API_KEY") or config.env("GOOGLE_API_KEY")


def provider() -> str:
    if gemini_key():
        return "gemini"
    azure = ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT")
    return "azure" if all(config.env(n) for n in azure) else ""


def chat_model():
    if provider() == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        options = {"model": config.env("GEMINI_MODEL", DEFAULT_GEMINI_MODEL), "api_key": gemini_key(),
                   "timeout": 45, "max_retries": 2}
        if config.env("GEMINI_BASE_URL"):  # used only by local tests
            options["base_url"] = config.env("GEMINI_BASE_URL")
        return ChatGoogleGenerativeAI(**options)

    from langchain_openai import AzureChatOpenAI

    return AzureChatOpenAI(
        azure_endpoint=config.env("AZURE_OPENAI_ENDPOINT"), api_key=config.env("AZURE_OPENAI_API_KEY"),
        azure_deployment=config.env("AZURE_OPENAI_DEPLOYMENT"),
        api_version=config.env("AZURE_OPENAI_API_VERSION", "2024-10-21"), temperature=0, timeout=45)


def file_block(data: bytes, mime: str) -> dict:
    """An image or PDF attached to a message."""
    encoded = base64.b64encode(data).decode()
    kind = "image" if mime.startswith("image/") else "file"
    return {"type": kind, "base64": encoded, "mime_type": mime}
