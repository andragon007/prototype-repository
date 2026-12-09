import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import typer
from dotenv import load_dotenv
from openai import OpenAI, OpenAIError, RateLimitError
from yaspin import yaspin
from yaspin.spinners import Spinners

# 1. Configuration
# Settings come from a .env file in the folder you run the tool from,
# or from your system environment variables.
load_dotenv(dotenv_path=os.path.join(os.getcwd(), ".env"))

DEFAULT_MODEL = "qwen/qwen3.8-27b"
# Longest answer the AI may send back. Free plans limit tokens per minute
# (Groq's free tier allows 1000 for some models), so keep this at or below that.
DEFAULT_MAX_TOKENS = 1000
CRITIQUE_MAX_TOKENS = 500  # The critique is a short list, so it needs less
RATE_LIMIT_RETRIES = 3
PROVIDER_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "local": "http://localhost:11434/v1",  # Ollama's OpenAI-compatible server
}

# File extension -> language name used in the prompts
EXTENSION_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "c",
    ".go": "go",
    ".rb": "ruby",
}

RUNTIME_NAMES = {
    ".py": "Python",
    ".js": "Node.js",
    ".mjs": "Node.js",
    ".java": "javac (Java Compiler)",
    ".cpp": "g++ (C++ Compiler)",
    ".cc": "g++ (C++ Compiler)",
    ".cxx": "g++ (C++ Compiler)",
    ".c": "gcc (C Compiler)",
    ".go": "Go",
    ".rb": "Ruby",
}


def get_client():
    """Create the AI client, or explain how to set it up if the key is missing."""
    provider = os.getenv("AI_PROVIDER", "groq").lower()
    api_key = os.getenv("AI_API_KEY")
    base_url = os.getenv("AI_BASE_URL") or PROVIDER_URLS.get(provider, PROVIDER_URLS["groq"])

    if not api_key:
        if provider == "local":
            api_key = "ollama"  # Local servers do not check the key
        else:
            typer.secho("Error: No API key found.", fg=typer.colors.RED, bold=True)
            typer.echo(
                "Set AI_API_KEY in a .env file in this folder, or as a system environment variable.\n"
                "Example .env:\n"
                "  AI_PROVIDER=groq\n"
                "  AI_API_KEY=your_api_key_here\n"
                "Get a free Groq key at https://console.groq.com/keys"
            )
            raise typer.Exit(code=1)

    return OpenAI(api_key=api_key, base_url=base_url)


# 2. The Agent's Brain (Prompts)
CRITIC_PROMPT = """
You are an expert Code Reviewer. Analyze the following {language} code.
Identify missing preconditions (input validation), postconditions (output validation), and potential edge cases.
Output a brief list of the flaws you found.
"""

BUILDER_PROMPT = """
You are an expert Software Engineer practicing "Design by Contract".
Based on the flaws identified, rewrite the {language} code.
RULES:
1. Add assert/exception checks at the start of functions for PRECONDITIONS.
2. Add checks before returns for POSTCONDITIONS.
3. Add a test harness at the bottom with 3 test cases.
4. The program must exit successfully when all tests pass.
Output ONLY the valid, executable {language} code. No markdown formatting.
"""


def max_tokens_setting():
    """Read AI_MAX_TOKENS from the settings, falling back to the default."""
    value = os.getenv("AI_MAX_TOKENS", "")
    try:
        return max(1, int(value)) if value.strip() else DEFAULT_MAX_TOKENS
    except ValueError:
        typer.secho(f"Ignoring AI_MAX_TOKENS={value!r}: it must be a whole number.", fg=typer.colors.YELLOW)
        return DEFAULT_MAX_TOKENS


def retry_after_seconds(error):
    """How long the provider asks us to wait before trying again."""
    try:
        return min(max(float(error.response.headers.get("retry-after")), 1.0), 60.0)
    except (AttributeError, TypeError, ValueError):
        return 20.0


