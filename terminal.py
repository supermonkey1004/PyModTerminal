import difflib
import os
import subprocess
import sys

COMMANDS = ["install", "uninstall", "update", "update-all", "list",
            "clear", "cd", "run", "help", "exit"]


def pip(*args):
    """Run pip using the same Python that is running this script."""
    cmd = [sys.executable, "-m", "pip", *args]
    result = subprocess.run(cmd, cwd=cwd)
    return result.returncode == 0


def show_help():
    print("\nCommands:")
    print("  install <module>        install a module")
    print("  uninstall <module>      uninstall a module")
    print("  update <module>         upgrade a module")
    print("  update-all              upgrade every outdated module")
    print("  list                    list installed modules")
    print("  clear                   clear the screen")
    print("  cd <folder>             change directory (persists)")
    print("  run <file.py>           run a Python file")
    print("  help                    show this help")
    print("  exit                    quit\n")


cwd = os.getcwd()

print("=" * 40)
print("Python Terminal")
print("  type 'help' for commands")
print("=" * 40)

try:
    while True:
        command = input(f"> {os.path.basename(cwd)}> ").strip()

        if not command:
            continue

        parts = command.split()
        cmd, arg = parts[0].lower(), parts[1] if len(parts) > 1 else ""

        if cmd in ("exit", "quit"):
            print("Goodbye!")
            break

        elif cmd == "help":
            show_help()

        elif cmd == "clear":
            os.system("cls" if os.name == "nt" else "clear")

        elif cmd == "list":
            pip("list")

        elif cmd == "install":
            if not arg:
                print("Usage: install <module>")
            elif pip("install", arg):
                print(f"Successfully installed {arg}")
            else:
                print(f"Installation of '{arg}' failed.")

        elif cmd == "uninstall":
            if not arg:
                print("Usage: uninstall <module>")
            elif pip("uninstall", "-y", arg):
                print(f"Successfully uninstalled {arg}")
            else:
                print(f"Uninstall of '{arg}' failed.")

        elif cmd == "update":
            if not arg:
                print("Usage: update <module>")
            elif pip("install", "--upgrade", arg):
                print(f"Successfully updated {arg}")
            else:
                print(f"Update of '{arg}' failed.")

        elif cmd == "update-all":
            import json
            out = subprocess.run(
                [sys.executable, "-m", "pip", "list", "--outdated", "--format=json"],
                capture_output=True, text=True, cwd=cwd,
            )
            try:
                outdated = [p["name"] for p in json.loads(out.stdout)]
            except json.JSONDecodeError:
                print("Could not read the outdated list.")
                continue
            if not outdated:
                print("Everything is up to date.")
            else:
                print("Outdated:", ", ".join(outdated))
                if input("Update all of them? (y/n): ").lower() == "y":
                    pip("install", "--upgrade", *outdated)

        elif cmd == "cd":
            if not arg:
                cwd = os.path.expanduser("~")
            else:
                new = os.path.abspath(os.path.join(cwd, arg))
                if os.path.isdir(new):
                    cwd = new
                else:
                    print(f"No such folder: {arg}")

        elif cmd == "run":
            if not arg:
                print("Usage: run <file.py>")
            elif os.path.isfile(os.path.join(cwd, arg)):
                subprocess.run([sys.executable, arg], cwd=cwd)
            else:
                print(f"No such file: {arg}")

        else:
            # Anything else runs in the shell, from the current folder.
            # Suggest a fix if it looks like a typo of a real command.
            near = difflib.get_close_matches(cmd, COMMANDS, n=1, cutoff=0.8)
            if near:
                print(f"Unknown command. Did you mean '{near[0]}'?")
            else:
                subprocess.run(command, shell=True, cwd=cwd)

except (KeyboardInterrupt, EOFError):
    print("\nGoodbye!")