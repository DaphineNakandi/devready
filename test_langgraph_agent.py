from pathlib import Path

from core.agent import ask_devready, create_devready_agent

PROJECT_ROOT = Path(__file__).resolve().parent


def main():
    print("Creating DevReady agent...")

    agent = create_devready_agent(PROJECT_ROOT)

    print("\nAsking DevReady to investigate its own repository...\n")

    response = ask_devready(
        agent,
        (
            "Inspect this repository and explain its main "
            "components. Use the repository inspection tool "
            "before answering."
        ),
    )

    print("DevReady's response:\n")
    print(response)


if __name__ == "__main__":
    main()
