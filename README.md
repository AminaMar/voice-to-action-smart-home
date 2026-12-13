# NLU module: natural-language understanding with a local LLM

Part of **Voice-to-Action Smart Home Controller with a Local Small Language Model**.
This module turns a recognized sentence (English or French) into a **validated smart-home command**.
Everything runs on the local machine: the only network address used is `localhost:11434` (Ollama).
No cloud AI service and no external API is involved.

```text
text ──► Llama 3.2 (Ollama) ──► JSON text ──► json.loads ──► guardrails ──► Pydantic ──► handle() result
         generation              parsing                      code checks    validation    status + command
```

Example:

```text
"Éteins la lumière de la cuisine."  ──►  {"intent": "turn_off", "device": "light", "room": "kitchen", "value": null}
```

The LLM never calls Home Assistant. Only a command that has passed every check can reach the executor.

---

## 1. Command schema

| Field | Allowed values |
|---|---|
| `intent` | `turn_on`, `turn_off`, `set_brightness`, `set_temperature`, `unknown` |
| `device` | `light`, `fan`, `thermostat`, `switch`, or `null` |
| `room` | `living_room`, `bedroom`, `kitchen`, or `null` |
| `value` | a number, or `null` |

Coherence rules (checked together, not field by field):

- `turn_on` / `turn_off` require a `device`.
- `set_brightness` requires `device = light` and a value from 0 to 100.
- `set_temperature` requires `device = thermostat` and a value from 5 to 35.
- Any unexpected extra field is rejected.

## 2. Generation, parsing, validation

These are three different steps, and the design keeps them separate:

| Step | Done by | What it checks |
|---|---|---|
| **Generation** | Llama 3.2 | Nothing. It writes text that looks like JSON. |
| **Parsing** | `json.loads` | Syntax only (braces, quotes). |
| **Validation** | Pydantic | Meaning: allowed values and coherence between fields. |

Ollama's `"format": "json"` mode makes the output syntactically valid (100 % valid JSON in all runs), but it does not make the *content* correct. That is why the guardrails and Pydantic follow.

## 3. Guardrails (code checks after the model)

The 1B and 3B models both **invent information** that is not in the sentence. Prompt changes alone did not fix this, so the output is verified in code against the original sentence:

| Guardrail | Rule |
|---|---|
| **Room** | The room is taken from the words in the sentence (`salon`, `kitchen`...). No room word means `null`. Fixes invented rooms and rooms written in French. |
| **Device** | If the device named by the model is not mentioned in the sentence, the whole command becomes `unknown`. Blocks non-commands that the model turned into actions. |
| **Value** | A number the user did not say (digits or words such as `vingt et un`, `fifty`) is removed, so the command is rejected instead of executed. |

## 4. Result statuses: `handle(text)`

`nlu/handler.py` exposes the function the rest of the system should call:

```python
from nlu.handler import handle

result = handle("Allume la lumière")
# {"status": "need_room", "command": Command(...), "message": "...", "detail": None}
```

| `status` | Meaning | What the system should do |
|---|---|---|
| `ok` | complete, valid command | execute it |
| `need_room` | light, fan or switch without a room | ask for the room, then complete the command |
| `unknown` | not a smart-home command | say it was not understood, do nothing |
| `error` | empty text, invalid JSON, or a rejected command | ask the user to repeat, do nothing |

The thermostat does not require a room: the demo home has a single thermostat. User-facing messages in `handler.py` are currently in French and can be edited freely.

## 5. Files

```text
nlu/
├── ollama_client.py   Connection test to Ollama's /api/chat and latency measurement
├── schema.py          Pydantic model `Command` with allowed values and coherence rules
├── prompts.py         SYSTEM_PROMPT: persona, context, fields, rules, EN/FR vocabulary, few-shot examples
├── extractor.py       get_raw_json(text): sends the sentence + prompt to Llama (JSON mode, temperature 0)
├── pipeline.py        understand(text): parsing + guardrails + Pydantic -> (command, error)
└── handler.py         handle(text): final status for the rest of the system

tests/
├── nlu_dataset.json       60 labeled commands (30 complete, 10 without room, 10 non-commands, 10 invalid)
├── nlu_dataset_new.json   20 additional unseen commands (14 to execute, 6 non-commands or invalid)
└── eval_nlu.py            evaluation script (accuracy, safety, latency, with and without guardrails)
```

Prompt design: role, context, field list, rules, bilingual vocabulary, and 12 few-shot examples. No sentence of the prompt appears in the test sets, to avoid giving the model the answers.

## 6. Run it

