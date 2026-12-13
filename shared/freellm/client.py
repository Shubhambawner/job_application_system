import json
import logging
from enum import Enum
from typing import List, Dict, Any, Optional, Type, Union
import litellm
from pydantic import BaseModel

from .config import config

logger = logging.getLogger(__name__)

# Suppress noisy LiteLLM logs by default
litellm.suppress_debug_info = True
litellm.drop_params = True


class ModelTier(str, Enum):
    """
    Tiered classification of free LLM models.
    Tiers cascade automatically from highest capability to lowest.
    """
    HIGH = "high"       # Level 1: Gemini-3.6 Lite / Claude Haiku 4.5 level (Deep reasoning, complex instructions)
    MEDIUM = "medium"   # Level 2: GPT OSS level (Solid workhorse models, reliable structured JSON extraction)
    FAST = "fast"       # Level 3: Lightweight / "Dumber" level (Ultra-rapid filtering, keyword triage, basic tasks)

    @classmethod
    def from_value(cls, val: Any) -> "ModelTier":
        if isinstance(val, cls):
            return val
        s = str(val).lower().strip()
        if s in ("1", "high", "tier1", "tier_high", "level1", "haiku"):
            return cls.HIGH
        if s in ("2", "medium", "tier2", "tier_medium", "level2", "gpt_oss", "oss"):
            return cls.MEDIUM
        if s in ("3", "fast", "tier3", "tier_fast", "level3", "dumb", "dumber", "light"):
            return cls.FAST
        return cls.HIGH


