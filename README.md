# Local LLM Hub

A lightweight, model-agnostic local web terminal for running and switching between local Ollama models. Each mode in the UI maps to a configurable **slot** with its own system prompt, model binding, and generation parameters, backed by local SQLite conversation storage.

## Requirements & Dependencies

- **OS:** macOS, Linux, or Windows
- **Python:** 3.10+ (uses standard library `sqlite3`, `urllib`, `json`, `pathlib`, `os`, `dataclasses`, `typing`, `uuid`, `datetime`)
- **Local LLM Engine:** Ollama running at `http://127.0.0.1:11434`
- **Python Packages:** `fastapi`, `uvicorn`, `pydantic`

Install Python dependencies inside a virtual environment:

```bash
git clone [https://github.com/Stmgleonidas/local_llm_hub.git](https://github.com/Stmgleonidas/local_llm_hub.git)
cd local_llm_hub
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn pydantic
```

## How to Add an LLM

1. **Register the model in Ollama:**
   - Pull from Ollama:
     ```bash
     ollama pull llama3.2
     ```
   - Or import a local `.gguf` file by creating a `Modelfile` containing `FROM ./models/your-model.gguf` and running:
     ```bash
     ollama create my-custom-model -f Modelfile
     ```
   - Check available model names with:
     ```bash
     ollama list
     ```

2. **Create a system prompt file:**
   - Add a `.txt` file inside `config/prompts/` (for example, `config/prompts/test1.txt`) with your system instructions.

3. **Add the slot entry to `config/slots.json`:**
   - Map a slot key to your Ollama model tag, prompt file path, and runtime options:

```json
{
  "test1": {
    "label": "Test Slot 1",
    "model": "llama3.2",
    "prompt_file": "config/prompts/test1.txt",
    "options": {
      "temperature": 0.7,
      "num_ctx": 4096
    }
  }
}
```

## Running the App

1. Start Ollama:
   ```bash
   ollama serve
   ```
2. Start the server:
   ```bash
   uvicorn backend.app:app --reload
   ```
3. Open `http://127.0.0.1:8000/` in your browser.