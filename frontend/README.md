# PDF Chatbot Frontend

## New Features (ChatGPT-like)
- Typing indicator while AI is thinking
- Chat history saved in browser (localStorage)
- Clear chat button
- Better message bubbles and styling
- Welcome message
- Improved error handling

## How to run

1. Start the RAG backend:

```bash
cd c:\Users\Arsalan\Desktop\ai-chatbot
uvicorn rag_chatbot.rag_api:app --reload
```

2. Start a local static server for the frontend:

```bash
cd c:\Users\Arsalan\Desktop\ai-chatbot\frontend
python -m http.server 5500
```

3. Open this URL in your browser:

```
http://127.0.0.1:5500
```

4. Use the UI:
- upload a PDF
- ask a question
- see the answer from the RAG backend
- chat history persists across page reloads
- clear chat to start fresh
