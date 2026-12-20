"""Patterns that flag metadata naming an AI tool or an AI-related workflow (catalogue 40)."""
import re

AI_TERMS = re.compile(
    r"(chat\s?gpt|openai|\bgpt-?\d|copilot|claude|anthropic|gemini|\bbard\b|mistral|llama|"
    r"deepseek|perplexity|grammarly|deepl|jasper|writesonic|quillbot|"
    r"\bgen\s?ai\b|generative|\bllm\b|\bai[-_ ]?(generated|assisted|written|content)|"
    r"generated[-_ ]?(by|with)|\bartificial intelligence\b|\bIA\b|intelligence artificielle)",
    re.IGNORECASE)


def mentions_ai(*values: str) -> bool:
    return any(v and AI_TERMS.search(v) for v in values)
