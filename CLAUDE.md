# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A system (video-time-guard) that controls HTTPS traffic from a TV using iptables to limit viewing time for video streaming services.

### Key Features

1. **HTTPS traffic control via iptables** - Block/allow port 443 traffic from the TV's IP
2. **Time limit management** - Set viewing time from a smartphone
3. **Management Web UI** - Modern glassmorphism design
4. **Host network control via nsenter** - Manipulate host iptables from within a container

## Technology Stack

- **Management UI**: Python 3.11 + Flask 3.0.0
- **Traffic control**: iptables (via nsenter to host network namespace)
- **Frontend**: HTML/CSS/JavaScript (glassmorphism, animations)
- **Container**: Docker + Docker Compose
- **Data persistence**: JSON file (`/app/data/config.json`)

## Architecture

### Port Configuration

- **8080** - Management UI (Flask)

### Network Configuration

The host machine acts as a NAT gateway for the TV. The TV's default gateway must be set to this host.

```
TV (TV_IP)
  ↓ Default gateway = this host
This host (iptables FORWARD + MASQUERADE)
  ↓
Internet (via router)
```

### iptables Traffic Control

- HTTPS traffic (port 443) from the TV's IP (set via `TV_IP` environment variable, default: `192.168.1.100`) is controlled in the FORWARD chain
- `nsenter --net=/host_ns` enters the host's network namespace to execute iptables
- Docker container is granted `SYS_ADMIN` + `NET_ADMIN` capabilities
- `/proc/1/ns/net` is mounted into the container
- `/proc/sys/net/ipv4/ip_forward` is mounted to enable IP forwarding from the container on startup

### Directory Structure

```
video-time-guard/
├── app.py                    # Flask management UI server + iptables control
├── templates/
│   └── index.html            # Management UI (glassmorphism design)
├── data/                     # Data persistence directory (Docker volume)
│   └── config.json           # Configuration file
├── doc/
│   ├── README.md             # Document index (English)
│   ├── README_JP.md          # Document index (Japanese)
│   ├── TIME_MANAGEMENT.md    # Time management internals (English)
│   └── TIME_MANAGEMENT_JP.md # Time management internals (Japanese)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── README.md                 # English documentation
├── README_JP.md              # Japanese documentation
├── CLAUDE.md                 # Developer guide (English)
├── CLAUDE_JP.md              # Developer guide (Japanese)
├── LICENSE
├── .gitignore
└── .dockerignore
```

## Operation Flow

### 1. TV Traffic Control

```
TV → This host (default GW) → FORWARD chain
                                    ↓
                             Check iptables rules
                               ↓               ↓
                          REJECT rule     No REJECT rule
                          present         (ACCEPT rule passes)
                               ↓               ↓
                          Send TCP RST    NAT via MASQUERADE
                          (reject conn)   → Forward to internet
                                          (video streaming available)
```

### 2. Time Setting (Smartphone)

```
Smartphone → Management UI (8080) → Flask → Update config.json
                                                 ↓
                                         Manipulate iptables rules
                                                 ↓
                                      Block/allow HTTPS traffic
```

### 3. iptables Control

- `app.py` executes iptables commands via `nsenter --net=/host_ns`
- **On startup** (`setup_tv_routing()`):
  - Enable IP forwarding (write `1` to `/host_ip_forward`)
  - Add routing ACCEPT rule: `iptables -A FORWARD -s TV_IP -j ACCEPT`
  - Add return packet ACCEPT rule: `iptables -A FORWARD -d TV_IP -m state --state RELATED,ESTABLISHED -j ACCEPT`
  - Add NAT rule: `iptables -t nat -A POSTROUTING -s TV_IP -j MASQUERADE`
  - Restore iptables state based on config file
- **On start**: Delete REJECT rule with `iptables -D FORWARD` (allow HTTPS)
- **On stop/expiry**: Insert REJECT rule with `iptables -I FORWARD 1` (block HTTPS)
- Block method: `REJECT --reject-with tcp-reset` (immediate connection refusal)
- Target: Port 443 traffic from TV IP (environment variable `TV_IP`)

## Development Commands

### Docker Operations

```bash
# Build container
docker compose build

# Start container (background)
docker compose up -d

# Stop container
docker compose down

# Check container status
docker compose ps

# View logs (real-time)
docker compose logs -f

# Restart container
docker compose restart

# Rebuild and start container
docker compose up -d --build
```

### Testing

```bash
# Management API - check status
curl http://localhost:8080/api/status

# Management API - allow access (30 minutes)
curl -X POST http://localhost:8080/api/start \
  -H "Content-Type: application/json" \
  -d '{"minutes": 30}'

# Management API - stop access
curl -X POST http://localhost:8080/api/stop

# Check iptables rules (run on host)
sudo iptables -L FORWARD -n --line-numbers
```

### Access

- **Management UI**: http://localhost:8080/
- **API Status**: http://localhost:8080/api/status

## Component Details

### app.py (Flask Management UI + iptables Control)

