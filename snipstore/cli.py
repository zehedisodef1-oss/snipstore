#!/usr/bin/env python3
"""SnipStore CLI - Your personal code snippet manager."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.syntax import Syntax
    from rich.prompt import Prompt, Confirm
    from rich import box
except ImportError:
    print("Error: 'rich' is required. Install with: pip install rich")
    sys.exit(1)

try:
    import requests
except ImportError:
    requests = None  # share command will warn

console = Console()

SNIPSTORE_DIR = Path.home() / ".snipstore"
SNIPSTORE_FILE = SNIPSTORE_DIR / "snippets.json"


def ensure_storage():
    """Create storage directory and file if they don't exist."""
    SNIPSTORE_DIR.mkdir(parents=True, exist_ok=True)
    if not SNIPSTORE_FILE.exists():
        save_data({"snippets": {}})


def load_data():
    """Load snippets from storage."""
    ensure_storage()
    try:
        with open(SNIPSTORE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {"snippets": {}}


def save_data(data):
    """Save snippets to storage."""
    SNIPSTORE_DIR.mkdir(parents=True, exist_ok=True)
    with open(SNIPSTORE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def copy_to_clipboard(text):
    """Copy text to system clipboard."""
    # Try xclip, xsel, wl-copy, pbcopy
    clippers = [
        (["xclip", "-selection", "clipboard"], "xclip"),
        (["xsel", "--clipboard", "--input"], "xsel"),
        (["wl-copy"], "wl-clipboard"),
        (["pbcopy"], "pbcopy (macOS)"),
    ]
    for cmd, name in clippers:
        if shutil.which(cmd[0]):
            try:
                proc = subprocess.run(cmd, input=text.encode(), check=True, capture_output=True)
                return True
            except subprocess.CalledProcessError:
                continue
    return False


def cmd_add(args):
    """Add a new snippet."""
    name = args.name
    data = load_data()

    if name in data["snippets"] and not getattr(args, "force", False):
        console.print(f"[yellow]⚠ Snippet '{name}' already exists. Use --force to overwrite.[/yellow]")
        return

    # Get code from stdin (pipe) or interactive input
    if not sys.stdin.isatty():
        code = sys.stdin.read()
    else:
        tags_str = ""
        if not args.tags:
            tags_str = Prompt.ask("[cyan]Tags (comma-separated)[/cyan]", default="")
        else:
            tags_str = ",".join(args.tags)

        console.print("[cyan]Enter your code (Ctrl+D or empty line twice to finish):[/cyan]")
        lines = []
        empty_count = 0
        while True:
            try:
                line = input()
                if line == "":
                    empty_count += 1
                    if empty_count >= 2:
                        break
                else:
                    empty_count = 0
                lines.append(line)
            except EOFError:
                break
        code = "\n".join(lines)

    if not code.strip():
        console.print("[red]✗ Empty snippet, not saved.[/red]")
        return

    # Detect language from content or args
    language = getattr(args, "language", None) or "text"
    if not getattr(args, "language", None):
        if code.strip().startswith("#!") and "python" in code.split("\n")[0]:
            language = "python"
        elif code.strip().startswith("#!") and "bash" in code.split("\n")[0]:
            language = "bash"
        elif code.strip().startswith("#!/bin/sh"):
            language = "bash"
        elif "def " in code or "import " in code or "print(" in code:
            language = "python"
        elif code.strip().startswith(("SELECT", "select")):
            language = "sql"
        elif any(code.strip().startswith(kw) for kw in ["function ", "const ", "let ", "var ", "=>", "import "]):
            language = "javascript"

    tags = []
    if args.tags:
        tags = [t.strip() for t in args.tags]
    elif not sys.stdin.isatty():
        pass  # no tags from pipe
    elif not tags_str:
        pass
    else:
        tags = [t.strip() for t in tags_str.split(",") if t.strip()]

    data["snippets"][name] = {
        "code": code,
        "language": language,
        "tags": tags,
        "created": datetime.now().isoformat(),
        "updated": datetime.now().isoformat(),
    }
    save_data(data)
    console.print(f"[green]✓ Snippet '{name}' saved![/green]")


def cmd_get(args):
    """Get and display a snippet, optionally copy to clipboard."""
    data = load_data()
    name = args.name

    if name not in data["snippets"]:
        console.print(f"[red]✗ Snippet '{name}' not found.[/red]")
        return

    snippet = data["snippets"][name]
    syntax = Syntax(snippet["code"], snippet.get("language", "text"), theme="monokai", line_numbers=True)
    console.print(Panel(syntax, title=f"[bold]{name}[/bold]", subtitle=f"lang: {snippet.get('language', 'unknown')} | tags: {', '.join(snippet.get('tags', []))}", border_style="blue"))

    if getattr(args, "copy", True):
        if copy_to_clipboard(snippet["code"]):
            console.print("[green]📋 Copied to clipboard![/green]")
        else:
            console.print("[yellow]⚠ Could not copy to clipboard (no clipboard tool found).[/yellow]")


def cmd_list(args):
    """List all snippets."""
    data = load_data()
    snippets = data["snippets"]

    if not snippets:
        console.print("[yellow]No snippets found. Use 'snip add' to create one.[/yellow]")
        return

    tag_filter = getattr(args, "tag", None)
    if tag_filter:
        snippets = {k: v for k, v in snippets.items() if tag_filter in v.get("tags", [])}
        if not snippets:
            console.print(f"[yellow]No snippets found with tag '{tag_filter}'.[/yellow]")
            return

    table = Table(title="📋 SnipStore", box=box.ROUNDED, show_lines=True)
    table.add_column("Name", style="cyan bold", no_wrap=True)
    table.add_column("Language", style="green")
    table.add_column("Tags", style="magenta")
    table.add_column("Updated", style="dim")

    for name, snip in sorted(snippets.items()):
        tags = ", ".join(snip.get("tags", []))
        updated = snip.get("updated", "")[:10]
        table.add_row(name, snip.get("language", "?"), tags, updated)

    console.print(table)
    console.print(f"[dim]{len(snippets)} snippet(s)[/dim]")


def cmd_search(args):
    """Search snippets by keyword."""
    data = load_data()
    keyword = args.keyword.lower()
    results = {}

    for name, snip in data["snippets"].items():
        searchable = f"{name} {snip['code']} {' '.join(snip.get('tags', []))}".lower()
        if keyword in searchable:
            results[name] = snip

    if not results:
        console.print(f"[yellow]No snippets matching '{args.keyword}'.[/yellow]")
        return

    console.print(f"[green]Found {len(results)} result(s) for '{args.keyword}':[/green]\n")
    for name, snip in results.items():
        preview = snip["code"][:80].replace("\n", " ↵ ")
        console.print(f"  [cyan]{name}[/cyan] — {preview}{'...' if len(snip['code']) > 80 else ''}")


def cmd_run(args):
    """Run a snippet."""
    data = load_data()
    name = args.name

    if name not in data["snippets"]:
        console.print(f"[red]✗ Snippet '{name}' not found.[/red]")
        return

    snippet = data["snippets"][name]
    lang = snippet.get("language", "text").lower()

    console.print(f"[cyan]▶ Running '{name}' ({lang})...[/cyan]\n")

    with tempfile.NamedTemporaryFile(mode="w", suffix=_get_suffix(lang), delete=False) as f:
        f.write(snippet["code"])
        tmpfile = f.name

    try:
        cmd = _get_run_cmd(lang, tmpfile, args.args)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.stdout:
            console.print(result.stdout)
        if result.stderr:
            console.print(f"[red]{result.stderr}[/red]")
        if result.returncode != 0:
            console.print(f"[red]Exit code: {result.returncode}[/red]")
    except subprocess.TimeoutExpired:
        console.print("[red]✗ Execution timed out (30s).[/red]")
    except Exception as e:
        console.print(f"[red]✗ Error: {e}[/red]")
    finally:
        os.unlink(tmpfile)


def _get_suffix(lang):
    return {
        "python": ".py", "bash": ".sh", "sh": ".sh", "javascript": ".js",
        "js": ".js", "ruby": ".rb", "perl": ".pl", "php": ".php",
    }.get(lang, ".txt")


def _get_run_cmd(lang, filepath, extra_args=None):
    extra = extra_args or []
    if lang in ("python", "py"):
        return ["python", filepath] + extra
    elif lang in ("bash", "sh", "shell"):
        return ["bash", filepath] + extra
    elif lang in ("javascript", "js", "node"):
        return ["node", filepath] + extra
    elif lang in ("ruby", "rb"):
        return ["ruby", filepath] + extra
    else:
        return ["sh", filepath] + extra


def cmd_export(args):
    """Export all snippets to JSON."""
    data = load_data()
    output = args.output or "snippets_export.json"

    with open(output, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    console.print(f"[green]✓ Exported {len(data['snippets'])} snippet(s) to {output}[/green]")


def cmd_import(args):
    """Import snippets from JSON."""
    filepath = args.file

    if not os.path.exists(filepath):
        console.print(f"[red]✗ File '{filepath}' not found.[/red]")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        imported = json.load(f)

    if "snippets" not in imported:
        console.print("[red]✗ Invalid format. Expected {'snippets': {...}}[/red]")
        return

    data = load_data()
    count = 0
    for name, snip in imported["snippets"].items():
        if name not in data["snippets"] or getattr(args, "force", False):
            data["snippets"][name] = snip
            count += 1
        else:
            console.print(f"[yellow]⏭ Skipping '{name}' (already exists, use --force to overwrite)[/yellow]")

    save_data(data)
    console.print(f"[green]✓ Imported {count} snippet(s)[/green]")


def cmd_share(args):
    """Share a snippet via paste.rs."""
    if requests is None:
        console.print("[red]✗ 'requests' library is required for sharing. Install with: pip install requests[/red]")
        return

    data = load_data()
    name = args.name

    if name not in data["snippets"]:
        console.print(f"[red]✗ Snippet '{name}' not found.[/red]")
        return

    snippet = data["snippets"][name]
    code = snippet["code"]

    try:
        resp = requests.post("https://paste.rs/", data=code.encode("utf-8"), timeout=15)
        if resp.status_code == 200:
            url = resp.text.strip()
            console.print(f"[green]✓ Snippet shared![/green]")
            console.print(f"[cyan]🔗 {url}[/cyan]")
            if copy_to_clipboard(url):
                console.print("[green]📋 Link copied to clipboard![/green]")
        else:
            console.print(f"[red]✗ Failed to share (HTTP {resp.status_code})[/red]")
    except Exception as e:
        console.print(f"[red]✗ Error sharing: {e}[/red]")


def cmd_delete(args):
    """Delete a snippet."""
    data = load_data()
    name = args.name

    if name not in data["snippets"]:
        console.print(f"[red]✗ Snippet '{name}' not found.[/red]")
        return

    if sys.stdin.isatty() and not getattr(args, "force", False):
        if not Confirm.ask(f"Delete snippet '{name}'?"):
            console.print("[yellow]Cancelled.[/yellow]")
            return

    del data["snippets"][name]
    save_data(data)
    console.print(f"[green]✓ Snippet '{name}' deleted.[/green]")


def cmd_edit(args):
    """Edit a snippet in your default editor."""
    data = load_data()
    name = args.name

    if name not in data["snippets"]:
        console.print(f"[red]✗ Snippet '{name}' not found.[/red]")
        return

    snippet = data["snippets"][name]
    editor = os.environ.get("EDITOR", os.environ.get("VISUAL", "nano"))

    with tempfile.NamedTemporaryFile(mode="w", suffix=_get_suffix(snippet.get("language", "txt")), delete=False) as f:
        f.write(snippet["code"])
        tmpfile = f.name

    try:
        subprocess.run([editor, tmpfile])
        with open(tmpfile, "r") as f:
            new_code = f.read()
        if new_code.strip():
            data["snippets"][name]["code"] = new_code
            data["snippets"][name]["updated"] = datetime.now().isoformat()
            save_data(data)
            console.print(f"[green]✓ Snippet '{name}' updated.[/green]")
        else:
            console.print("[yellow]Empty content, keeping original.[/yellow]")
    finally:
        os.unlink(tmpfile)


def main():
    parser = argparse.ArgumentParser(
        prog="snip",
        description="📋 SnipStore - Your personal code snippet manager",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  snip add my_func              Add a snippet interactively
  echo "print('hi')" | snip add greet  Add from pipe
  snip get my_func              View & copy a snippet
  snip list                     List all snippets
  snip search "database"        Search snippets
  snip run my_func              Execute a snippet
  snip export -o backup.json    Export snippets
  snip import backup.json       Import snippets
  snip share my_func            Share via paste.rs
  snip edit my_func             Edit in $EDITOR
  snip delete my_func           Delete a snippet
""",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # add
    p_add = subparsers.add_parser("add", help="Add a new snippet")
    p_add.add_argument("name", help="Snippet name")
    p_add.add_argument("-t", "--tags", nargs="*", help="Tags")
    p_add.add_argument("-l", "--language", help="Language (auto-detected if omitted)")
    p_add.add_argument("-f", "--force", action="store_true", help="Overwrite if exists")
    p_add.set_defaults(func=cmd_add)

    # get
    p_get = subparsers.add_parser("get", help="Get a snippet")
    p_get.add_argument("name", help="Snippet name")
    p_get.add_argument("--no-copy", action="store_true", help="Don't copy to clipboard")
    p_get.set_defaults(func=cmd_get)

    # list
    p_list = subparsers.add_parser("list", help="List all snippets")
    p_list.add_argument("-t", "--tag", help="Filter by tag")
    p_list.set_defaults(func=cmd_list)

    # search
    p_search = subparsers.add_parser("search", help="Search snippets")
    p_search.add_argument("keyword", help="Search keyword")
    p_search.set_defaults(func=cmd_search)

    # run
    p_run = subparsers.add_parser("run", help="Run a snippet")
    p_run.add_argument("name", help="Snippet name")
    p_run.add_argument("args", nargs="*", help="Arguments to pass")
    p_run.set_defaults(func=cmd_run)

    # export
    p_export = subparsers.add_parser("export", help="Export snippets")
    p_export.add_argument("-o", "--output", help="Output file (default: snippets_export.json)")
    p_export.set_defaults(func=cmd_export)

    # import
    p_import = subparsers.add_parser("import", help="Import snippets")
    p_import.add_argument("file", help="JSON file to import")
    p_import.add_argument("-f", "--force", action="store_true", help="Overwrite existing")
    p_import.set_defaults(func=cmd_import)

    # share
    p_share = subparsers.add_parser("share", help="Share snippet via paste.rs")
    p_share.add_argument("name", help="Snippet name")
    p_share.set_defaults(func=cmd_share)

    # delete
    p_del = subparsers.add_parser("delete", help="Delete a snippet")
    p_del.add_argument("name", help="Snippet name")
    p_del.add_argument("-f", "--force", action="store_true", help="Skip confirmation")
    p_del.set_defaults(func=cmd_delete)

    # edit
    p_edit = subparsers.add_parser("edit", help="Edit a snippet in $EDITOR")
    p_edit.add_argument("name", help="Snippet name")
    p_edit.set_defaults(func=cmd_edit)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    args.func(args)


if __name__ == "__main__":
    main()
