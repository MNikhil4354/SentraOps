"""Provider-agnostic LLM Gateway returning LangChain BaseChatModel instances."""

from __future__ import annotations

from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI

from nexusiq.config import Settings

ModelTier = Literal["fast", "reasoning"]

PLACEHOLDER_KEYS = {"", "your-gemini-api-key-here", "PASTE_YOUR_GEMINI_API_KEY_HERE"}


class LLMConfigurationError(RuntimeError):
    """Raised when the configured LLM provider lacks valid credentials or setup."""


class LLMGateway:
    """Factory that isolates LLM provider details behind BaseChatModel."""

    def __init__(self, settings: Settings, override_model: BaseChatModel | None = None) -> None:
        self.settings = settings
        self._override_model = override_model

    def get_model(
        self,
        tier: ModelTier = "fast",
        temperature: float | None = None,
    ) -> BaseChatModel:
        """Return a configured BaseChatModel for the requested capability tier."""
        if self._override_model is not None:
            return self._override_model

        if self.settings.llm_provider == "google":
            api_key = self.settings.gemini_api_key.strip()
            if api_key in PLACEHOLDER_KEYS:
                raise LLMConfigurationError(
                    "GEMINI_API_KEY is not configured. Set a valid key in the project root .env."
                )
            model_name = (
                self.settings.llm_fast_model
                if tier == "fast"
                else self.settings.llm_reasoning_model
            )
            return ChatGoogleGenerativeAI(
                model=model_name,
                api_key=api_key,
                temperature=temperature,
                timeout=self.settings.llm_timeout_seconds,
                max_retries=self.settings.llm_max_retries,
            )

        raise LLMConfigurationError(
            f"LLM provider '{self.settings.llm_provider}' is not enabled in this build. "
            "Set LLM_PROVIDER=google or provide an adapter in LLMGateway."
        )
