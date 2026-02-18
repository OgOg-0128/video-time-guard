"""
動画サービス視聴制限管理システム
- 管理UI: ポート8080
- iptablesでHTTPS通信を時間制御
"""
from flask import Flask, render_template, request, jsonify
import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

app = Flask(__name__)

# データ保存用ディレクトリ
DATA_DIR = Path('/app/data')
DATA_DIR.mkdir(exist_ok=True)
CONFIG_FILE = DATA_DIR / 'config.json'

# テレビのIPアドレス（環境変数で設定可能）
TV_IP = os.environ.get('TV_IP', '192.168.1.100')


def load_config():
    """設定を読み込む"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {
        'allowed_minutes': 0,
        'start_time': None,
        'end_time': None,
        'is_active': False
    }


def save_config(config):
    """設定を保存する"""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)


def run_iptables_command(args, ignore_errors=False):
    """ホストのネットワーク名前空間でiptablesコマンドを実行"""
    try:
        # nsenterを使ってホストのネットワーク名前空間でコマンドを実行
        full_args = ["nsenter", "--net=/host_ns"] + args
        result = subprocess.run(
            full_args,
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode != 0:
            if not ignore_errors:
                print(f"[IPTABLES] Error: {result.stderr}", flush=True)
            return False
        print(f"[IPTABLES] Success: {' '.join(args)}", flush=True)
        return True
    except Exception as e:
        print(f"[IPTABLES] Exception: {e}", flush=True)
        return False


def block_https_traffic():
    """テレビからのHTTPS通信をブロック"""
    print(f"[IPTABLES] Blocking HTTPS traffic from {TV_IP}", flush=True)
    # 既存のブロックルールを全て削除（重複防止）
    delete_args = ["iptables", "-D", "FORWARD", "-s", TV_IP, "-p", "tcp",
                   "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    while run_iptables_command(delete_args, ignore_errors=True):
        pass
    # 新しいブロックルールを1つ追加
    return run_iptables_command(
        ["iptables", "-I", "FORWARD", "1", "-s", TV_IP, "-p", "tcp",
         "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    )


def allow_https_traffic():
    """テレビからのHTTPS通信を許可"""
    print(f"[IPTABLES] Allowing HTTPS traffic from {TV_IP}", flush=True)
    # ブロックルールを全て削除（重複ルール対策でループ）
    delete_args = ["iptables", "-D", "FORWARD", "-s", TV_IP, "-p", "tcp",
                   "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    removed = 0
    while run_iptables_command(delete_args, ignore_errors=True):
        removed += 1
        if removed >= 10:  # 安全上限
            break
    if removed == 0:
        print(f"[IPTABLES] No REJECT rules found for {TV_IP}", flush=True)
    else:
        print(f"[IPTABLES] Removed {removed} REJECT rule(s) for {TV_IP}", flush=True)
    return removed > 0


def setup_tv_routing():
    """起動時にテレビのルーティング用ACCEPTルールとMASQUERADEを設定"""
    print(f"[IPTABLES] Setting up routing rules for {TV_IP}", flush=True)

    # IPフォワーディングを有効化（ホストの /proc/sys/net/ipv4/ip_forward に直接書き込み）
    try:
        with open('/host_ip_forward', 'w') as f:
            f.write('1\n')
        print("[SETUP] Host IP forwarding enabled", flush=True)
    except Exception as e:
        print(f"[SETUP] Warning: Could not enable host IP forwarding: {e}", flush=True)

    # FROM TV: ACCEPTルール（重複防止のため-Cで確認してから追加）
    src_exists = run_iptables_command(
        ["iptables", "-C", "FORWARD", "-s", TV_IP, "-j", "ACCEPT"],
        ignore_errors=True
    )
    if not src_exists:
        run_iptables_command(["iptables", "-A", "FORWARD", "-s", TV_IP, "-j", "ACCEPT"])

    # TO TV（戻りパケット）: ACCEPTルール
    dst_exists = run_iptables_command(
        ["iptables", "-C", "FORWARD", "-d", TV_IP, "-m", "state",
         "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
        ignore_errors=True
    )
    if not dst_exists:
        run_iptables_command(
            ["iptables", "-A", "FORWARD", "-d", TV_IP, "-m", "state",
             "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"]
        )

    # NAT MASQUERADEルール（テレビのIPをホストのIPに変換してインターネットへ転送）
    masq_exists = run_iptables_command(
        ["iptables", "-t", "nat", "-C", "POSTROUTING", "-s", TV_IP, "-j", "MASQUERADE"],
        ignore_errors=True
    )
    if not masq_exists:
        run_iptables_command(
            ["iptables", "-t", "nat", "-A", "POSTROUTING", "-s", TV_IP, "-j", "MASQUERADE"]
        )


def is_access_allowed():
    """現在動画サービスへのアクセスが許可されているか確認"""
    config = load_config()

    if not config['is_active']:
        return False

    if not config['end_time']:
        return False

    now = datetime.now()
    end_time = datetime.fromisoformat(config['end_time'])

    if now > end_time:
        # 時間切れの場合、設定をリセット & HTTPS通信をブロック
        config['is_active'] = False
        config['start_time'] = None
        config['end_time'] = None
        save_config(config)
        block_https_traffic()
        return False

    return True


def get_remaining_time():
    """残り時間を取得（秒）"""
    config = load_config()

    if not config['is_active'] or not config['end_time']:
        return 0

    now = datetime.now()
    end_time = datetime.fromisoformat(config['end_time'])

    if now > end_time:
        return 0

    remaining = (end_time - now).total_seconds()
    return max(0, int(remaining))


@app.route('/')
def index():
    """メインページ"""
    return render_template('index.html')


@app.route('/api/status')
def status():
    """現在の状態を取得"""
    config = load_config()
    allowed = is_access_allowed()
    remaining = get_remaining_time()

    return jsonify({
        'is_allowed': allowed,
        'remaining_seconds': remaining,
        'allowed_minutes': config['allowed_minutes']
    })


@app.route('/api/start', methods=['POST'])
def start_timer():
    """タイマーを開始"""
    data = request.json
    if data is None:
        return jsonify({'error': 'リクエストボディが必要です'}), 400
    minutes = int(data.get('minutes', 0))

    if minutes <= 0 or minutes > 180:  # 最大3時間
        return jsonify({'error': '無効な時間です（1-180分）'}), 400

    now = datetime.now()
    end_time = now + timedelta(minutes=minutes)

    config = {
        'allowed_minutes': minutes,
        'start_time': now.isoformat(),
        'end_time': end_time.isoformat(),
        'is_active': True
    }

    save_config(config)

    # HTTPS通信を許可（iptablesブロックルール削除）
    allow_https_traffic()

    return jsonify({
        'success': True,
        'message': f'{minutes}分間のアクセスを許可しました',
        'end_time': end_time.isoformat()
    })


@app.route('/api/stop', methods=['POST'])
def stop_timer():
    """タイマーを停止"""
    config = load_config()
    config['is_active'] = False
    config['start_time'] = None
    config['end_time'] = None
    save_config(config)

    # HTTPS通信をブロック（iptablesブロックルール追加）
    block_https_traffic()

    return jsonify({
        'success': True,
        'message': 'アクセスを停止しました'
    })


if __name__ == '__main__':
    print("🌐 管理UIサーバーを起動中... (ポート 8080)")
    print(f"📺 制御対象テレビIP: {TV_IP}")
    print("⚙️  iptablesでHTTPS通信を時間制御します")

    # ルーティング用ACCEPTルールを設定
    setup_tv_routing()

    # 設定に基づいてiptables状態を復元
    if is_access_allowed():
        allow_https_traffic()
    else:
        block_https_traffic()

    # Flask管理UIを起動
    app.run(host='0.0.0.0', port=8080, debug=False)