def ask_model(client, model_name, system_prompt, user_content, max_tokens, spinner=None):
    """Send one request to the AI model and return its text answer."""
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.2,
                max_tokens=max_tokens,
                timeout=60,
            )
            break
        except RateLimitError as e:
            message = str(e)
            too_large = "too large" in message.lower() or "max_tokens" in message.lower()
            if too_large or attempt == RATE_LIMIT_RETRIES:
                typer.secho(f"\nAI request failed: {message}", fg=typer.colors.RED, bold=True)
                typer.echo(
                    "Your AI plan's rate limit was reached. Wait a minute and try again, "
                    "or set a lower AI_MAX_TOKENS in your .env (for example AI_MAX_TOKENS=800)."
                )
                raise typer.Exit(code=1)
            wait = retry_after_seconds(e)
            note = f"Rate limit reached, waiting {wait:.0f}s before retrying..."
            if spinner:
                original_text = spinner.text
                spinner.text = note
                time.sleep(wait)
                spinner.text = original_text
            else:
                typer.echo(note)
                time.sleep(wait)
        except OpenAIError as e:
            typer.secho(f"\nAI request failed: {e}", fg=typer.colors.RED, bold=True)
            typer.echo(
                "Check your AI_API_KEY and AI_MODEL. If the model was decommissioned, "
                "pick a current one from your provider's model list."
            )
            raise typer.Exit(code=1)

    choice = response.choices[0]
    text = strip_thinking(choice.message.content or "")
    if getattr(choice, "finish_reason", None) == "length":
        typer.secho(
            f"\nNote: the AI's answer was cut off at {max_tokens} tokens. "
            "For long files, raise AI_MAX_TOKENS if your plan allows it.",
            fg=typer.colors.YELLOW,
        )
    return text


def strip_thinking(text):
    """Remove <think>...</think> reasoning that some models (like Qwen) include."""
    return re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.DOTALL).strip()


def strip_markdown(text):
    """Return the code inside the first ``` block, or the text itself if there is none."""
    match = re.search(r"```[\w+#.-]*[ \t]*\r?\n(.*?)```", text, re.DOTALL)
    return match.group(1) if match else text


def java_class_name(code):
    """Java needs the file named after its public class (e.g. Test.java)."""
    match = re.search(r"public\s+(?:final\s+|abstract\s+)*class\s+(\w+)", code)
    if not match:
        match = re.search(r"class\s+(\w+)", code)
    return match.group(1) if match else "Main"


# 3. Local Execution Engine (Python, JavaScript, Java, C, C++, Go, Ruby)
def execute_locally(code, extension):
    """Run the code in a temporary folder. Returns (success, error_message)."""
    temp_dir = tempfile.mkdtemp(prefix="fixing_loop_")
    base_name = java_class_name(code) if extension == ".java" else "main"
    source_file = os.path.join(temp_dir, base_name + extension)
    exe_file = os.path.join(temp_dir, "program.exe" if os.name == "nt" else "program")

    with open(source_file, "w", encoding="utf-8") as f:
        f.write(code)

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    def run(cmd, timeout):
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=temp_dir)

    try:
        # Interpreted languages: run the file directly
        if extension == ".py":
            cmd = [sys.executable, source_file]  # The same Python that runs this tool
        elif extension in (".js", ".mjs"):
            cmd = ["node", source_file]
        elif extension == ".rb":
            cmd = ["ruby", source_file]
        elif extension == ".go":
            cmd = ["go", "run", source_file]

        # Compiled languages: build first, then run
        elif extension in (".c", ".cpp", ".cc", ".cxx"):
            compiler = "gcc" if extension == ".c" else "g++"
            compile_result = run([compiler, source_file, "-o", exe_file], timeout=60)
            if compile_result.returncode != 0:
                return False, f"Compilation Error: {compile_result.stderr.strip()}"
            cmd = [exe_file]

        elif extension == ".java":
            compile_result = run(["javac", source_file], timeout=60)
            if compile_result.returncode != 0:
                return False, f"Compilation Error: {compile_result.stderr.strip()}"
            cmd = ["java", "-cp", temp_dir, base_name]

        else:
            return False, f"Local execution not supported for '{extension}' yet."

        result = run(cmd, timeout=10)
        if result.returncode == 0:
            return True, ""
        return False, result.stderr.strip() or result.stdout.strip() or f"Exited with code {result.returncode}"

    except FileNotFoundError:
        runtime = RUNTIME_NAMES.get(extension, f"Runtime for '{extension}'")
        return False, f"Error: {runtime} not found. Please install it to test {extension} files locally."
    except subprocess.TimeoutExpired:
        return False, "Execution timed out (infinite loop?)."
    except Exception as e:
        return False, str(e)
    finally:
        # Clean up the temporary folder so we don't clutter the computer
        shutil.rmtree(temp_dir, ignore_errors=True)


