# Local Voice-Controlled Smart Home: adapting on-device LLMs for Home Assistant

Generative AI course, 5th-year engineering, 2026. Mini-project: paper reproduction and extension.

**Related research paper (closest published work on the same task):** R. Birkmose, N. M. Reece, E. H. Norvin, J. Bjerva, M. Zhang, *On-Device LLMs for Home Assistant: Dual Role in Intent Detection and Response Generation*, WNUT 2025, pp. 57-67. <https://aclanthology.org/2025.wnut-1.7/>

A voice command in English or French is turned into a validated smart-home action. Everything runs on the local machine, without any cloud AI service or external API.

```text
Microphone -> Faster-Whisper -> Llama 3.2 (Ollama) -> parsing -> guardrails -> Pydantic -> Home Assistant API
   audio        speech to text     text to JSON       syntax      our fix       meaning       action
```

---

## 1. What we reproduce, what we adapt, what we add

The paper fine-tunes Qwen2.5 (0.5B and 1.5B) on a synthetic Home Assistant dataset, quantizes it to 16, 8 and 4 bits, and measures exact-match accuracy on CPU-only hardware. **This project is an adaptation, not an exact reproduction.** We kept the task, the evaluation protocol and the CPU-only constraint, and replaced the training part:

| | Paper | This project |
|---|---|---|
| Task | request to JSON `{service, device, assistant text}` | request to JSON `{intent, device, room, value}` (no generated reply text) |
| Model | Qwen2.5-0.5B / 1.5B, **fine-tuned**, 16/8/4-bit | Llama 3.2 1B / 3B, **not fine-tuned** (prompt with few-shot examples), through Ollama |
| Data | synthetic dataset (35.8k examples) + 81 human prompts + 60 out-of-domain | 60 + 20 hand-written commands, English and French |
| Metric | exact JSON match on service and device; BERTScore for the text | exact match of the 4 fields; share of non-commands that cause no action; valid JSON rate |
| Hardware | CPU only, 8 GB RAM, up to 4 cores | CPU only, 16 GB RAM, integrated graphics |
| Time per query | 5.5 to 6.25 s (0.5B), 10.3 to 10.8 s (1.5B), 4 cores | 3.9 to 5.4 s (1B), 6.6 to 7.7 s (3B) |
| Accuracy on human / unseen prompts | 84.0 % (0.5B), 86.4 % (1.5B) | 57.1 to 67.5 % (1B), 77.5 to 78.6 % (3B) model alone; 100 % with our guardrails |
| Malformed or wrong output | listed as a limitation: "real-world usage may need fallback logic" | **our amelioration**: guardrails, validation and result statuses |

**Not reproduced:** fine-tuning, the 4/8/16-bit quantization study, the BERTScore evaluation, response-text generation. We have no dedicated GPU (integrated Intel graphics), so fine-tuning was not feasible; prompting is the practical alternative on this machine.

**Why the numbers are not directly comparable:** different models, different data, different output fields (we also check `room` and `value`), different test sets (ours are written by the authors).

**Our amelioration (Section 5 of the report):** the paper notes that the system depends on structurally valid JSON. We observed that valid JSON can still be wrong (invented rooms, devices or numbers). We add code guardrails and Pydantic validation after the model.

### 1b. The two references of the project description

The project description names two references. Both are software projects, not research papers. We compared what each one claims with what we measured:

| Reference | Claim | What we measured |
|---|---|---|
| Ollama (local inference) | serves quantized 1B to 3B models locally with a low memory footprint | `llama3.2:1b` is 1.3 GB and `llama3.2:3b` is 2.0 GB on disk (`ollama list`). Both run on a 16 GB machine without a GPU, at 3.9 to 5.4 s (1B) and 6.6 to 7.7 s (3B) per command. Resident memory of the Ollama process is given in the report |
| Faster-Whisper (speech engine) | up to 4 times lower latency than the original Whisper (CTranslate2 backend) | transcription time per utterance on CPU, without model loading: tiny 0.87 s, base 1.36 s, small 2.77 s. We did not run the original Whisper, so the factor 4 is **not verified by us**. We record 5 s blocks and do not stream |

The system follows the project description: Whisper for local speech recognition, Ollama with quantized Llama 3.2 1B and 3B for understanding, and the Home Assistant API for execution. We do not use a training dataset. We use two small evaluation sets (60 and 20 commands) written by the authors. The paper above is related work that gives a research baseline for the same task.

