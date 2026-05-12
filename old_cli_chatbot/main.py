from .memory import load_memory, save_memory
from ai import get_ai_response

messages = load_memory()

print("AI Chatbot Started! (type 'exit' to quit)\n")

while True:
    user_input = input("You: ")

    if user_input.lower() == "exit":
        print("Goodbye!")
        break

    # add user message
    messages.append({
        "role": "user",
        "content": user_input
    })

    # AI response
    ai_reply = get_ai_response(messages)

    # add AI response
    messages.append({
        "role": "assistant",
        "content": ai_reply
    })

    save_memory(messages)

    print("\nAI:", ai_reply)
    print()