import sys
import os
import datetime
import requests
import pyperclip
from playwright.sync_api import sync_playwright

def get_url_from_clipboard():
    try:
        url = pyperclip.paste().strip()
        if not url.startswith("http"):
             print(f"Error: Clipboard content '{url}' does not look like a URL.")
             return None
        return url
    except Exception as e:
        print(f"Error reading clipboard: {e}")
        return None

def save_to_file(content, source_url):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"extracted_{timestamp}.txt"
    filepath = os.path.join(os.path.expanduser("~/Downloads"), filename)
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"Source: {source_url}\n\n")
        f.write(content)
    
    print(f"Successfully saved to: {filepath}")
    return filepath

def extract_with_jina(url):
    print("Attempting fast extraction with r.jina.ai...")
    jina_url = f"https://r.jina.ai/{url}"
    try:
        response = requests.get(jina_url)
        response.raise_for_status()
        return response.text
    except Exception as e:
        print(f"Jina extraction failed: {e}")
        return None

def extract_with_playwright(url):
    print("Attempting robust extraction with Playwright...")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(url)
            # Simple content extraction - can be improved to remove boilerplates
            content = page.inner_text("body") 
            browser.close()
            return content
    except Exception as e:
         print(f"Playwright extraction failed: {e}")
         return None

def main():
    url = get_url_from_clipboard()
    if not url:
        return

    content = extract_with_jina(url)
    
    if not content or len(content) < 100: # detailed check can be added
        print("Jina output suspicious, falling back to Playwright...")
        content_pw = extract_with_playwright(url)
        if content_pw:
            content = content_pw
    
    if content:
        save_to_file(content, url)
    else:
        print("Failed to extract content from both methods.")

if __name__ == "__main__":
    main()
