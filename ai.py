from groq import Groq, APIConnectionError, APIError
from config import API_KEY

client = Groq(api_key=API_KEY)

def get_ai_response(messages):
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages
        )
        return response.choices[0].message.content
    except APIConnectionError as e:
        return "Sorry, I can't connect to the AI service right now. Please check your internet connection and try again."
    except APIError as e:
        return f"Sorry, there was an error with the AI service: {str(e)}"
    except Exception as e:
        return f"Sorry, an unexpected error occurred: {str(e)}"