Prerequisites: Python 3.11, [Ollama](https://ollama.com) running, and the model downloaded:

```powershell
ollama pull llama3.2:1b
ollama pull llama3.2:3b      # optional, for the comparison
pip install -r requirements.txt
```

Try each layer from the project root:

```powershell
python -m nlu.schema         # validation tests (accepted and rejected examples)
python -m nlu.extractor      # raw model output for a few sentences
python -m nlu.pipeline       # parsing + guardrails + validation
python -m nlu.handler        # final statuses
```

Evaluate (the second argument is optional and selects the dataset):

```powershell
python -m tests.eval_nlu llama3.2:1b
python -m tests.eval_nlu llama3.2:3b tests/nlu_dataset_new.json
```

Use it in the full system (with the mock Home Assistant running):

```powershell
python ha\mock_server.py
python main.py --text "Turn off the kitchen light"
python main.py --lang fr --model small      # with the microphone
```

Optional local dashboard (typed and voice commands, devices, NLU result, history):

```powershell
pip install -r web\requirements.txt
python web\app.py --model small             # then open http://127.0.0.1:5000
```

The model is chosen with the `MODEL` constant in `extractor.py` (`llama3.2:1b` by default). `keep_alive` is set so the model stays in memory between commands.

## 7. Evaluation

**Method.** Each sentence is sent to the model once (`temperature = 0`, so results are reproducible). The same raw answers are then scored three ways: without guardrails, with the room guardrail only, and with all guardrails. *Command accuracy* means an exact match of the four fields. *Safe negatives* is the share of non-commands and invalid commands that produced **no action** (an action is counted only if `handle()` would let it reach Home Assistant). Latency is the Llama call alone, after a warm-up call.

**60 commands** (40 to execute, 20 negatives):

| Model | Setup | Command accuracy | Safe negatives | Dangerous actions | Valid JSON |
|---|---|---|---|---|---|
| 1B | model alone | 67.5 % | 85 % | 3 | 100 % |
| 1B | + room guardrail | 80 % | 90 % | 2 | 100 % |
| 1B | + all guardrails | **100 %** | **100 %** | **0** | 100 % |
| 3B | model alone | 77.5 % | 95 % | 1 | 100 % |
| 3B | + room guardrail | 97.5 % | 95 % | 1 | 100 % |
| 3B | + all guardrails | **100 %** | **100 %** | **0** | 100 % |

**20 additional unseen commands** (14 to execute, 6 negatives):

| Model | Model alone | + room guardrail | + all guardrails | Dangerous actions |
|---|---|---|---|---|
| 1B | 64.3 % | 85.7 % | **100 %** | 0 |
| 3B | 78.6 % | 100 % | **100 %** | 0 |

**Latency** (Llama call only, CPU, 16 GB RAM, integrated graphics): about **4 to 5 s** per command with the 1B (3.9 to 5.4 s depending on machine load) and **6.6 to 7.7 s** with the 3B. The first call after a pause adds 30 to 40 s while the model loads into memory.

**Choice of model.** With the guardrails, both models reach the same accuracy, so the **1B is used by default**: it is faster and lighter. The 3B understands more on its own (77.5 % against 67.5 %), but it still produced a dangerous action without the guardrails.

## 8. Findings and design decisions

- **The prompt alone was not enough.** Both models invent rooms and recopy examples from the prompt. Moving the checks into code gave the largest gains (65 % to 100 %).
- **The 3B model did not fix the problem.** It made the same kind of mistakes as the 1B on the room field.
- **A live voice test found a flaw that the datasets did not.** The speech recognizer wrote "volume de la lumière de la cuisine" for a sentence without any number, and the model returned `set_brightness` with `value: 17`, copied from a prompt example. The command was executed. The value guardrail was added to prevent this: a number that was not spoken is now removed. This case is not covered by the datasets, so it has no accuracy figure.
- **Failing safely is the goal.** When something is uncertain, the system asks the user to repeat or to give the room, rather than acting.

## 9. Limitations

- The test sets are small (60 and 20 commands), written by the authors, and the guardrails and vocabulary were adjusted after reading errors on these sets. The 100 % figures are therefore optimistic. The "model alone" figures are the most honest.
- Guardrails rely on word lists. A synonym that is not listed (for example "le séjour") is not recognized, and a device word matched inside another word (for example "alumière" containing "lumière") can pass.
- Speech recognition errors propagate. Whisper `base` is weak in French, and `small` is recommended.
- The demo uses a mock Home Assistant server. The single-thermostat assumption removes the room requirement for the thermostat only.
- Only three rooms and four device types are supported. Multiple commands in one sentence are not handled.


---

## 10. Speech recognition and Home Assistant integration

This part handles the **beginning and final stages** of the voice-to-action pipeline: converting microphone audio into text and executing validated commands through the Home Assistant API.

### 10.1 Speech-to-text: Faster-Whisper

The speech recognition module captures the user's voice and converts it into text using Faster-Whisper.

The implementation uses:

| Component | Purpose |
|---|---|
| `sounddevice` | Records audio from the microphone |
| `soundfile` | Saves and handles WAV audio |
| `numpy` | Processes audio arrays |
| `faster-whisper` | Converts speech into text |
| `time` | Measures transcription latency |

Audio is recorded at **16 kHz, mono**, and passed to the Whisper model for transcription.

The module exposes:

```python
from stt.listen import listen

text, seconds_taken = listen(seconds=5, model="base")
```

Three model sizes were compared:

| Model | Transcription time |
|---|---:|
| Tiny | 0.87 s |
| Base | 1.36 s |
| Small | 2.77 s |

These measurements exclude model loading time.

The Base model offers a reasonable balance between speed and resource usage, while Small requires more processing time.

### 10.2 Home Assistant API client

The `ha/client.py` module is responsible for communicating with the Home Assistant server.

It receives a validated command from the NLU module and:

1. Identifies the requested device and room.
2. Maps the device-room pair to its corresponding entity ID.
3. Selects the appropriate Home Assistant service.
4. Sends an HTTP request using the REST API.
5. Returns a success or failure result.

Example entity mapping:

```python
ENTITY_MAP = {
    ("light", "kitchen"): "light.kitchen_lights",
    ("light", "bedroom"): "light.bed_light",
    ("fan", "living_room"): "fan.living_room_fan"
}
```

The client uses:

- `GET` requests to retrieve device states.
- `POST` requests to execute device actions.
- Bearer-token authentication for API communication.
- HTTP status codes to identify successful or failed requests.

The client also checks whether the requested device exists in the mapping and whether required values are provided before executing an action.

### 10.3 Simulated Home Assistant server

We initially planned to run Home Assistant using Docker Desktop and WSL2.

However, WSL2 encountered virtualization-related issues on our Windows environment, preventing Docker from running correctly.

To continue development and testing, we implemented:

`ha/mock_server.py`

This simulated server reproduces the Home Assistant REST API endpoints and provides six virtual smart-home devices.

It runs locally at:

```text
http://localhost:8123
```

The Python API client works with the simulated server, allowing us to test device states and execute commands without requiring a real Home Assistant installation.

The mock server is a testing substitute, not a real Home Assistant deployment.

### 10.4 Running the modules

Start the simulated Home Assistant server:

```powershell
python ha/mock_server.py
```

Test speech recognition:

```powershell
python -m stt.listen
```

Test the API client:

```powershell
python ha/client.py
```

Run the complete voice-to-action pipeline:

```powershell
python main.py --text "Turn off the kitchen light"
```

### 10.5 Complete system integration

The complete system combines both contributions:

```text
Microphone
    |
    v
Faster-Whisper 
    |
    v
Recognized text
    |
    v
Llama 3.2 + NLU 
    |
    v
Parsing + Guardrails + Pydantic
    |
    v
Validated command
    |
    v
Home Assistant API Client
    |
    v
Simulated Home Assistant Server
    |
    v
Device action + execution status
```

The separation of responsibilities allows the speech recognition, language understanding, validation and device execution modules to be developed and tested independently.
## 11. Project report notes 

### Scope
This project adapts the task of Birkmose et al. (2025), "On-Device LLMs for Home Assistant" (WNUT 2025, https://aclanthology.org/2025.wnut-1.7/): a small language model running on CPU only turns a home request into a structured action. We do not repeat the paper's fine-tuning or quantization study. We use Llama 3.2 1B/3B through Ollama with a prompt, our own test sets (60 + 20 commands), and our guardrails as the proposed improvement. Our numbers are therefore not directly comparable with the paper's.

### Where things are (course structure -> our files)
| Course structure | Our file(s) |
| --- | --- |
| src/model.py | nlu/extractor.py, nlu/schema.py |
| src/baseline_eval.py | tests/eval_nlu.py ("model alone" rows) |
| src/amelioration.py | nlu/pipeline.py (room, device and value guardrails) |
| configs/default.yaml | Settings are in the code: temperature 0 (no random seed needed), JSON mode, default model llama3.2:1b, Whisper size via --model |
| notebooks/demo.ipynb | Not used. The live demo is `python web/app.py --model small` (http://127.0.0.1:5000) or `python main.py` |
| results/metrics.csv | results/metrics.csv (tables of the report) |

### Reproduce the tables
    python -m tests.eval_nlu llama3.2:1b
    python -m tests.eval_nlu llama3.2:3b
    python -m tests.eval_nlu llama3.2:3b tests/nlu_dataset_new.json
    python -m stt.transcribe

## 12. Authors

- [AminaMar](https://github.com/AminaMar)
- [labaninabila193-code](https://github.com/labaninabila193-code)
