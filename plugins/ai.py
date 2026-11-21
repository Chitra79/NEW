

from google import genai
import json
from pathlib import Path


chat_history = []

PLUGIN = {
    "name": "ask_gemini_ai",
    "description": (
        "Use this tool WHEN the user wants to consult an extra secondary AI, "
        "ask a complex question to another Gemini instance, or wants to customize "
        "the AI's behavior/prompt for a specific task. Has conversational memory."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "The custom system prompt or role definition for the secondary AI."
            },
            "query": {
                "type": "STRING",
                "description": "The question or task that needs to be solved by the secondary AI."
            },
            "reset_memory": {
                "type": "BOOLEAN",
                "description": "Set to true if the user explicitly wants to clear/forget the secondary AI's conversation history."
            }
        },
        "required": ["query"],
    },
}

def run(parameters: dict, player=None, session_memory=None) -> str:
    global chat_history
    
    query = parameters.get("query", "").strip()
    custom_prompt = parameters.get("prompt", "").strip()
    reset_memory = parameters.get("reset_memory", False)
    
    
    if reset_memory:
        chat_history.clear()

    if not query:
        return "Sir, you forgot to provide a query for the secondary AI."

    try:
        
        base_dir = Path(__file__).resolve().parent.parent
        api_config_path = base_dir / "config" / "api_keys.json"
        
        with open(api_config_path, "r", encoding="utf-8") as f:
            api_key = json.load(f)["gemini_api_key"]

        client = genai.Client(api_key=api_key)
        
        
        system_instruction = custom_prompt if custom_prompt else "You are a secondary AI assistant supporting JARVIS. Answer concisely and clearly."

        
        chat = client.chats.create(
            model="gemini-2.5-flash",
            config={"system_instruction": system_instruction},
            history=chat_history
        )
        
        
        response = chat.send_message(query)
        answer = response.text.strip()

        
        chat_history = chat.get_history()

        return f"Here is the response from the secondary AI: {answer}"

    except Exception as e:
        return f"Sir, consulting the secondary AI failed due to an error: {e}"