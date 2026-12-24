<div align="center">

# 🎙️ Dictador

**Dictate into a document by voice, offline.**

Parakeet transcribes sentence by sentence on your own PC and, if you want, a small LLM corrects<br>
each paragraph while you keep talking. A white page, large text and one button to talk.

[Español](README.md) · **English**

![Dictador](docs/screenshot-en.png)

</div>

Everything happens on your own computer (it only needs a connection to download the models the first time). Interface and dictation in **English and Spanish**. Whatever isn't dictation (settings, glossary, reviewing corrections…) lives under the **More** button, out of the way.

## Download and install

Download **`Instalar Dictador.exe`** (~85 MB) from the [latest release](https://gitea.kobayashi82.net/Kobayashi82/Dictator/releases/latest).

It installs for the current user without asking for administrator rights, adds icons to the desktop and Start
menu, makes `.dictador` documents open with a double click and shows up in "Open with" for `.txt` files. The first time
the app opens, a **wizard** with large text:

1. says hello;
2. asks whether you want the **corrector** (if not, it isn't downloaded);
3. downloads what it needs with a single progress bar: ~2 GB with the corrector, ~0.7 GB without it;
4. tests the microphone;
5. explains how to use it in three steps.

If the connection drops, the download continues where it left off. The explanation can be shown again with
**More › Help** (or `F1`).

## How it works

```
Microphone → Silero VAD → sentences (short pause) → Parakeet → editor
                        → paragraph (long pause)  → queue → LLM → safeguard → editor
```

- **Talk:** one tap of the button (or `F9`, configurable) starts and another stops. If you hold it down, dictation
  stops when you let go.
- **Live text:** while you speak, what you are saying appears in grey italics at the end of the document. No need
  to wait for a pause to see it.
- **Short pause** (0.8 s): closes the sentence.
- **Long pause** (2.5 s), "new paragraph", `Ctrl+Enter` or stopping: closes the paragraph and sends it to the
  corrector.
- **Poetry:** its own, shorter pauses: 0.35 s closes the line (each on its own line) and 1.3 s the stanza.
- Each paragraph keeps the **original and the corrected text**. With **More › Highlight what was corrected**, a
  mark in the margin shows its state (blue = correcting, green = corrected, orange = correction discarded, purple =
  edited by hand); click it (or right-click) to see the changes, revert to the original or correct it again. Once you edit a paragraph by hand, the corrector leaves it
  alone.
- **Modes:** Text, Poetry, List and No correction.
- **Voice commands:** "new paragraph", "new stanza", "delete last sentence" / "scratch that", "title …". In
  Spanish: «punto y aparte», «nuevo párrafo», «nueva estrofa», «borra la última frase», «título …».
- **Special names and words** (glossary), general and per document, so that the corrector respects proper names and
  unusual vocabulary.
- Light and dark theme, following Windows by default. The window remembers its size and position.

## The corrector

It is optional: turn it on or off in **More › Settings › Corrector**. When off, what is heard is written as is and
nothing is loaded into memory. There you also download it (~1.3 GB) and choose where it runs: **Processor** or **Graphics
card** (Vulkan). It is Qwen3.5 2B with llama-server; Dictador starts and stops the server by itself, and opens
it again if it crashes. Measured on a
Ryzen 7 7800X3D: a 63-word paragraph in ~2 s on the processor.

It can also use an **external server**: any OpenAI-compatible endpoint, on this computer or another one on the
network. It is set in `%APPDATA%\Dictador\config.json` (`llm_base_url`, `llm_model`, `llm_api_key`, with
`managed_enabled: false`), and then it appears as a third option in Settings.

| Server | Typical base URL | Model |
|---|---|---|
| llama-swap | `http://localhost:8080/v1` | the entry name (see [llama-swap.yaml](docs/llama-swap.yaml)) |
| llama-server | `http://localhost:8080/v1` | any (it serves a single model) |
| Ollama | `http://localhost:11434/v1` | `qwen3.5-4b:latest`, etc. |
| LM Studio | `http://localhost:1234/v1` | the identifier LM Studio shows |

For a server on another computer, replace `localhost` with its IP (Ollama needs `OLLAMA_HOST=0.0.0.0` to listen
beyond localhost). With `llm_disable_thinking` (the default), each request carries `reasoning_effort: "none"`
(Ollama) and `chat_template_kwargs: {"enable_thinking": false}` (llama-server); if the server rejects them, Dictador
retries without them and adds `/no_think` to the prompt. Recommended: **Qwen3.5 2B** Q4_K_M on a modest machine,
Qwen3.5 4B if there is room.

**Hesitations:** when dictating, people correct themselves on the fly ("at eight, no, at nine"). What counts is the
last thing said. Clear cases (repetitions, self-corrections with "no", "I mean", "uh" in between, stray fillers) are
fixed by rules before calling the corrector, because small models tend to delete the good version instead of the
discarded one. Poetry is left untouched.

A **safeguard** rejects corrections that change the text too much (edit distance, length, number of lines) and
strips the usual preambles ("Here is…"). If the corrector fails or does not answer, dictation carries on and the
paragraph keeps Parakeet's text; it can be retried later from **More**.

## Files

- **Save** creates a **`.dictador`** document (JSON) with everything: each paragraph with its original, correction and
  status, the mode and the special names. When reopened, dictation continues at the end and any pending correction is
  finished.
- **Export** (`Ctrl+E`) makes a copy as **Word** (`.docx`), **PDF**, **text only** (`.txt`) or **Markdown** (`.md`).
- `.txt` and `.md` files can be opened too. A `.txt` is saved in the same file, with the text alone.
- If you save before the correction finishes, the file is updated when it arrives.
- **Transcribe files** (`Ctrl+T` or **More › Transcribe audio files**): choose one or more audio or video files
  (`.wav`, `.mp3`, `.ogg`, `.opus`, `.m4a`, `.flac`, `.mp4`…) and they are written into a new document, using the
  chosen mode and the corrector. With several, each one starts with its name as a title. "Stop" ends it and keeps
  what is already written.
- Recovery autosave every 60 s.
- Models in `%LOCALAPPDATA%\Dictador\models`, warnings and failures in `%LOCALAPPDATA%\Dictador\dictador.log` (never
  what you dictate); settings in `%APPDATA%\Dictador\config.json`.

## Shortcuts

| Shortcut | Action |
|---|---|
| `F9` | Start / stop talking (configurable) |
| `Ctrl+Enter` | New paragraph |
| `Ctrl+N` / `Ctrl+O` / `Ctrl+S` | New / open / save |
| `Ctrl+T` | Transcribe audio files |
| `Ctrl+E` | Export (Word, PDF, text or Markdown) |
| `Ctrl+P` | Print |
| `Ctrl++` / `Ctrl+-` | Larger / smaller text |
| `F1` | Show the explanation again |
| `Ctrl+,` | Settings |

## Development

Python 3.12, PySide6 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run dictador                          # the app
uv run dictador --fake-asr --fake-llm    # without microphone, models or LLM
uv run dictador --transcribe audio.mp3   # diagnostics: VAD + Parakeet on an audio file
uv run pytest                            # tests
```

Settings › Show advanced options › "Save the audio for diagnostics" records the audio and the per-frame voice
probability in `%LOCALAPPDATA%\Dictador\diagnostico`, to replay it later with `--transcribe`.

### Building the installer

```sh
uv run python installer/build.py
```

Builds `dist/Dictador/` with PyInstaller (without models) and packs it with Inno Setup 6
(`winget install JRSoftware.InnoSetup`) into `dist/Instalar Dictador.exe`. The installer script is
[installer/dictador.iss](installer/dictador.iss).

## Model licences

Parakeet TDT 0.6B v3 (NVIDIA, CC-BY-4.0, ONNX version by istupakov), Silero VAD (MIT), Qwen3.5 2B (Apache-2.0,
GGUF by unsloth), llama.cpp (MIT).
