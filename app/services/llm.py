from functools import lru_cache
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from app.config import settings

def llm_available() -> bool:
    return bool(settings.openai_api_key)

@lru_cache(maxsize=1)
def get_chat_model():
    if not settings.openai_api_key:
        return None
    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        temperature=0.2,
        timeout=45,
        max_retries=2,
    )

@lru_cache(maxsize=1)
def get_embeddings():
    # Gemini chat works, but the configured endpoint
    # does not support the embeddings operation.
    # Use lexical document retrieval instead.
    return None