- Starts Flask web server on port 8080
- Manipulates host iptables via `nsenter`
- TV IP: environment variable `TV_IP` (default: `192.168.1.100`)
- API endpoints:
  - `GET /` - Management UI
  - `GET /api/status` - Get current state
  - `POST /api/start` - Start timer (delete iptables REJECT rule)
  - `POST /api/stop` - Stop timer (add iptables REJECT rule)
- Key functions:
  - `run_iptables_command()` - Execute iptables commands via `nsenter --net=/host_ns` (list-form arguments)
  - `setup_tv_routing()` - On startup: enable IP forwarding, add ACCEPT rules and MASQUERADE
  - `block_https_traffic()` - Add REJECT rule to FORWARD chain
  - `allow_https_traffic()` - Remove REJECT rule from FORWARD chain
  - `is_access_allowed()` - Check expiry + auto-block
  - `get_remaining_time()` - Return remaining time in seconds

### templates/index.html (Management UI)

- Glassmorphism design (`backdrop-filter: blur(20px)`)
- Animated gradient background
- 50 floating particle effects
- Status indicator with pulse animation
- Real-time update (every 1 second)

### Configuration Management (config.json)

- Location: `/app/data/config.json`
- Persisted to host via Docker volume (`./data:/app/data`)
- Structure:
  ```json
  {
    "allowed_minutes": 30,
    "start_time": "2024-01-01T10:00:00",
    "end_time": "2024-01-01T10:30:00",
    "is_active": true
  }
  ```

### Docker Configuration (docker-compose.yml)

- Port: `8080:8080` (management UI only)
- Volumes:
  - `./data:/app/data` - Configuration file persistence
  - `/proc/1/ns/net:/host_ns:ro` - Host network namespace access
  - `/proc/sys/net/ipv4/ip_forward:/host_ip_forward` - Host IP forwarding control
- Capabilities: `SYS_ADMIN`, `NET_ADMIN` (required for iptables operations)
- Environment: `TZ=Asia/Tokyo`, `TV_IP` (TV IP address)

### Dockerfile

- Base: `python:3.11-slim`
- Additional packages: `util-linux` (nsenter), `iptables`
- Exposed port: 8080
- Entrypoint: `python app.py`

## Development Notes

### iptables Operations

- Enter host network namespace with `nsenter --net=/host_ns`
- Insert rule at chain head with `iptables -I FORWARD 1` (highest priority)
- Delete rule with `iptables -D FORWARD`
- Delete existing rules before adding to prevent duplicates
- `REJECT --reject-with tcp-reset` sends TCP RST (immediate connection refusal)
- Commands use `subprocess.run()` with list-form arguments (no `shell=True`)
- Rules automatically set on startup (check with `-C`, add only if missing):
  - `iptables -A FORWARD -s TV_IP -j ACCEPT` (TV → internet)
  - `iptables -A FORWARD -d TV_IP -m state --state RELATED,ESTABLISHED -j ACCEPT` (return packets)
  - `iptables -t nat -A POSTROUTING -s TV_IP -j MASQUERADE` (NAT)
- IP forwarding: write to `/proc/sys/net/ipv4/ip_forward` via container mount

### Timezone

- `TZ=Asia/Tokyo` set via container environment variable
- Python's `datetime.now()` returns Japan time

### Time Limits

- Minimum: 1 minute
- Maximum: 180 minutes (3 hours)
- Validated on both frontend and backend
- `is_access_allowed()` automatically adds block rule on expiry

### Changing TV IP

- Configurable via `TV_IP` environment variable
- Set in `docker-compose.yml` or `.env` file
- Default: `192.168.1.100`

### Block Scope

- Current implementation blocks **all HTTPS traffic** (port 443) from the TV IP
- Sites other than YouTube (Netflix, Amazon Prime, etc.) are also blocked
- HTTP traffic (port 80) is not affected

## Troubleshooting

### Blocking Not Working

1. Check if container is running: `docker compose ps`
2. Check iptables rules: `sudo iptables -L FORWARD -n --line-numbers`
3. Verify TV IP address is correctly set in `TV_IP`
4. Check container capabilities
5. Check logs: `docker compose logs | grep IPTABLES`

### Time Setting Not Reflected

1. Check if `/app/data/config.json` is created correctly
2. Check if iptables rules are being manipulated correctly
3. Verify timezone is correct

### nsenter Failing

1. Check if `/proc/1/ns/net` is mounted
2. Check if `SYS_ADMIN` capability is granted
3. Test inside container: `nsenter --net=/host_ns iptables -L`

### Port Conflict

```bash
# If port 8080 is in use, change ports in docker-compose.yml
ports:
  - "9090:8080"  # Management UI
```

## Security

- iptables controls traffic at kernel level (difficult to bypass)
- Management UI has no authentication (use within trusted network only)
- Adding authentication is recommended for external access
- Container is granted `SYS_ADMIN` + `NET_ADMIN` — handle with care

## Extension Examples

### Allow Only During Specific Hours

Add time-of-day check to `is_access_allowed()` in `app.py`:

```python
def is_access_allowed():
    now = datetime.now()
    # Allow only between 18:00–21:00
    if not (18 <= now.hour < 21):
        return False
    # Existing time limit check
    ...
```