def fixed_file_path(file_path):
    """Save next to the original: src/app.py -> src/fixed_app.py"""
    folder, name = os.path.split(file_path)
    return os.path.join(folder, "fixed_" + name)


# 4. The Agent Logic (The Agentic Loop)
def run_agent(file_path, language):
    client = get_client()
    model_name = os.getenv("AI_MODEL", DEFAULT_MODEL)
    max_tokens = max_tokens_setting()

    with open(file_path, "r", encoding="utf-8") as f:
        original_code = f.read()

    _, extension = os.path.splitext(file_path)
    extension = extension.lower()

    # 1. The Initial Critique
    with yaspin(Spinners.dots, text=f"🔍 Analyzing {language} code...") as sp:
        critique = ask_model(
            client, model_name, CRITIC_PROMPT.format(language=language), original_code,
            max_tokens=min(CRITIQUE_MAX_TOKENS, max_tokens), spinner=sp,
        )
        sp.ok("✅")

    typer.secho("--- CRITIQUE ---", fg=typer.colors.YELLOW)
    typer.echo(critique)

    # 2. The Agentic Loop
    max_retries = 3
    error_feedback = ""

    for attempt in range(1, max_retries + 1):
        typer.echo(f"\n🛠️ Builder Attempt {attempt}/{max_retries}...")

        prompt_content = f"Original Code:\n{original_code}\n\nCritique:\n{critique}"
        if error_feedback:
            prompt_content += f"\n\nPREVIOUS ERROR: {error_feedback}\nPlease fix this specific error."

        with yaspin(Spinners.line, text="🤖 Generating fix...") as sp:
            answer = ask_model(
                client, model_name, BUILDER_PROMPT.format(language=language), prompt_content,
                max_tokens=max_tokens, spinner=sp,
            )
            sp.ok("✅")

        refactored_code = strip_markdown(answer)

        typer.echo("🧪 Running local tests...")
        success, error = execute_locally(refactored_code, extension)

        if success:
            typer.secho("\n[SUCCESS] Agent successfully fixed the code!", fg=typer.colors.GREEN, bold=True)
            output_path = fixed_file_path(file_path)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(refactored_code)
            typer.secho(f"💾 Saved fixed code to '{output_path}'", fg=typer.colors.GREEN)
            return

        typer.secho(f"[FAILED] {error}", fg=typer.colors.RED)
        error_feedback = error

    typer.secho("\n⚠️ Agent reached maximum retries without success.", fg=typer.colors.RED, bold=True)
    raise typer.Exit(code=1)


# 5. The CLI Interface
app = typer.Typer(help="Fixing Loop Agent - Autonomous AI Code Revision")


@app.command()
def review(
    file_path: str = typer.Argument(..., help="The path to the code file you want to review."),
    language: str = typer.Option(
        None,
        "--lang",
        "-l",
        help="The programming language (python, javascript, java, cpp, c, go, ruby). "
        "Detected from the file extension if left out.",
    ),
):
    """
    Review and fix code using Design by Contract principles.
    """
    if not os.path.isfile(file_path):
        typer.secho(f"Error: File '{file_path}' not found.", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    if not language:
        extension = os.path.splitext(file_path)[1].lower()
        language = EXTENSION_LANGUAGES.get(extension, "python")

    run_agent(file_path, language)


if __name__ == "__main__":
    app()
