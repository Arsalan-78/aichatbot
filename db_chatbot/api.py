from fastapi import FastAPI
from pydantic import BaseModel

from ai import get_ai_response
from .db import init_db, add_message, get_messages

app = FastAPI()

# 🔥 IMPORTANT: DB initialize here
init_db()

class ChatRequest(BaseModel):
    user_id: str
    message: str

@app.get("/")
def home():
    return {"message": "AI Chatbot with Database 🚀"}

@app.post("/chat")
def chat(req: ChatRequest):

    # save user message
    add_message(req.user_id, "user", req.message)

    # load history from DB
    messages = get_messages(req.user_id)

    ai_reply = get_ai_response(messages)

    add_message(req.user_id, "assistant", ai_reply)

    return {
        "user_id": req.user_id,
        "response": ai_reply
    }