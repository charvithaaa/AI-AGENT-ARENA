# app.py
import os
import threading
import time
from flask import Flask, jsonify, render_template
from flask_socketio import SocketIO
from simulation import AgentArena

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')
socketio = SocketIO(
    app,
    cors_allowed_origins=os.environ.get('CORS_ALLOWED_ORIGINS', '*'),
    async_mode='threading',
)

arena = None
game_thread = None
stop_event = threading.Event()
state_lock = threading.Lock()


def stop_active_game():
    """Signal any active simulation loop to stop."""
    global game_thread
    stop_event.set()
    if game_thread and game_thread.is_alive() and threading.current_thread() is not game_thread:
        game_thread.join(timeout=1.0)
    game_thread = None


@socketio.on('connect')
def handle_connect():
    print('Client connected')


@socketio.on('start_game')
def handle_start(data):
    global arena, game_thread
    data = data or {}
    algo1 = data.get('algo1', 'BFS')
    algo2 = data.get('algo2', 'BFS')

    with state_lock:
        stop_active_game()
        stop_event.clear()

        current_arena = AgentArena(10, 10)
        current_arena.add_agent((0, 0), algo1)
        current_arena.add_agent((9, 9), algo2)
        current_arena.spawn_random_food(5)
        arena = current_arena
        socketio.emit('game_update', current_arena.get_state())

        def game_loop(target_arena):
            while not stop_event.is_set() and target_arena.turn < 200:
                if stop_event.wait(0.5):
                    return
                with state_lock:
                    if stop_event.is_set() or arena is not target_arena:
                        return
                    state = target_arena.step()
                socketio.emit('game_update', state)

            if not stop_event.is_set() and arena is target_arena:
                f1 = target_arena.agents[0]['food_collected']
                f2 = target_arena.agents[1]['food_collected']
                if f1 > f2:
                    winner = 'agent1'
                elif f2 > f1:
                    winner = 'agent2'
                else:
                    winner = 'tie'
                socketio.emit('game_over', {'winner': winner})

        game_thread = threading.Thread(target=game_loop, args=(current_arena,), daemon=True)
        game_thread.start()


@socketio.on('stop_game')
def handle_stop():
    with state_lock:
        stop_active_game()


@socketio.on('reset')
def handle_reset():
    global arena
    with state_lock:
        stop_active_game()
        arena = None


@socketio.on('add_food')
def handle_add_food(data):
    if not data:
        return
    with state_lock:
        if arena:
            x, y = int(data['x']), int(data['y'])
            if 0 <= x < arena.width and 0 <= y < arena.height:
                arena.add_food((x, y))
                socketio.emit('game_update', arena.get_state())


@app.route('/health')
def health():
    return jsonify({'status': 'ok'}), 200


@app.route('/')
def index():
    return render_template('index.html')


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    socketio.run(app, host='0.0.0.0', port=port, debug=debug, allow_unsafe_werkzeug=True)