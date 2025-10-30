from flask import Flask
from dotenv import load_dotenv
from flask_cors import CORS
import os
from extensions import socketio


load_dotenv()

# ENV Vars
PORT = os.environ['PORT']

# Blueprints
from blueprints.elastic.elastic import search
from blueprints.geminiLLM.geminiLLM import geminiLLM


def create_app():
    app = Flask(__name__)
    CORS(app, supports_credentials=True)

    # Register Blueprints
    app.register_blueprint(search, url_prefix="/search")
    app.register_blueprint(geminiLLM, url_prefix="/gemini")

    socketio.init_app(app)
    return app


app = create_app()


@socketio.on('connect')
def handle_connect():
    print('Client connected')
    socketio.emit('message', {'msg': 'Welcome! You are connected.'})


if __name__ == "__main__":
    socketio.run(app, port=5000)