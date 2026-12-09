"""Lets you run the tool with `python -m fixing_loop_agent`.

Useful when a security policy blocks the fixing-loop-agent.exe shortcut.
"""

from fixing_loop_agent.cli import app

if __name__ == "__main__":
    app(prog_name="fixing-loop-agent")
