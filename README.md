# Text Extraction Automation

This tool extracts content from a URL and saves it to your Downloads folder. It is optimized for both normal pages and Swagger/OpenAPI pages.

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
    - **Command**: `/full/path/to/text_from_link/run_extraction.sh`  *(use the absolute path to your checkout)*
    - **Shortcut**: Choose your preferred key combination (e.g., `Ctrl` + `Alt` + `E`).

## Usage

1.  **Copy a URL** to your clipboard (e.g., select `https://example.com` and press `Ctrl`+`C`).
2.  Press your **Keyboard Shortcut** (`Ctrl` + `Alt` + `E`) or run manually:
    ```bash
    ./venv/bin/python extract.py
    ```
3.  Optional: pass URL directly instead of clipboard:
    ```bash
    ./venv/bin/python extract.py "https://example.com/swagger-ui/index.html"
    ```
4.  Check your **Downloads** folder for a new file named `extracted_YYYY-MM-DD_HH-MM-SS.<ext>`.

## How it Works

- **AI share shortcut**: Links from common AI share pages (Claude, ChatGPT, Gemini, Poe, Perplexity, Grok) are fetched through `r.jina.ai` first for cleaner text extraction.
- **Direct robust fetch**: Tries direct HTTP fetch with retries/timeouts.
- **Swagger-aware discovery**: If the page is Swagger UI, it looks for OpenAPI spec URLs (`/v3/api-docs`, `openapi.json`, `swagger.json`, etc.) and saves the spec as JSON/YAML when possible.
- **Browser fallback**: If the page is dynamic or blocked, it launches Playwright to render content and retry Swagger spec discovery.
- **Clipboard output**: Best-effort copy of extracted content back to your clipboard.

## TLS / Certificate warnings

- The script is configured to bypass TLS certificate verification for all requests.
- This supports URLs that show browser warnings such as certificate mismatch (for example, when certificate CN/SAN does not match the host/IP).
- Use only with trusted internal/test endpoints.

## Troubleshooting

- If it doesn't work, ensure you have a valid URL in your clipboard or pass the URL as an argument.
- If you see a clipboard error, confirm you installed a clipboard provider (Wayland: `wl-clipboard`, X11: `xclip`/`xsel`).
- You can run the script manually to see errors:
  ```bash
  ./run_extraction.sh
  ```

## License

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE): free for noncommercial use; commercial use needs written permission.

Text and data mining rights, including for training AI models, are reserved under Article 4(3) of Directive (EU) 2019/790. Commercial AI training needs written permission.
