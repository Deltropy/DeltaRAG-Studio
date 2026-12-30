"""Generate shell completion scripts dynamically from the argparse command tree."""

from __future__ import annotations

import argparse

SUPPORTED_SHELLS = ("bash", "zsh", "fish", "powershell")


def _extract_tree(
    parser: argparse.ArgumentParser,
) -> tuple[list[str], list[str], dict[str, tuple[list[str], list[str], str]]]:
    """Return (top_options, top_commands, {cmd: (subcommands, options, help)})."""
    top_opts: list[str] = []
    for action in parser._actions:
        top_opts.extend(action.option_strings)

    top_cmds: list[str] = []
    cmd_details: dict[str, tuple[list[str], list[str], str]] = {}
    if parser._subparsers is not None:
        for group in parser._subparsers._group_actions:
            if not isinstance(group, argparse._SubParsersAction):
                continue
            help_map = {a.dest: (a.help or "") for a in group._choices_actions}
            for name, sub in group.choices.items():
                if name in cmd_details:
                    continue
                top_cmds.append(name)
                sub_opts: list[str] = []
                for act in sub._actions:
                    sub_opts.extend(act.option_strings)
                sub_cmds: list[str] = []
                if sub._subparsers is not None:
                    for sub_group in sub._subparsers._group_actions:
                        if isinstance(sub_group, argparse._SubParsersAction):
                            sub_cmds.extend(sub_group.choices.keys())
                cmd_details[name] = (
                    sorted(set(sub_cmds)),
                    sorted(set(sub_opts)),
                    help_map.get(name, ""),
                )
    return sorted(set(top_opts)), top_cmds, cmd_details


def generate_completion(parser: argparse.ArgumentParser, shell: str) -> str:
    """Build a completion script for bash, zsh, fish, or powershell."""
    if shell not in SUPPORTED_SHELLS:
        raise ValueError(f"Unsupported shell: {shell}")
    top_opts, top_cmds, details = _extract_tree(parser)
    if shell == "bash":
        return _bash(top_opts, top_cmds, details)
    if shell == "zsh":
        return _zsh(top_opts, top_cmds, details)
    if shell == "fish":
        return _fish(top_opts, top_cmds, details)
    return _powershell(top_opts, top_cmds, details)


def _bash(
    top_opts: list[str],
    top_cmds: list[str],
    details: dict[str, tuple[list[str], list[str], str]],
) -> str:
    cases = []
    for cmd in top_cmds:
        subs, opts, _ = details[cmd]
        words = " ".join(subs + opts)
        cases.append(f'        {cmd}) COMPREPLY=( $(compgen -W "{words}" -- "$cur") ); return ;;')
    case_block = "\n".join(cases)
    top_words = " ".join(top_cmds + top_opts)
    return f"""# Bash completion for deltarag — add to ~/.bashrc:
#   eval "$(deltarag completion bash)"
_deltarag_completions() {{
    local cur prev cmd
    COMPREPLY=()
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    cmd="${{COMP_WORDS[1]}}"
    if [[ $COMP_CWORD -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "{top_words}" -- "$cur") )
        return
    fi
    case "$cmd" in
{case_block}
    esac
}}
complete -F _deltarag_completions deltarag
"""


def _zsh(
    top_opts: list[str],
    top_cmds: list[str],
    details: dict[str, tuple[list[str], list[str], str]],
) -> str:
    cmd_lines = []
    for cmd in top_cmds:
        _, _, desc = details[cmd]
        safe = desc.replace("'", "''")
        cmd_lines.append(f"        '{cmd}:{safe}'")
    sub_cases = []
    for cmd in top_cmds:
        subs, opts, _ = details[cmd]
        words = " ".join(subs + opts)
        sub_cases.append(f"        {cmd}) _values 'args' {words} ;;")
    return f"""#compdef deltarag
# Zsh completion for deltarag — add to ~/.zshrc:
#   eval "$(deltarag completion zsh)"
_deltarag() {{
    local -a commands
    commands=(
{chr(10).join(cmd_lines)}
    )
    if (( CURRENT == 2 )); then
        _describe 'command' commands
        return
    fi
    case "$words[2]" in
{chr(10).join(sub_cases)}
    esac
}}
compdef _deltarag deltarag
"""


def _fish(
    top_opts: list[str],
    top_cmds: list[str],
    details: dict[str, tuple[list[str], list[str], str]],
) -> str:
    lines = [
        "# Fish completion for deltarag — save to ~/.config/fish/completions/deltarag.fish",
        "complete -c deltarag -e",
    ]
    for cmd in top_cmds:
        _, _, desc = details[cmd]
        safe = desc.replace("'", "\\'")
        lines.append(f"complete -c deltarag -n '__fish_use_subcommand' -a '{cmd}' -d '{safe}'")
    for cmd in top_cmds:
        subs, opts, _ = details[cmd]
        for sub in subs:
            lines.append(f"complete -c deltarag -n '__fish_seen_subcommand_from {cmd}' -a '{sub}'")
        for opt in opts:
            if opt.startswith("--"):
                lines.append(f"complete -c deltarag -n '__fish_seen_subcommand_from {cmd}' -l '{opt[2:]}'")
    for opt in top_opts:
        if opt.startswith("--"):
            lines.append(f"complete -c deltarag -l '{opt[2:]}'")
    return "\n".join(lines) + "\n"


def _powershell(
    top_opts: list[str],
    top_cmds: list[str],
    details: dict[str, tuple[list[str], list[str], str]],
) -> str:
    entries = []
    for cmd in top_cmds:
        subs, opts, _ = details[cmd]
        quoted = ", ".join(f"'{w}'" for w in (subs + opts))
        entries.append(f"        '{cmd}' = @({quoted})")
    top_quoted = ", ".join(f"'{w}'" for w in (top_cmds + top_opts))
    return f"""# PowerShell completion for deltarag — add to $PROFILE:
#   deltarag completion powershell | Out-String | Invoke-Expression
Register-ArgumentCompleter -Native -CommandName deltarag -ScriptBlock {{
    param($wordToComplete, $commandAst, $cursorPosition)
    $tokens = $commandAst.CommandElements | ForEach-Object {{ $_.Extent.Text }}
    $top = @({top_quoted})
    $sub = @{{
{chr(10).join(entries)}
    }}
    $candidates = if ($tokens.Count -le 2) {{ $top }} elseif ($sub.ContainsKey($tokens[1])) {{ $sub[$tokens[1]] }} else {{ @() }}
    $candidates | Where-Object {{ $_ -like "$wordToComplete*" }} | ForEach-Object {{
        [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)
    }}
}}
"""
