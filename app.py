"""Local entry point. Production runs `gunicorn app:app` (see Procfile)."""

import os

from fanpage import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3000"))
    print(f"fanpage running at http://{host}:{port}")
    if not os.environ.get("ADMIN_PASSWORD"):
        print("Admin password is using the default ('default'). Set ADMIN_PASSWORD in .env to change it.")
    app.run(host=host, port=port, debug=False, threaded=True)