class FreeLLMClient:
    """
    Unified FreeLLM Client with 3-Tier Hierarchy and Automatic Downward Cascade.
    
    Tiers:
      - Level 1 (HIGH): Gemini-3.6 Lite / Haiku 4.5 class (Command R+, Command R, Mixtral 8x7B, Nemotron 120B)
      - Level 2 (MEDIUM): GPT OSS class (Mistral 7B, OpenRouter Free, Cerebras GPT-OSS/Qwen, Llama 3.3 70B)
      - Level 3 (FAST): Lightweight class (Command Light, Mistral Tiny, Llama 3.1 8B Instant)
      
    Fallback Strategy:
      Starts at the requested tier (default: HIGH), sequentially cascading downward
      to lower tiers upon rate-limit, downtime, or exhaustion. Zero token spend.
    """

    def __init__(self):
        self.config = config

    def _build_tier_endpoints(self, tier: ModelTier) -> List[Dict[str, Any]]:
        """Constructs list of endpoints belonging to a specific tier."""
        endpoints = []

        if tier == ModelTier.HIGH:
            # Level 1: Gemini 3.6 Lite / Haiku 4.5 level (High Reasoning)
            # Cohere Command R+ & Command R
            for key in self.config.cohere_keys:
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "cohere",
                    "model": "cohere/command-r-plus",
                    "api_key": key
                })
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "cohere",
                    "model": "cohere/command-r",
                    "api_key": key
                })

            # Mistral Mixture of Experts
            for key in self.config.mistral_keys:
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "mistral",
                    "model": "mistral/open-mixtral-8x7b",
                    "api_key": key
                })

            # OpenRouter Large Free Models
            for key in self.config.openrouter_keys:
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "openrouter",
                    "model": "openrouter/nvidia/nemotron-3-super-120b-a12b:free",
                    "api_key": key
                })
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "openrouter",
                    "model": "openrouter/google/gemma-4-26b-a4b-it:free",
                    "api_key": key
                })

            # Google AI Studio (if key configured)
            for key in self.config.gemini_keys:
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "gemini",
                    "model": "gemini/gemini-2.0-flash-lite",
                    "api_key": key
                })
                endpoints.append({
                    "tier": ModelTier.HIGH,
                    "provider": "gemini",
                    "model": "gemini/gemini-1.5-flash",
                    "api_key": key
                })

        elif tier == ModelTier.MEDIUM:
            # Level 2: GPT OSS level (Balanced Workhorse)
            # Mistral 7B (Proven fast, high quality structured parser)
            for key in self.config.mistral_keys:
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "mistral",
                    "model": "mistral/open-mistral-7b",
                    "api_key": key
                })

            # OpenRouter Default Free Aggregator
            for key in self.config.openrouter_keys:
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "openrouter",
                    "model": "openrouter/openrouter/free",
                    "api_key": key
                })

            # Cerebras OSS models (qwen / gpt-oss)
            for key in self.config.cerebras_keys:
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "cerebras",
                    "model": "cerebras/gpt-oss-120b",
                    "api_key": key
                })
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "cerebras",
                    "model": "cerebras/qwen-3.8-27b",
                    "api_key": key
                })

            # Groq Llama 3.3 70B (if key configured)
            for key in self.config.groq_keys:
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "groq",
                    "model": "groq/llama-3.3-70b-versatile",
                    "api_key": key
                })

            # GitHub Models PAT (if token configured)
            for token in self.config.github_tokens:
                endpoints.append({
                    "tier": ModelTier.MEDIUM,
                    "provider": "github",
                    "model": "github/Meta-Llama-3.1-8B-Instruct",
                    "api_key": token
                })

        elif tier == ModelTier.FAST:
            # Level 3: Lightweight / "Dumber" level (Speed-first / Triage)
            # Cohere Command Light
            for key in self.config.cohere_keys:
                endpoints.append({
                    "tier": ModelTier.FAST,
                    "provider": "cohere",
                    "model": "cohere/command-light",
                    "api_key": key
                })

            # Mistral Tiny
            for key in self.config.mistral_keys:
                endpoints.append({
                    "tier": ModelTier.FAST,
                    "provider": "mistral",
                    "model": "mistral/mistral-tiny",
                    "api_key": key
                })

            # OpenRouter Llama 3.1 8B Free
            for key in self.config.openrouter_keys:
                endpoints.append({
                    "tier": ModelTier.FAST,
                    "provider": "openrouter",
                    "model": "openrouter/meta-llama/llama-3.1-8b-instruct:free",
                    "api_key": key
                })

            # Groq Llama 3.1 8B Instant (if key configured)
            for key in self.config.groq_keys:
                endpoints.append({
                    "tier": ModelTier.FAST,
                    "provider": "groq",
                    "model": "groq/llama-3.1-8b-instant",
                    "api_key": key
                })

        return endpoints

    def _get_cascading_endpoints(
        self,
        start_tier: ModelTier = ModelTier.HIGH,
        exact_tier: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Builds an ordered sequence of endpoints starting from start_tier
        and cascading downward to lower tiers (unless exact_tier=True).
        """
        if exact_tier:
            tier_order = [start_tier]
        else:
            if start_tier == ModelTier.HIGH:
                tier_order = [ModelTier.HIGH, ModelTier.MEDIUM, ModelTier.FAST]
            elif start_tier == ModelTier.MEDIUM:
                tier_order = [ModelTier.MEDIUM, ModelTier.FAST]
            else:
                tier_order = [ModelTier.FAST]

        all_endpoints = []
        for t in tier_order:
            all_endpoints.extend(self._build_tier_endpoints(t))
        return all_endpoints

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        tier: Union[ModelTier, str, int] = ModelTier.HIGH,
        exact_tier: bool = False,
        json_mode: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        **kwargs
    ) -> str:
        """
        Sends messages to available free models with automatic downward tier fallback.
        Returns the assistant's string content.
        """
        model_tier = ModelTier.from_value(tier)
        endpoints = self._get_cascading_endpoints(start_tier=model_tier, exact_tier=exact_tier)

        if not endpoints:
            raise RuntimeError(
                f"No FreeLLM API keys configured for tier '{model_tier.value}'. "
                "Please configure at least one provider in shared/freellm/.env."
            )

        last_error = None
        for ep in endpoints:
            ep_tier = ep["tier"]
            provider = ep["provider"]
            model = ep["model"]
            api_key = ep["api_key"]

            call_kwargs: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "api_key": api_key,
                "temperature": temperature,
                "max_tokens": max_tokens,
                **kwargs
            }

            if json_mode:
                call_kwargs["response_format"] = {"type": "json_object"}

            try:
                logger.info("Calling FreeLLM [%s]: %s (%s)", ep_tier.value.upper(), model, provider)
                response = litellm.completion(**call_kwargs)
                content = response.choices[0].message.content
                if content:
                    return content.strip()
            except Exception as e:
                logger.warning(
                    "FreeLLM [%s] provider %s (%s) failed: %s. Cascading to next candidate...",
                    ep_tier.value.upper(), provider, model, e
                )
                last_error = e

        raise RuntimeError(
            f"All FreeLLM candidate endpoints exhausted starting from tier '{model_tier.value}'. "
            f"Last error: {last_error}"
        )

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        tier: Union[ModelTier, str, int] = ModelTier.HIGH,
        exact_tier: bool = False,
        json_mode: bool = False,
        **kwargs
    ) -> str:
        """Simple text generation helper with tier support."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return self.chat_completion(
            messages=messages,
            tier=tier,
            exact_tier=exact_tier,
            json_mode=json_mode,
            **kwargs
        )

    def extract_structured_data(
        self,
        text_input: str,
        schema_class: Type[BaseModel],
        instruction: Optional[str] = None,
        tier: Union[ModelTier, str, int] = ModelTier.HIGH,
        exact_tier: bool = False
    ) -> BaseModel:
        """
        Extracts structured JSON matching the provided Pydantic schema class.
        Cascades from requested tier down to lower tiers if needed.
        """
        schema_json = json.dumps(schema_class.model_json_schema(), indent=2)
        system_prompt = (
            "You are an expert structured data extraction engine. "
            f"Extract information strictly conforming to this JSON schema:\n{schema_json}\n"
            "Return only valid JSON, without explanations or markdown fences."
        )
        if instruction:
            system_prompt += f"\nSpecific instruction: {instruction}"

        raw_json = self.generate(
            prompt=text_input,
            system_prompt=system_prompt,
            tier=tier,
            exact_tier=exact_tier,
            json_mode=True
        )

        # Parse output into Pydantic model
        clean_json = raw_json
        if "```json" in clean_json:
            clean_json = clean_json.split("```json")[1].split("```")[0].strip()
        elif "```" in clean_json:
            clean_json = clean_json.split("```")[1].split("```")[0].strip()

        data = json.loads(clean_json)
        return schema_class.model_validate(data)


# Global singleton instance
freellm = FreeLLMClient()
