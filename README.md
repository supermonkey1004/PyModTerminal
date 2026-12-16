# PyModTerminal 🐍

**A graphical Python package manager designed for school environments where terminal access is restricted.**

---

## 📌 About

**PyModTerminal** is a graphical Python package manager that allows users to install, update, uninstall and manage Python modules without manually entering commands into a terminal.

It was created with school environments in mind, where students may have restricted access to the command line.

***Instead of typing commands, simply use the graphical interface!***

---

## ✨ Features

### 🖥️ Graphical User Interface

- **Easy-to-use interface** - Manage Python packages using buttons and input fields.
- **Dark mode** - Switch to a darker interface.
- **Light mode** - Use a brighter interface.
- **Multiple languages** - English, Spanish, French and German.
- **Tabbed layout** - Keep package-management features organised.

### 📦 Package Management

- **Install packages** - Install one or multiple Python modules.
- **Update packages** - Upgrade installed modules.
- **Uninstall packages** - Remove unwanted modules.
- **Reinstall packages** - Reinstall existing modules.
- **List packages** - View installed Python modules.
- **Update all packages** - Find and update outdated modules.
- **Package information** - View package details and versions.
- **Dependency checker** - Check for broken dependencies.
- **Upgrade pip** - Upgrade the pip package manager.

### 🔍 Missing Import Scanner

**Automatically scan Python scripts for missing imports!**

- Analyse `.py` and `.pyw` files.
- Identify imported modules.
- Check which modules are already installed.
- Ignore Python standard-library modules.
- Identify packages that may need installing.
- Match common import names to PyPI package names.

| Import | Package |
|---|---|
| `cv2` | `opencv-python` |
| `PIL` | `pillow` |
| `yaml` | `pyyaml` |
| `bs4` | `beautifulsoup4` |
| `sklearn` | `scikit-learn` |
| `dotenv` | `python-dotenv` |

### ⏳ Background Operations

- Run package operations in the background.
- Keep the graphical interface responsive.
- Display a live progress indicator.
- Track operation time.
- Cancel running operations.
- Press `Esc` to cancel.
- Play a completion sound.
- Display batch operation summaries.

### ⚙️ Customisation

- Save theme preferences.
- Save language preferences.
- Enable or disable completion sounds.
- Choose between dark and light themes.

---

## 🚀 Getting Started

### Requirements

- Python 3
- pip
- Tkinter
- Permission to run Python and manage packages in the selected environment.

### Opening PyModTerminal

1. Obtain the project files.
2. Open the project folder.
3. Find `pip_manager_gui.py`.
4. Open it in an available Python application or IDE.
5. Run the Python file.

> **Note:** You do not need to manually enter pip commands into a terminal to use the graphical interface.

---

## 📖 How to Use

### Installing a Package

1. Open the **Install** tab.
2. Enter the package name.
3. Start the installation.
4. Check the output for the result.

### Updating a Package

1. Open the **Install** tab.
2. Select the update option.
3. Enter the package name.
4. Start the update.

### Uninstalling a Package

1. Open the **Manage** tab.
2. Select the uninstall option.
3. Enter the package name.
4. Confirm the operation.

### Scanning a Python Script

1. Open the **Install** tab.
2. Select the missing imports scanner.
3. Choose a Python script.
4. Review the detected missing packages.
5. Confirm whether you want to install them.

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Esc` | Cancel a running operation |
| `Ctrl + L` | Clear the output window |

---

## 📄 Requirements Files

PyModTerminal supports:

- **Exporting requirements** - Save installed packages into a requirements file.
- **Installing requirements** - Install packages listed in an existing requirements file.

Example requirements file:

```text
requests
numpy
pillow
```

---

## 🧰 Project Files

| File | Description |
|---|---|
| `pip_manager_gui.py` | Main graphical application |
| `pip_manager.py` | Text-based package manager |
| `test codes/` | Test scripts and experimental code |
| `.gitattributes` | Git configuration file |
| `README.md` | Project documentation |

---

## ⚙️ Technologies Used

- **Python** - Main programming language.
- **Tkinter** - Graphical interface.
- **pip** - Package management.
- **Subprocess** - Runs package operations.
- **Threading** - Background tasks.
- **Queue** - Communication between tasks and the interface.
- **AST** - Python import analysis.
- **JSON** - Saves application settings.

---

## ⚠️ Important Notes

> [!WARNING]
> PyModTerminal still uses pip internally. It provides a graphical way to interact with pip rather than removing the need for it.

- Python must be installed.
- An internet connection may be required.
- Some packages have additional dependencies.
- Updating packages may cause compatibility issues.
- The import scanner cannot detect every dynamically loaded dependency.
- School-managed computers may restrict package installation.

**PyModTerminal does not bypass administrator restrictions or school security policies.**

---

## 👨‍💻 Author

Created by **[@supermonkey1004](https://github.com/supermonkey1004)**.

**Repository:** [PyModTerminal](https://github.com/supermonkey1004/PyModTerminal)

---

## 📜 License

No licence is currently specified in the repository.

---

<div align="center">

### **PyModTerminal**

*Making Python package management easier.*

</div>