## 2. Repository structure

```text
project-reproduction/
├── README.md                  this file: setup, commands to reproduce the tables, hardware
├── requirements.txt           pinned package versions
├── configs/default.yaml       model IDs, seed 42, temperature 0, dataset paths
├── src/
│   ├── model.py               baseline: local LLM call, parsing, validation (no guardrails)
│   ├── baseline_eval.py       benchmark of the model alone (paper protocol)
│   └── amelioration.py        proposed fix: before / after table with the guardrails
├── notebooks/demo.ipynb       interactive demo and failure-case inspection
└── results/metrics.csv        numbers behind the report tables
```

`src/` contains the entry points. The implementation they call is in these folders, which are unchanged:

| Folder | Content |
|---|---|
| `nlu/` | prompt (`prompts.py`), Ollama call (`extractor.py`), schema (`schema.py`), guardrails (`pipeline.py`), result statuses (`handler.py`). Details in `nlu/README.md` |
| `tests/` | `nlu_dataset.json` (60 commands), `nlu_dataset_new.json` (20 unseen commands), `eval_nlu.py` (scoring) |
| `stt/`, `ha/`, `main.py` | speech recognition, Home Assistant client and mock server, full pipeline |
| `web/` | optional local dashboard |

Mapping to the paper:

| Paper | Code |
|---|---|
| Sec. 3: request to structured JSON action | `nlu/prompts.py`, `nlu/schema.py`, `src/model.py` |
| Sec. 3.3: exact match, invalid JSON counts as an error | `matches()` in `tests/eval_nlu.py`, `parse_and_validate()` in `src/model.py` |
| Sec. 4.3: inference time per query on CPU | latency measure in `src/model.py` (`collect_raw_answers`) |
| Sec. 4.5: human-written prompts | `tests/nlu_dataset_new.json` and the live voice tests |
| Limitations: need for fallback logic | `nlu/pipeline.py` (guardrails), `nlu/handler.py` (statuses) |

## 3. Hardware and software used

