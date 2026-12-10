"""Optional Nebius Token Factory diagnosis client (graceful offline fallback)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from codeaid.models import PackedContext

DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1"
DEFAULT_MODEL = "nvidia/NVIDIA-Nemotron-3-Super-120B-A12B"


@dataclass(slots=True)
class ProviderConfig:
    api_key: str
    base_url: str
    model: str

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model)


@dataclass(slots=True)
class DiagnosisResponse:
    ok: bool
    mode: str  # "nebius" | "offline" | "error"
    content: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def load_provider_config() -> ProviderConfig:
    """Load Nebius Token Factory settings without requiring python-dotenv at import time."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    return ProviderConfig(
        api_key=os.getenv("NEBIUS_API_KEY", "").strip(),
        base_url=os.getenv("NEBIUS_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL,
        model=os.getenv("NEBIUS_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
    )


def request_diagnosis(packed: PackedContext, config: ProviderConfig | None = None) -> DiagnosisResponse:
    """Send ONLY the packed surgical prompt to Nebius Token Factory, or return offline status."""
    cfg = config or load_provider_config()
    if not cfg.configured:
        return DiagnosisResponse(
            ok=False,
            mode="offline",
            content=(
                "Nebius API key is not configured yet. CodeAid already completed local AST "
                "segmentation, slop scoring, and packed a surgical prompt "
                f"({packed.packed_tokens} tokens, saving {packed.reduction_pct:.1f}% vs full repo). "
                "Copy or export the surgical prompt to use any model now, or set NEBIUS_API_KEY later."
            ),
        )

    try:
        from openai import OpenAI
    except ImportError:
        return DiagnosisResponse(
            ok=False,
            mode="error",
            content="The `openai` package is not installed. Run `pip install -r requirements.txt`.",
        )

    try:
        client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)
        resp = client.chat.completions.create(
            model=cfg.model,
            temperature=0.1,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a surgical Python debugger. Fix root bugs and strip AI slop "
                        "only in the provided priority segments. Output concise explanation + unified diff."
                    ),
                },
                {"role": "user", "content": packed.prompt},
            ],
        )
        choice = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        return DiagnosisResponse(
            ok=True,
            mode="nebius",
            content=choice,
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
        )
    except Exception as exc:
        return DiagnosisResponse(
            ok=False,
            mode="error",
            content=f"Nebius request failed ({type(exc).__name__}): {exc}",
        )
