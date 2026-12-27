
from codeagent.config import Settings
from codeagent.domain.model import Message
from codeagent.llm.llm_factory import create_llm, create_testing_llm


def main() -> None:
    settings = Settings()

    primary_llm = create_llm(settings)
    testing_llm = create_testing_llm(settings)

    assert primary_llm.model == settings.ollama_model
    assert testing_llm.model == settings.testing_ollama_model

    print(f"Primary model: {primary_llm.model}")
    print(f"Testing model: {testing_llm.model}")

    messages = [
        Message(
            role="user",
            content="Reply with exactly: MODEL CONNECTION SUCCESSFUL",
        )
    ]

    print("\nTesting primary coding LLM...")
    primary_response = primary_llm.complete(
        system="You are a helpful assistant.",
        messages=messages,
    )
    print("Response:", primary_response.text)
    print("Input tokens:", primary_response.input_tokens)
    print("Output tokens:", primary_response.output_tokens)

    print("\nTesting dedicated testing LLM...")
    testing_response = testing_llm.complete(
        system="You are a helpful assistant.",
        messages=messages,
    )
    print("Response:", testing_response.text)
    print("Input tokens:", testing_response.input_tokens)
    print("Output tokens:", testing_response.output_tokens)

    print("\nBoth LLM adapters responded successfully.")

if __name__ == "__main__":
    main()
