"""Dev entrypoint: `python run.py` → http://localhost:8080"""
from wapa import create_app
from wapa.config import HOST, PORT

app = create_app()

if __name__ == "__main__":
    # threaded=True so the WebSocket handler and the question Timer thread
    # can run alongside normal HTTP requests. On the Pi, gunicorn drives this.
    app.run(host=HOST, port=PORT, threaded=True)
