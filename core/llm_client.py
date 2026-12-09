import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


def get_llm():
    """Create and return the configured OpenAI chat model."""
    api_key = os.getenv("OPENAI_API_KEY")
    model_name = os.getenv("OPENAI_MODEL", "gpt-5.2")

    if not api_key:
        raise ValueError("OPENAI_API_KEY is missing. Add it to your .env file.")

    return ChatOpenAI(
        model=model_name,
        api_key=api_key,
        temperature=0,
        max_retries=2,
        timeout=30,
    )


def test_llm_connection():
    """Test whether DevReady can communicate with the configured model."""
    try:
        llm = get_llm()
        response = llm.invoke("Reply with exactly: DevReady connection successful.")

        return {
            "success": True,
            "model_response": response.content,
        }

    except Exception as error:  # noqa: BLE001
        return {
            "success": False,
            "error": str(error),
        }
