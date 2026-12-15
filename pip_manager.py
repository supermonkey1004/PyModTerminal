"""Simple pip module manager: install, update, uninstall, reinstall, list,
show info, check dependencies, requirements files, and upgrade pip itself."""

import os
import subprocess
import sys

# On Windows, stop a console window from flashing up for each pip call
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def pip(*args):
    """Run pip using the same Python that is running this script.

    Output is captured and printed here so it shows up in IDLE too.
    """
    # Hide the "scripts not on PATH" warning for install commands
    extra = ["--no-warn-script-location"] if args and args[0] == "install" else []
    cmd = [sys.executable, "-m", "pip", *args, *extra]
    print(f"\n> {' '.join(cmd)}\n")

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        **NO_WINDOW,
    )
    for line in proc.stdout:
        print(line, end="")
    proc.wait()

    if proc.returncode == 0:
        print("\nDone.")
    else:
        print(f"\nPip exited with code {proc.returncode}.")
    return proc.returncode == 0


def ask_modules(prompt):
    """Ask for one or more module names separated by spaces."""
    raw = input(prompt).strip()
    return raw.split() if raw else []


def install():
    mods = ask_modules("Module(s) to install (space separated): ")
    if mods:
        pip("install", *mods)


def update():
    mods = ask_modules("Module(s) to update (space separated): ")
    if mods:
        pip("install", "--upgrade", *mods)


def uninstall():
    mods = ask_modules("Module(s) to uninstall (space separated): ")
    if not mods:
        return
    if input(f"Really uninstall {', '.join(mods)}? (y/n): ").lower() == "y":
        pip("uninstall", "-y", *mods)


def reinstall():
    """Uninstall, then install again."""
    mods = ask_modules("Module(s) to reinstall (space separated): ")
    if not mods:
        return
    pip("uninstall", "-y", *mods)
    pip("install", *mods)


def list_modules():
    pip("list")


def update_all():
    """Upgrade every outdated package."""
    import json

    out = subprocess.run(
        [sys.executable, "-m", "pip", "list", "--outdated", "--format=json"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        **NO_WINDOW,
    )
    try:
        outdated = [p["name"] for p in json.loads(out.stdout)]
    except json.JSONDecodeError:
        print("Could not read the outdated list.")
        return
    if not outdated:
        print("Everything is up to date.")
        return
    print("Outdated:", ", ".join(outdated))
    if input("Update all of them? (y/n): ").lower() == "y":
        pip("install", "--upgrade", *outdated)


def show_info():
    """Show details (version, summary, location, dependencies) for modules."""
    mods = ask_modules("Module(s) to show info for (space separated): ")
    if mods:
        pip("show", *mods)


def check_deps():
    """Check installed packages for broken or missing dependencies."""
    pip("check")


def export_requirements(path):
    """Write the installed packages to a requirements file."""
    out = subprocess.run(
        [sys.executable, "-m", "pip", "freeze"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **NO_WINDOW,
    )
    if out.returncode != 0:
        print("pip freeze failed:")
        print(out.stderr)
        return
    if os.path.exists(path):
        if input(f"{path} already exists. Overwrite? (y/n): ").lower() != "y":
            print("Cancelled.")
            return
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(out.stdout)
    except OSError as e:
        print(f"Could not write the file: {e}")
        return
    count = len(out.stdout.splitlines())
    print(f"\nSaved {count} package(s) to {os.path.abspath(path)}")


def requirements():
    """Export to or install from a requirements.txt file."""
    print("\n  1. Export installed modules to a requirements file")
    print("  2. Install modules from a requirements file")
    choice = input("Choose (1/2): ").strip()
    if choice not in ("1", "2"):
        print("Cancelled.")
        return

    default = "requirements.txt"
    path = input(f"File path [{default}]: ").strip().strip('"') or default

    if choice == "1":
        export_requirements(path)
    else:
        if not os.path.isfile(path):
            print(f"File not found: {os.path.abspath(path)}")
            return
        pip("install", "-r", path)


def upgrade_pip():
    """Upgrade pip itself."""
    pip("install", "--upgrade", "pip")


MENU = {
    "1": ("Install module(s)", install),
    "2": ("Update module(s)", update),
    "3": ("Uninstall module(s)", uninstall),
    "4": ("Reinstall module(s) (uninstall, then install)", reinstall),
    "5": ("List installed modules", list_modules),
    "6": ("Update ALL outdated modules", update_all),
    "7": ("Show module info", show_info),
    "8": ("Check for broken dependencies", check_deps),
    "9": ("Requirements file (export / install)", requirements),
    "10": ("Upgrade pip itself", upgrade_pip),
    "0": ("Quit", None),
}


def main():
    while True:
        print("\n=== Python Module Manager ===")
        for key, (label, _) in MENU.items():
            print(f"{key}. {label}")
        choice = input("\nChoose an option: ").strip()

        if choice == "0":
            print("Bye!")
            break
        if choice in MENU:
            MENU[choice][1]()
        else:
            print("Invalid choice, try again.")


if __name__ == "__main__":
    main()
