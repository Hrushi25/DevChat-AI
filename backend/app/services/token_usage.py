import math

from app.schemas.chat import UsageInfo


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def build_usage(
    input_text: str,
    output_text: str,
    provider: str = "local",
    model: str = "echo-simulator",
) -> UsageInfo:
    input_tokens = estimate_tokens(input_text)
    output_tokens = estimate_tokens(output_text)
    return UsageInfo(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        provider=provider,
        model=model,
    )
