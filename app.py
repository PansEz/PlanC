"""Start the PlanC website: ``python app.py``."""
import os

from planc import create_app

app = create_app()

if __name__ == "__main__":
    # Use HOST=0.0.0.0 to reach the site from other devices on the network.
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
