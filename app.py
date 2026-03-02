"""
Video streaming time restriction management system
- Management UI: port 8080
- HTTPS traffic time control via iptables
"""
from flask import Flask, render_template, request, jsonify
import json
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

app = Flask(__name__)

# Data storage directory
DATA_DIR = Path('/app/data')
DATA_DIR.mkdir(exist_ok=True)
CONFIG_FILE = DATA_DIR / 'config.json'

# TV IP address (configurable via environment variable)
TV_IP = os.environ.get('TV_IP', '192.168.1.100')


def load_config():
    """Load configuration"""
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
    """Save configuration"""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)


def run_iptables_command(args, ignore_errors=False):
    """Execute iptables command in host network namespace"""
    try:
        # Run command in host network namespace via nsenter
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
    """Block HTTPS traffic from the TV"""
    print(f"[IPTABLES] Blocking HTTPS traffic from {TV_IP}", flush=True)
    # Remove all existing block rules to prevent duplicates
    delete_args = ["iptables", "-D", "FORWARD", "-s", TV_IP, "-p", "tcp",
                   "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    while run_iptables_command(delete_args, ignore_errors=True):
        pass
    # Add a single new block rule
    return run_iptables_command(
        ["iptables", "-I", "FORWARD", "1", "-s", TV_IP, "-p", "tcp",
         "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    )


def allow_https_traffic():
    """Allow HTTPS traffic from the TV"""
    print(f"[IPTABLES] Allowing HTTPS traffic from {TV_IP}", flush=True)
    # Remove all block rules (loop to handle duplicate rules)
    delete_args = ["iptables", "-D", "FORWARD", "-s", TV_IP, "-p", "tcp",
                   "--dport", "443", "-j", "REJECT", "--reject-with", "tcp-reset"]
    removed = 0
    while run_iptables_command(delete_args, ignore_errors=True):
        removed += 1
        if removed >= 10:  # Safety limit
            break
    if removed == 0:
        print(f"[IPTABLES] No REJECT rules found for {TV_IP}", flush=True)
    else:
        print(f"[IPTABLES] Removed {removed} REJECT rule(s) for {TV_IP}", flush=True)
    return removed > 0


def setup_tv_routing():
    """Set up ACCEPT rules and MASQUERADE for TV routing on startup"""
    print(f"[IPTABLES] Setting up routing rules for {TV_IP}", flush=True)

    # Enable IP forwarding (write directly to host /proc/sys/net/ipv4/ip_forward)
    try:
        with open('/host_ip_forward', 'w') as f:
            f.write('1\n')
        print("[SETUP] Host IP forwarding enabled", flush=True)
    except Exception as e:
        print(f"[SETUP] Warning: Could not enable host IP forwarding: {e}", flush=True)

    # FROM TV: ACCEPT rule (check with -C to prevent duplicates)
    src_exists = run_iptables_command(
        ["iptables", "-C", "FORWARD", "-s", TV_IP, "-j", "ACCEPT"],
        ignore_errors=True
    )
    if not src_exists:
        run_iptables_command(["iptables", "-A", "FORWARD", "-s", TV_IP, "-j", "ACCEPT"])

    # TO TV (return packets): ACCEPT rule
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

    # NAT MASQUERADE rule (translate TV IP to host IP for internet forwarding)
    masq_exists = run_iptables_command(
        ["iptables", "-t", "nat", "-C", "POSTROUTING", "-s", TV_IP, "-j", "MASQUERADE"],
        ignore_errors=True
    )
    if not masq_exists:
        run_iptables_command(
            ["iptables", "-t", "nat", "-A", "POSTROUTING", "-s", TV_IP, "-j", "MASQUERADE"]
        )


def is_access_allowed():
    """Check if video streaming access is currently allowed"""
    config = load_config()

    if not config['is_active']:
        return False

    if not config['end_time']:
        return False

    now = datetime.now()
    end_time = datetime.fromisoformat(config['end_time'])

    if now > end_time:
        # Time expired: reset config & block HTTPS traffic
        config['is_active'] = False
        config['start_time'] = None
        config['end_time'] = None
        save_config(config)
        block_https_traffic()
        return False

    return True


def get_remaining_time():
    """Get remaining time in seconds"""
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
    """Main page"""
    return render_template('index.html')


@app.route('/api/status')
def status():
    """Get current state"""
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
    """Start timer"""
    data = request.json
    if data is None:
        return jsonify({'error': 'Request body is required'}), 400
    minutes = int(data.get('minutes', 0))

    if minutes <= 0 or minutes > 180:  # Maximum 3 hours
        return jsonify({'error': 'Invalid duration (1–180 minutes)'}), 400

    now = datetime.now()
    end_time = now + timedelta(minutes=minutes)

    config = {
        'allowed_minutes': minutes,
        'start_time': now.isoformat(),
        'end_time': end_time.isoformat(),
        'is_active': True
    }

    save_config(config)

    # Allow HTTPS traffic (remove iptables block rule)
    allow_https_traffic()

    return jsonify({
        'success': True,
        'message': f'Access allowed for {minutes} minutes',
        'end_time': end_time.isoformat()
    })


@app.route('/api/stop', methods=['POST'])
def stop_timer():
    """Stop timer"""
    config = load_config()
    config['is_active'] = False
    config['start_time'] = None
    config['end_time'] = None
    save_config(config)

    # Block HTTPS traffic (add iptables block rule)
    block_https_traffic()

    return jsonify({
        'success': True,
        'message': 'Access stopped'
    })


def timer_watchdog():
    """Background thread: check timer expiry every 60 seconds and block if expired"""
    while True:
        time.sleep(60)
        config = load_config()
        if config['is_active'] and config['end_time']:
            if datetime.now() > datetime.fromisoformat(config['end_time']):
                print("[WATCHDOG] Timer expired, blocking HTTPS traffic", flush=True)
                is_access_allowed()  # handles blocking and config reset


if __name__ == '__main__':
    print("🌐 Starting management UI server... (port 8080)")
    print(f"📺 Target TV IP: {TV_IP}")
    print("⚙️  Controlling HTTPS traffic via iptables")

    # Start background watchdog thread
    watchdog = threading.Thread(target=timer_watchdog, daemon=True)
    watchdog.start()
    print("[WATCHDOG] Timer watchdog started (interval: 60s)", flush=True)

    # Set up routing rules for TV
    setup_tv_routing()

    # Restore iptables state based on config
    if is_access_allowed():
        allow_https_traffic()
    else:
        block_https_traffic()

    # Start Flask management UI
    app.run(host='0.0.0.0', port=8080, debug=False)