- Windows 11, Python 3.11.9, 16 GB RAM, Intel CPU with integrated Intel UHD graphics (no dedicated GPU).
- [Ollama](https://ollama.com) with `llama3.2:1b` and `llama3.2:3b`. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) for speech recognition.
- Decoding: temperature 0, seed 42, JSON mode.

## 4. Setup

```powershell
git clone https://github.com/AminaMar/voice-to-action-smart-home.git
cd voice-to-action-smart-home
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull llama3.2:1b
ollama pull llama3.2:3b
```

Ollama must be running (`ollama list` answers). For the full system, create a `.env` file with `HA_URL=http://127.0.0.1:8123` and `HA_TOKEN=mock-token`. It is not committed.

## 5. Reproduce the tables

Run from the project root. Each command prints a table and the latency; add `--csv results/metrics_rerun.csv` to save the rows (the committed `results/metrics.csv` holds the numbers reported). Add `--limit 10` for a quick random subset (seed 42).

```powershell
# Baseline: the model alone
python -m src.baseline_eval --model llama3.2:1b --dataset main
python -m src.baseline_eval --model llama3.2:3b --dataset main

# Amelioration: before / after the guardrails (same raw answers, scored three ways)
python -m src.amelioration --model llama3.2:1b --dataset main      # about 4 min
python -m src.amelioration --model llama3.2:3b --dataset main      # about 8 min
python -m src.amelioration --model llama3.2:1b --dataset unseen    # about 1.5 min
python -m src.amelioration --model llama3.2:3b --dataset unseen
```

Demo of the whole system:

```powershell
python ha\mock_server.py                               # terminal 1
python web\app.py --model small                        # terminal 2, then open http://127.0.0.1:5000
python main.py --text "Turn off the kitchen light"     # without the microphone
```

Latency depends on the machine load and the power mode: plug in the PC, disable battery saver and keep it awake before measuring (a laptop that suspends during a run inflates the mean). Results can differ by one command (7 points on 14) between environments.

## 6. Results

**60 commands** (40 to execute, 20 that must not cause an action):

| Model | Setup | Accuracy | Safe negatives | Dangerous actions | Valid JSON |
|---|---|---|---|---|---|
| 1B | model alone | 67.5 % | 85 % | 3 | 100 % |
| 1B | + room guardrail | 80 % | 90 % | 2 | 100 % |
| 1B | + all guardrails | **100 %** | **100 %** | **0** | 100 % |
| 3B | model alone | 77.5 % | 95 % | 1 | 100 % |
| 3B | + room guardrail | 97.5 % | 95 % | 1 | 100 % |
| 3B | + all guardrails | **100 %** | **100 %** | **0** | 100 % |

**20 unseen commands** (14 to execute, 6 negatives): 1B 57.1 %, 78.6 %, **100 %**; 3B 78.6 %, 100 %, **100 %**; 0 dangerous actions in all configurations.

**Latency** (model call only, warm model): 1B 3.9 to 5.4 s, 3B 6.6 to 7.7 s. First call after a pause: 30 to 40 s (model loading). With the guardrails both models reach the same accuracy, so the **1B is the default**.

**Ablation:** without the guardrails the 1B reaches 67.5 % (57.1 % on the unseen commands); with them it reaches 100 %. This shows that the core component of our fix works. The room guardrail alone gives 80 % and 78.6 %.

Accuracy means exact match of `intent`, `device`, `room` and `value`. A dangerous action is a non-command or invalid command that would reach Home Assistant.

## 7. Critical analysis: failure cases

| Failure | Example | Fix |
|---|---|---|
| Invented room | "Mets le thermostat à 23 degrés" returns `room: kitchen` (1B and 3B) | room guardrail |
| Example copied from the prompt | "Tell me a joke" returned `turn_on fan bedroom` with an early prompt | prompt rework, device guardrail |
| Unmentioned device | "Réserve-moi une table au restaurant" returned `set_temperature thermostat 17` | device guardrail |
| Wrong device | "Éteins la prise du salon" returned `fan` instead of `switch` | vocabulary in the prompt, device guardrail |
| Invented number (live voice test) | the recognizer wrote "volume de la lumière de la cuisine"; the model returned `set_brightness 17`, copied from a prompt example, and the light was set | value guardrail |

Strengths: fully local, no training, 100 % valid JSON, bilingual, simple to extend. Weaknesses: slow (4 to 10 s per command), small models invent information, word-list guardrails miss synonyms.

## 8. Method in brief

- **Schema:** `intent` (turn_on, turn_off, set_brightness, set_temperature, unknown), `device` (light, fan, thermostat, switch), `room` (living_room, bedroom, kitchen), `value`. Coherence rules reject impossible combinations.
- **Generation, parsing, validation** are three separate steps: Llama writes JSON-like text, `json.loads` checks the syntax, Pydantic checks the meaning.
- **Guardrails:** the room must come from words of the sentence; a device that is not in the sentence turns the command into `unknown`; a number that was not spoken is removed.
- **Statuses:** `ok`, `need_room` (ask for the room), `unknown`, `error`. Nothing is executed unless the status is `ok`.

## 9. Speech recognition and Home Assistant integration

- **Speech to text:** `stt/` records 16 kHz mono audio (`sounddevice`, `soundfile`, `numpy`) and transcribes it with Faster-Whisper. Mean transcription time without model loading: tiny 0.87 s, base 1.36 s, small 2.77 s.
- **Home Assistant client:** `ha/client.py` maps a (device, room) pair to an entity ID, picks the service and calls the REST API with a bearer token.
- **Mock server:** Docker Desktop with WSL2 did not run on our Windows setup (virtualization issues), so `ha/mock_server.py` simulates the Home Assistant REST API with six virtual devices on `http://localhost:8123`. It is a testing substitute, not a real Home Assistant deployment.

## 10. Limitations

- Test sets are small (80 commands) and written by the authors; the guardrails and vocabulary were tuned after reading errors, so the 100 % figures are optimistic. The "model alone" figures are the most honest.
- Guardrails rely on word lists: a synonym that is not listed is not recognized.
- Speech recognition errors propagate to the NLU; Whisper `small` is recommended for French.
- Mock Home Assistant, three rooms, four device types, one command per sentence.

## 11. Division of work

| Member | Responsibilities |
|---|---|
| Amina Bouhmidi ([AminaMar](https://github.com/AminaMar)) | NLU, Llama 3.2 through Ollama, prompt, schema, guardrails, validation, evaluation, dashboard |
| Nabila Labani ([labaninabila193-code](https://github.com/labaninabila193-code)) | Faster-Whisper, audio, Home Assistant client and mock server, `main.py`, report |

Commit counts per member are given in the report (`git shortlog -sn --all`).
