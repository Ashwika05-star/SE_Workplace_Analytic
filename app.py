"""Entry point: `python app.py` starts the development server on http://127.0.0.1:5001.

Port 5001 rather than Flask's default 5000 because macOS uses 5000 for AirPlay Receiver.
"""
from app_core import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, port=5001)
