from flask import Flask, request
from flask_socketio import SocketIO, emit

app = Flask(__name__, static_folder='.', static_url_path='')
app.config['SECRET_KEY'] = 'avalon_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

# --- 遊戲狀態資料結構 ---
players = {}
votes = {}

# 遊戲進度與任務資訊
current_quest = 1
current_attempt = 1
current_captain = "尚未設定"  # 新增：目前的隊長
current_team = "尚未設定"     # 新增：目前的隊員
history_records = []

# --- 輔助函式 ---
def get_status():
    return list(players.values())

def get_player_count():
    return len(players)

def check_all_voted():
    if not players: return False
    return all(p['hasVoted'] for p in players.values())

def get_results():
    results = []
    for sid, vote in votes.items():
        if sid in players:
            results.append({'name': players[sid]['name'], 'vote': vote})
    return results

def calculate_outcome(results):
    approve_count = sum(1 for r in results if r['vote'] == '贊成')
    reject_count = sum(1 for r in results if r['vote'] == '反對')
    is_approved = approve_count > (len(results) / 2)
    return is_approved, approve_count, reject_count

def get_game_info():
    return {
        'quest': current_quest,
        'attempt': current_attempt,
        'player_count': get_player_count(),
        'captain': current_captain,  # 新增
        'team': current_team         # 新增
    }

# --- 路由與事件 ---
@app.route('/')
def index():
    return app.send_static_file('index.html')

@socketio.on('connect')
def handle_connect():
    emit('update_game_info', get_game_info())

@socketio.on('join')
def handle_join(name):
    players[request.sid] = {'name': name, 'hasVoted': False}
    emit('update_status', get_status(), broadcast=True)
    emit('update_game_info', get_game_info(), broadcast=True)
    if history_records:
        emit('update_history', history_records)

# 新增：接收前端設定的派票資訊
@socketio.on('set_mission')
def handle_set_mission(data):
    global current_captain, current_team
    current_captain = data.get('captain', '')
    current_team = data.get('team', '')
    # 廣播給所有人更新畫面
    emit('update_game_info', get_game_info(), broadcast=True)

@socketio.on('vote')
def handle_vote(vote_choice):
    global current_quest, current_attempt, current_captain, current_team
    
    sid = request.sid
    if sid not in players: return

    players[sid]['hasVoted'] = True
    votes[sid] = vote_choice

    emit('update_status', get_status(), broadcast=True)

    if check_all_voted():
        results = get_results()
        is_approved, approve_count, reject_count = calculate_outcome(results)
        
        # 將隊長和隊員資訊寫入歷史紀錄
        record = {
            'quest': current_quest,
            'attempt': current_attempt,
            'captain': current_captain,  # 新增
            'team': current_team,        # 新增
            'votes': {r['name']: r['vote'] for r in results},
            'outcome': '任務出發 (過半)' if is_approved else '派票失敗',
            'is_approved': is_approved
        }
        history_records.append(record)
        
        emit('reveal_votes', {
            'results': results, 
            'is_approved': is_approved,
            'summary': f"贊成: {approve_count}, 反對: {reject_count}"
        }, broadcast=True)
        
        emit('update_history', history_records, broadcast=True)

@socketio.on('next_round')
def handle_next_round(was_approved):
    global current_quest, current_attempt, votes, current_captain, current_team
    
    if was_approved:
        current_quest += 1
        current_attempt = 1
    else:
        current_attempt += 1
        if current_attempt > 5:
            emit('game_over', '連續五次派票失敗，壞人獲勝！', broadcast=True)
            return

    # 重置玩家投票與本局派票狀態
    for sid in players:
        players[sid]['hasVoted'] = False
    votes = {}
    current_captain = "尚未設定"  # 新增：換局時清空
    current_team = "尚未設定"     # 新增：換局時清空
    
    emit('update_status', get_status(), broadcast=True)
    emit('update_game_info', get_game_info(), broadcast=True)
    emit('clear_results', broadcast=True)

@socketio.on('reset')
def handle_reset():
    global current_quest, current_attempt, history_records, votes, current_captain, current_team
    for sid in players:
        players[sid]['hasVoted'] = False
    votes = {}
    current_quest = 1
    current_attempt = 1
    current_captain = "尚未設定"
    current_team = "尚未設定"
    history_records = []
    
    emit('update_status', get_status(), broadcast=True)
    emit('update_game_info', get_game_info(), broadcast=True)
    emit('update_history', history_records, broadcast=True)
    emit('clear_results', broadcast=True)

@socketio.on('disconnect')
def handle_disconnect():
    sid = request.sid
    if sid in players:
        del players[sid]
    if sid in votes:
        del votes[sid]
    emit('update_status', get_status(), broadcast=True)
    emit('update_game_info', get_game_info(), broadcast=True)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000)