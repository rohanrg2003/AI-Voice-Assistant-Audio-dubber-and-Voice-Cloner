"""Start the website:  python -m app   then open http://localhost:8000"""

import logging
import os
import webbrowser

import uvicorn

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    port = int(os.getenv("PORT", "8000"))
    if os.getenv("OPEN_BROWSER", "1") == "1":
        webbrowser.open(f"http://localhost:{port}")
    # localhost only: the microphone needs a secure origin, and this keeps it private
    uvicorn.run("app.server:app", host="127.0.0.1", port=port, log_level="warning")
