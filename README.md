# 🛠️ Fixing Loop Agent

An autonomous AI agent that reviews, tests, and fixes code using **Design by Contract** principles. It critiques your code, rewrites it with preconditions and postconditions, runs the result locally, and if the tests fail, it reads the error and tries again until the code passes.

[![PyPI](https://img.shields.io/pypi/v/fixing-loop-agent)](https://pypi.org/project/fixing-loop-agent/)

## 🚀 Installation

Requires Python 3.10 or higher.

```bash
pip install fixing-loop-agent
```

To install from this repository instead (for development):

```bash
git clone https://github.com/andragon007/prototype-repository.git
cd prototype-repository
pip install -e .
```

## ⚙️ Setup

The tool uses your own AI API key, so it costs the author nothing and your key stays on your computer.

1. Get a free API key from the [Groq Console](https://console.groq.com/keys) (or use OpenAI).
2. Create a file named `.env` in the folder where you will run the tool. You can copy [`.env.example`](.env.example):

   ```text
   AI_PROVIDER=groq
   AI_API_KEY=your_api_key_here
   AI_MODEL=qwen/qwen3.8-27b
   ```

Instead of a `.env` file, you can set `AI_API_KEY` as a system environment variable once, and the tool will work in every folder, terminal, and IDE.

| Provider | Settings |
| :--- | :--- |
| **Groq** (default) | `AI_PROVIDER=groq`, key from [console.groq.com](https://console.groq.com/keys) |
| **OpenAI** | `AI_PROVIDER=openai`, key from [platform.openai.com](https://platform.openai.com/api-keys) |
| **Local (Ollama)** | `AI_PROVIDER=local`, no key needed, e.g. `AI_MODEL=llama3` |
| **Any OpenAI-compatible server** | Set `AI_BASE_URL` to the server's URL |

Optional: `AI_MAX_TOKENS` sets the longest answer the AI may send back (default `1000`). Free plans such as Groq's limit tokens per minute, so lower it if you see a "Request too large" error, or raise it for long files if your plan allows.

## 💻 Usage

```bash
fixing-loop-agent <file_path> [--lang <language>]
```

Examples:

```bash
fixing-loop-agent examples/hard_code.py
fixing-loop-agent examples/test.js --lang javascript
```

The language is detected from the file extension if you leave out `--lang`.

If your computer blocks `fixing-loop-agent.exe` (for example, an Application Control policy on a school or work PC), run the same tool through Python instead:

```bash
python -m fixing_loop_agent examples/hard_code.py
```

Your original file is never changed. When the agent succeeds, it saves the fixed version next to it as `fixed_<name>` (for example `examples/fixed_hard_code.py`).

## 🌐 Supported Languages

The agent tests the fixed code on your computer, so you need that language's runtime or compiler installed. If it's missing, the agent tells you what to install instead of crashing.

| Language | Extensions | Needs |
| :--- | :--- | :--- |
| Python | `.py` | Python (already installed) |
| JavaScript | `.js`, `.mjs` | [Node.js](https://nodejs.org/) |
| Java | `.java` | JDK (`javac` and `java`) |
| C++ | `.cpp`, `.cc`, `.cxx` | `g++` (e.g. MinGW-w64 on Windows) |
| C | `.c` | `gcc` |
| Go | `.go` | [Go](https://go.dev/) |
| Ruby | `.rb` | [Ruby](https://www.ruby-lang.org/) |

## 🔄 How It Works

1. **Critic:** The AI analyzes the code for missing preconditions, postconditions, and edge cases.
2. **Builder:** The AI rewrites the code to add those checks and a small test harness.
3. **Tester:** The tool runs the new code locally in a temporary folder.
4. **Loop:** If the run fails, the error is sent back to the AI, which tries again (up to 3 attempts).

> ⚠️ The tool runs AI-generated code on your computer. Only use it on code you trust.

## 📁 Project Structure

```text
fixing_loop_agent/
  __init__.py      Package marker and version
  cli.py           The agent: prompts, execution engine, agentic loop, CLI
examples/          Buggy sample files to try the agent on
pyproject.toml     Package configuration for pip and PyPI
.env.example       Template for your API settings
```

## 📦 Links

- **PyPI package:** [fixing-loop-agent](https://pypi.org/project/fixing-loop-agent/)
- **Source code:** [andragon007/prototype-repository](https://github.com/andragon007/prototype-repository)

## 👤 Author

andragon007
