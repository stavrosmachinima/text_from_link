# Text Extraction Automation

This tool allows you to extract text from any web page URL in your clipboard and save it to your Downloads folder.

## Setup

1.  **Run the Setup Script**:
    Open your terminal in this directory and run:
    ```bash
    bash setup.sh
    ```
    This will create a virtual environment and install all necessary dependencies (Playwright, etc.).

2.  **Install a Clipboard Provider (Linux)**:
    `pyperclip` requires a system clipboard tool. Install one that matches your display server:
    - **Wayland**: `wl-clipboard`
    - **X11**: `xclip` or `xsel`
    Use your distro’s package manager (e.g., apt, dnf, pacman) to install.

2.  **Create a Keyboard Shortcut**:
    - Open your system's **Keyboard Settings** -> **Shortcuts**.
    - Add a **Custom Shortcut**.
    - **Name**: "Extract Text from Link"
    - **Command**: `/mnt/data/myFiles/coding/python/scripts/text_from_link/run_extraction.sh`
    - **Shortcut**: Choose your preferred key combination (e.g., `Ctrl` + `Alt` + `E`).

## Usage

1.  **Copy a URL** to your clipboard (e.g., select `https://example.com` and press `Ctrl`+`C`).
2.  Press your **Keyboard Shortcut** (`Ctrl` + `Alt` + `E`).
3.  Wait a few seconds.
4.  Check your **Downloads** folder for a new file named `extracted_YYYY-MM-DD_HH-MM-SS.txt`.

## How it Works

- **Fast Mode**: Takes the URL and tries to use `r.jina.ai` for a super fast text extraction.
- **Robust Mode**: If the fast mode fails (e.g., due to anti-bot measures or complex JS), it automatically launches a hidden browser (Playwright) to load the page and extract the text.

## Troubleshooting

- If it doesn't work, ensure you have a valid URL in your clipboard.
- If you see a clipboard error, confirm you installed a clipboard provider (Wayland: `wl-clipboard`, X11: `xclip`/`xsel`).
- You can run the script manually to see errors:
  ```bash
  ./run_extraction.sh
  ```
