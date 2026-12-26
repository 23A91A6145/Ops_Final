from __future__ import annotations

COMMANDS: dict[str, list[str]] = {
    "start": ["--config", "--mock", "--host", "--port", "--help"],
    "stop": ["--config", "--force", "--help"],
    "restart": ["--config", "--mock", "--host", "--port", "--force", "--help"],
    "serve": ["--config", "--mock", "--host", "--port", "--help"],
    "status": ["--config", "--help"],
    "logs": ["--config", "--lines", "--follow", "--help"],
    "doctor": ["--config", "--bundle", "--preview", "--help"],
    "version": ["--json", "--help"],
    "update": ["--check", "--json", "--help"],
    "completion": ["bash", "zsh", "fish", "--help"],
    "purge": [
        "--config",
        "--logs",
        "--cache",
        "--reports",
        "--auth",
        "--all",
        "--yes",
        "--dry-run",
        "--help",
    ],
    "init": ["--config", "--root", "--name", "--help"],
    "keys": ["set", "list", "remove", "--help"],
    "models": ["refresh", "list", "--help"],
    "quota": ["--config", "--provider", "--model", "--help"],
    "plan": [
        "--config",
        "--deadline",
        "--root",
        "--session",
        "--private",
        "--allow-paid",
        "--mock",
        "--files",
        "--help",
    ],
    "task": ["submit", "status", "--help"],
    "explain": ["--last", "--session", "--request", "--limit", "--config", "--help"],
    "forecast": ["--config", "--provider", "--model", "--help"],
    "report": ["--config", "--days", "--limit", "--help"],
    "hub": [
        "catalog",
        "limits",
        "price",
        "bench",
        "news",
        "priors",
        "stale",
        "show",
        "schedule",
        "--help",
    ],
    "eval": ["--config", "--suite", "--mock", "--help"],
}

TOP_LEVEL = sorted(
    set(COMMANDS)
    | {
        "auth",
        "agent",
        "checkpoint",
        "context",
        "files",
        "gate",
        "index",
        "memory",
        "private",
        "smoke",
        "vars",
        "verify",
    }
)


def script(shell: str) -> str:
    if shell == "bash":
        return _bash()
    if shell == "zsh":
        return _zsh()
    if shell == "fish":
        return _fish()
    raise ValueError(f"unsupported shell: {shell}")


def _bash() -> str:
    cases = "\n".join(
        f'        {name}) opts="{" ".join(options)}" ;;'
        for name, options in sorted(COMMANDS.items())
    )
    return f"""# ops bash completion
_ops_completion() {{
    local cur prev command opts
    COMPREPLY=()
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    prev="${{COMP_WORDS[COMP_CWORD-1]}}"
    if [[ $COMP_CWORD -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "{" ".join(TOP_LEVEL)}" -- "$cur") )
        return 0
    fi
    command="${{COMP_WORDS[1]}}"
    case "$command" in
{cases}
        *) opts="" ;;
    esac
    if [[ "$prev" == "--config" || "$prev" == "--bundle" ]]; then
        COMPREPLY=( $(compgen -f -- "$cur") )
    else
        COMPREPLY=( $(compgen -W "$opts" -- "$cur") $(compgen -f -- "$cur") )
    fi
}}
complete -F _ops_completion ops
"""


def _zsh() -> str:
    commands = " ".join(TOP_LEVEL)
    pairs = "\n".join(
        f"        {name}) _arguments '*: :({' '.join(options)})' ;;"
        for name, options in sorted(COMMANDS.items())
    )
    return f"""#compdef ops
# ops zsh completion
_ops() {{
    local -a commands
    commands=({commands})
    if (( CURRENT == 2 )); then
        _describe 'command' commands
        return
    fi
    case "$words[2]" in
{pairs}
        *) _files ;;
    esac
}}
_ops "$@"
"""


def _fish() -> str:
    lines = ["# ops fish completion"]
    for name in TOP_LEVEL:
        lines.append(f"complete -c ops -f -n '__fish_use_subcommand' -a '{name}'")
    for name, options in sorted(COMMANDS.items()):
        for option in options:
            if option == "--help":
                continue
            if option.startswith("--"):
                flag = option[2:]
                lines.append(
                    f"complete -c ops -f -n '__fish_seen_subcommand_from {name}' -l '{flag}' -r"
                )
            else:
                lines.append(
                    f"complete -c ops -f -n '__fish_seen_subcommand_from {name}' -a '{option}'"
                )
    return "\n".join(lines) + "\n"
