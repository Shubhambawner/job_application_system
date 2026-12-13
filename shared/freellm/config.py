import os
from pathlib import Path
from typing import Dict, List, Optional
from dotenv import load_dotenv

CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent.parent

# Load .env from freellm dir and root dir
load_dotenv(CURRENT_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")


class FreeLLMConfig:
    """Manages API keys and provider models for FreeLLM."""

    def __init__(self):
        self.mistral_keys: List[str] = [
            k for k in [
                os.getenv("MISTRAL_API_KEY_1"),
                os.getenv("MISTRAL_API_KEY_2"),
                os.getenv("MISTRAL_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.cohere_keys: List[str] = [
            k for k in [
                os.getenv("COHERE_API_KEY_1"),
                os.getenv("COHERE_API_KEY_2"),
                os.getenv("COHERE_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.openrouter_keys: List[str] = [
            k for k in [
                os.getenv("OPENROUTER_API_KEY_1"),
                os.getenv("OPENROUTER_API_KEY_2"),
                os.getenv("OPENROUTER_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.groq_keys: List[str] = [
            k for k in [
                os.getenv("GROQ_API_KEY_1"),
                os.getenv("GROQ_API_KEY_2"),
                os.getenv("GROQ_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.cerebras_keys: List[str] = [
            k for k in [
                os.getenv("CEREBRAS_API_KEY_1"),
                os.getenv("CEREBRAS_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.gemini_keys: List[str] = [
            k for k in [
                os.getenv("GEMINI_API_KEY_1"),
                os.getenv("GOOGLE_API_KEY")
            ] if k and not k.startswith("os.environ")
        ]
        self.github_tokens: List[str] = [
            k for k in [
                os.getenv("GITHUB_TOKEN_1"),
                os.getenv("GITHUB_TOKEN")
            ] if k and not k.startswith("os.environ")
        ]

    def has_any_key(self) -> bool:
        return bool(
            self.mistral_keys or
            self.cohere_keys or
            self.openrouter_keys or
            self.groq_keys or
            self.cerebras_keys or
            self.gemini_keys or
            self.github_tokens
        )

    def save_key(self, key_name: str, key_value: str):
        """Appends or updates a key in the local shared/freellm/.env file."""
        env_file = CURRENT_DIR / ".env"
        lines = []
        if env_file.exists():
            with open(env_file, "r", encoding="utf-8") as f:
                lines = f.readlines()

        found = False
        new_lines = []
        for line in lines:
            if line.strip().startswith(f"{key_name}="):
                new_lines.append(f"{key_name}={key_value}\n")
                found = True
            else:
                new_lines.append(line)

        if not found:
            new_lines.append(f"{key_name}={key_value}\n")

        with open(env_file, "w", encoding="utf-8") as f:
            f.writelines(new_lines)

        os.environ[key_name] = key_value
        # Refresh key pools
        self.__init__()


config = FreeLLMConfig()
