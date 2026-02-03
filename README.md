# Design of an Application to Support the Management of Financial Instruments

This repository contains a Python application (Streamlit UI) for working with financial instrument data and related analytics/backtesting scripts.

## Requirements

- **Python 3.12.10** (recommended/used in this project)
- Git Bash or any terminal
- Internet access

> This project uses a virtual environment (`.venv`) and dependencies defined in `requirements.txt`.

---

## Quick Start (Windows + Git Bash)

### 1) Clone the repository
```bash
git clone https://github.com/maksblink/Design-of-an-application-to-support-the-management-of-financial-instruments.git
cd "Design-of-an-application-to-support-the-management-of-financial-instruments"
```

### 2) Create a virtual environment (Python 3.12)
If you have multiple Python versions installed, make sure you point to Python 3.12:

```bash
"/your_path/Python/Python312/python.exe" -m venv .venv
```

If `python` in your PATH is already Python 3.12, you can also do:
```bash
python -m venv .venv
```

### 3) Activate the virtual environment
```bash
source .venv/Scripts/activate
```

Verify version:
```bash
python --version
```
Expected:
```
Python 3.12.10
```

### 4) Install dependencies
```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 5) Run the Streamlit app
```bash
python -m streamlit run ma_gui.py
```

Streamlit will print a local URL, usually:
- http://localhost:8501

---

## Git Ignore

This repo ignores local/dev files and large data:
- `.venv/`
- `.idea/`
- `__pycache__/`
- `data/`
- `tools/`

---
