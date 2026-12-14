"""Start the portal:  python run.py   ->  http://127.0.0.1:5000"""
import os

from ladder import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("DEBUG") == "1")
