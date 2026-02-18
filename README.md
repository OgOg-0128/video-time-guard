# video-time-guard

A system that controls TV access to video streaming services by managing HTTPS traffic with iptables.

## Features

- **HTTPS traffic control** - Block/allow HTTPS traffic from the TV using iptables
- **Time limit** - Set viewing time from a smartphone (1–180 minutes)
- **Smartphone management UI** - Easy time configuration via browser
- **Docker support** - Simple deployment with Docker Compose

## How It Works

1. The Docker container controls the host's iptables via `nsenter`
2. HTTPS traffic (port 443) from the TV's IP (configured via `TV_IP` environment variable) is blocked/allowed
3. By default, HTTPS traffic is blocked on startup
4. Setting a time limit from a smartphone allows HTTPS traffic for that duration
5. Traffic is blocked again when time expires or manually stopped

**Note:** The current implementation blocks **all HTTPS traffic** from the TV (including sites other than YouTube, such as Netflix and Amazon Prime).

## Architecture

The host machine acts as a NAT gateway for the TV. The TV's default gateway must be set to this host.

```
TV (TV_IP)
  ↓ Default gateway = this host
This host (iptables FORWARD + MASQUERADE)
  ↓
Internet (via router)
```

On container startup, the following are automatically configured:
- IP forwarding enabled
- FORWARD ACCEPT rules for TV traffic
- NAT MASQUERADE rule

## Quick Start

### 1. Set the TV's IP address

Configure the TV's IP address via the `TV_IP` environment variable.

```bash
# Create .env file (recommended)
echo "TV_IP=192.168.1.100" > .env

# Or set directly in the environment section of docker-compose.yml
```

### 2. Set the TV's default gateway

On the TV's network settings, set the default gateway to this host's IP address.

### 3. Start the container on the server

```bash
docker compose up -d
```

### 4. Manage from smartphone

Open the following URL in your smartphone browser:

```
http://[server IP address]:8080/
```

Set the viewing time and click the "Start" button.

## Ports

- **8080** - Management UI (access from smartphone)

## Security Notice

This system grants the following privileges to the Docker container:

- **SYS_ADMIN** - Required to access the host's network namespace via `nsenter`
- **NET_ADMIN** - Required to manipulate iptables rules

These privileges allow the container to modify the host's network configuration. Use only within a **trusted network**. Since the management UI has no authentication, adding authentication or using a reverse proxy is recommended for external access.

## Check Server IP Address

```bash
ip addr show | grep "inet " | grep -v 127.0.0.1
```

or

```bash
hostname -I
```

## Usage

### Setting Viewing Time

1. Open `http://[server IP]:8080/` in your smartphone browser
2. Use quick buttons (15 min / 30 min / 60 min) or enter a custom duration
3. Click the "Start" button
4. HTTPS sites will be accessible on the TV for the set duration

### Stopping Viewing

Click the "Stop" button on the management screen to immediately block HTTPS traffic.

## Requirements

- Docker + Docker Compose
- TV and server on the same network
- **TV's default gateway must be set to this host's IP address** (TV-side configuration)
  - The server acts as a NAT gateway and controls TV traffic via iptables
  - IP forwarding, ACCEPT rules, and MASQUERADE are automatically configured on container startup

## Development Commands

```bash
# Build container
docker compose build

# Start container
docker compose up -d

# View logs
docker compose logs -f

# Stop container
docker compose down

# Restart container
docker compose restart
```

## Testing

### Management API

```bash
# Check status
curl http://localhost:8080/api/status

# Allow access (30 minutes)
curl -X POST http://localhost:8080/api/start \
  -H "Content-Type: application/json" \
  -d '{"minutes": 30}'

# Stop access
curl -X POST http://localhost:8080/api/stop
```

### Check iptables Rules

```bash
# Check iptables rules on the host (search by TV_IP address)
sudo iptables -L FORWARD -n --line-numbers
```

## Troubleshooting

### Blocking Not Working

1. Check if container is running: `docker compose ps`
2. Check iptables rules: `sudo iptables -L FORWARD -n --line-numbers`
3. Verify `TV_IP` is set to the correct TV IP address
4. Check logs: `docker compose logs | grep IPTABLES`

### Cannot Access Management UI

```bash
# Check if container is running
docker compose ps

# View logs
docker compose logs
```

## Technical Specifications

- **Backend**: Python 3.11 + Flask 3.0.0
- **Traffic control**: iptables (via nsenter to host network namespace)
- **Frontend**: HTML/CSS/JavaScript (glassmorphism design)
- **Container**: Docker + Docker Compose
- **Docker privileges**: SYS_ADMIN + NET_ADMIN capabilities

## Documentation

- **[CLAUDE.md](CLAUDE.md)** - Developer guide (architecture, development commands)
- **[doc/TIME_MANAGEMENT.md](doc/TIME_MANAGEMENT.md)** - Time management internals
- **[README_JP.md](README_JP.md)** - Japanese version of this document

## License

MIT
