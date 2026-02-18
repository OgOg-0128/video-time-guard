# Time Management Internals

This document explains in detail how remaining time is managed in the video streaming time restriction system.

## Data Storage

Time information is stored in **`/app/data/config.json`**.

The path inside the Docker container is `/app/data/config.json`, but since `docker-compose.yml` mounts it as `./data:/app/data`, it is persisted on the host as `./data/config.json`.

## Data Structure

```json
{
  "allowed_minutes": 30,
  "start_time": "2024-01-01T10:00:00",
  "end_time": "2024-01-01T10:30:00",
  "is_active": true
}
```

### Field Description

| Field | Type | Description |
|-------|------|-------------|
| `allowed_minutes` | number | Configured viewing time (minutes) |
| `start_time` | string or null | Start time (ISO 8601 format) |
| `end_time` | string or null | Scheduled end time (ISO 8601 format) |
| `is_active` | boolean | Whether currently active |

### State Examples

#### Stopped
```json
{
  "allowed_minutes": 0,
  "start_time": null,
  "end_time": null,
  "is_active": false
}
```

#### Active (30-minute setting)
```json
{
  "allowed_minutes": 30,
  "start_time": "2024-01-01T10:00:00",
  "end_time": "2024-01-01T10:30:00",
  "is_active": true
}
```

## Architecture Overview

The time management system consists of two components:

```mermaid
graph TB
    A[Frontend<br/>templates/index.html] -->|GET /api/status<br/>every second| B[Flask Management API<br/>app.py]
    B -->|read/write| C[(config.json)]
    B -->|via nsenter| D[iptables<br/>host network namespace]
    E[TV] -->|HTTPS traffic| F[This host]
    F -->|FORWARD chain| D
    G[Smartphone] -->|time setting| B
    G -->|UI display| A
```

**Component interaction:**

1. **Frontend (templates/index.html)**
   - Role: User interface
   - Behavior: Calls API every second to retrieve and display remaining time

2. **Flask Management API (app.py)**
   - Role: Time setting management, API provision, iptables operations
   - Behavior:
     - Accepts time settings and saves to config.json
     - Calculates remaining time and returns to frontend
     - Adds/removes iptables rules via nsenter

## Operation Flow

### 1. Time Setting Flow

```mermaid
sequenceDiagram
    participant U as User (Smartphone)
    participant F as Frontend
    participant A as app.py
    participant C as config.json
    participant I as iptables

    U->>F: Enter "30 minutes" and click "Start"
    F->>A: POST /api/start {"minutes": 30}
    Note over A: 1. Validate input<br/>Check if within 1–180 minutes
    Note over A: 2. Calculate times<br/>now = 10:00:00<br/>end_time = 10:30:00
    A->>C: Save via save_config()
    A->>I: allow_https_traffic()<br/>iptables -D FORWARD ... REJECT
    Note over I: Delete block rule<br/>→ HTTPS traffic can pass
    A->>F: {"success": true, "message": "Access allowed for 30 minutes"}
    F->>U: Display success message
```

**Processing details:**

1. **User operation (smartphone)**
   - Enter viewing time (e.g. 30 minutes)
   - Click "Start" button

2. **API request**
   - `POST /api/start`
   - Request body: `{"minutes": 30}`

3. **app.py:start_timer() processing**

   **Step 1: Validate input**
   ```python
   if minutes <= 0 or minutes > 180:
       return error  # Check if within 1–180 minutes
   ```

   **Step 2: Calculate times**
   ```python
   now = datetime.now()                         # 2024-01-01 10:00:00
   end_time = now + timedelta(minutes=30)       # 10:30:00
   ```

   **Step 3: Create and save config**
   ```python
   config = {
       "allowed_minutes": 30,
       "start_time": "2024-01-01T10:00:00",
       "end_time": "2024-01-01T10:30:00",
       "is_active": True
   }
   save_config(config)
   ```

   **Step 4: Allow HTTPS traffic via iptables**
   ```python
   allow_https_traffic()
   # → nsenter --net=/host_ns iptables -D FORWARD -s <TV_IP> -p tcp --dport 443 -j REJECT ...
   ```

### 2. Remaining Time Display Flow (updated every second)

```mermaid
sequenceDiagram
    participant B as Browser (Smartphone)
    participant A as app.py:status()
    participant G as app.py:get_remaining_time()
    participant C as config.json
    participant F as formatTime()

    Note over B: setInterval(updateStatus, 1000)<br/>Auto-executed every second

    B->>A: GET /api/status
    A->>C: Load via load_config()
    C-->>A: end_time: "10:30:00"
    A->>G: Call get_remaining_time()
    Note over G: now = 10:15:00<br/>end_time = 10:30:00
    Note over G: remaining = (10:30:00 - 10:15:00)<br/>= 900 seconds
    G-->>A: 900
    A-->>B: {"is_allowed": true, "remaining_seconds": 900}
    B->>F: formatTime(900)
    Note over F: 900 seconds → "15:00"
    F-->>B: "15:00"
    Note over B: Display "15:00" on screen<br/>Updates to "14:59" after 1 second
```

**Processing details:**

1. **Start periodic execution (index.html)**
   ```javascript
   updateStatus();                         // Execute once immediately
   setInterval(updateStatus, 1000);        // Repeat every second
   ```

2. **app.py:status() processing**
   ```python
   config = load_config()           # Load config.json
   allowed = is_access_allowed()    # Determine access permission
   remaining = get_remaining_time() # Calculate remaining time

   return jsonify({
       'is_allowed': allowed,
       'remaining_seconds': remaining,  # 900 seconds
       'allowed_minutes': config['allowed_minutes']
   })
   ```

3. **app.py:get_remaining_time() processing**
   ```python
   now = datetime.now()                                        # 10:15:00
   end_time = datetime.fromisoformat(config['end_time'])       # 10:30:00
   remaining = (end_time - now).total_seconds()                # 900 seconds
   return max(0, int(remaining))
   ```

4. **Frontend display**
   ```javascript
   function formatTime(seconds) {  // seconds = 900
       const minutes = Math.floor((900 % 3600) / 60); // 15
       const secs = 900 % 60;                          // 0
       return "15:00";
   }
   timer.textContent = formatTime(data.remaining_seconds);
   ```

### 3. Automatic Blocking on Expiry

```mermaid
sequenceDiagram
    participant B as Browser (Smartphone)
    participant A as app.py:is_access_allowed()
    participant C as config.json
    participant I as iptables

    B->>A: GET /api/status (every second)
    A->>C: load_config()
    Note over A: now = 10:30:01<br/>end_time = 10:30:00<br/>now > end_time → expired
    A->>C: Update is_active = false
    A->>I: block_https_traffic()<br/>iptables -I FORWARD 1 ... REJECT
    Note over I: Add block rule<br/>→ HTTPS traffic is blocked
    A-->>B: {"is_allowed": false, "remaining_seconds": 0}
    Note over B: Display: "00:00"<br/>Status: "Access denied"
```

**app.py:is_access_allowed() processing:**

```python
def is_access_allowed():
    config = load_config()

    if not config['is_active']:
        return False

    if not config['end_time']:
        return False

    now = datetime.now()
    end_time = datetime.fromisoformat(config['end_time'])

    if now > end_time:
        # Expired: reset config & block via iptables
        config['is_active'] = False
        config['start_time'] = None
        config['end_time'] = None
        save_config(config)
        block_https_traffic()  # ← Add iptables block rule
        return False

    return True
```

## Key Points

### 1. Data Stored in One Place

All time information is stored only in `/app/data/config.json`.

**Benefits:**
- No data inconsistency
- Simple and easy to understand

### 2. Calculated in Real Time Every Request

Remaining time is not stored — it is calculated each time as `end_time - now`.

**What is stored:**
```json
{
  "end_time": "2024-01-01T10:30:00"
}
```

**What is NOT stored:**
```json
{
  "remaining_seconds": 900
}
```

**Benefits:**
- Accurate even after server restart
- No problem if Docker container goes down

### 3. Frontend Updates Every Second

```javascript
setInterval(updateStatus, 1000);  // 1000ms = 1 second
```

The browser calls the API every second to fetch and display the latest remaining time.

### 4. Automatic Blocking on Expiry

When `is_access_allowed()` detects expiry, it automatically:
1. Updates `is_active` to `false` in `config.json`
2. Adds iptables block rule via `block_https_traffic()`

This means blocking becomes active when the browser's status check detects expiry.

### 5. Time-based Evaluation

Uses **end time (end_time)** for evaluation rather than a countdown timer.

**Timer approach (not used):**
```python
remaining_seconds = 1800  # 30 min = 1800 seconds
while remaining_seconds > 0:
    time.sleep(1)
    remaining_seconds -= 1
```

**Time-based approach (used):**
```python
end_time = "2024-01-01T10:30:00"
if datetime.now() > datetime.fromisoformat(end_time):
    # Expired
```

**Benefits:**
- Accurate even after server restart
- Time advances even if the process is stopped

## Stop Processing

Processing when "Stop" button is pressed:

```python
@app.route('/api/stop', methods=['POST'])
def stop_timer():
    config = load_config()
    config['is_active'] = False
    config['start_time'] = None
    config['end_time'] = None
    save_config(config)
    block_https_traffic()  # Add iptables block rule
    return jsonify({'success': True, 'message': 'Access stopped'})
```

Sets `is_active` to `False` and blocks HTTPS traffic via iptables for immediate access restriction.

## Timeline Example

```
10:00:00 - User sets "30 minutes" and starts
           ├─ config.json: start_time: "10:00:00", end_time: "10:30:00", is_active: true
           └─ iptables: Delete block rule → HTTPS traffic allowed

10:15:00 - Browser retrieves remaining time
           ├─ Calculation: 10:30:00 - 10:15:00 = 15 min = 900 seconds
           └─ Display: "15:00"

10:29:59 - Browser retrieves remaining time
           ├─ Calculation: 10:30:00 - 10:29:59 = 1 second
           └─ Display: "00:01"

10:30:01 - Browser retrieves status
           ├─ is_access_allowed() detects expiry
           ├─ config.json: is_active = false updated
           ├─ iptables: Add block rule → HTTPS traffic blocked
           └─ Display: "00:00" (access denied)
```

## Verification Commands

### Check Remaining Time

```bash
# Check via API
curl http://localhost:8080/api/status | jq

# Example output
{
  "is_allowed": true,
  "remaining_seconds": 900,
  "allowed_minutes": 30
}
```

### Check config.json Directly

```bash
# Inside Docker container
docker exec video-time-guard cat /app/data/config.json | jq

# On host
cat ./data/config.json | jq
```

### Check iptables Rules

```bash
# Check for block rules on host
sudo iptables -L FORWARD -n --line-numbers
```

### Check Logs

```bash
docker compose logs -f | grep IPTABLES

# Example output
[IPTABLES] Blocking HTTPS traffic from 192.168.1.100
[IPTABLES] Success: iptables -I FORWARD 1 -s 192.168.1.100 -p tcp --dport 443 -j REJECT --reject-with tcp-reset
```

## Related Files

| File | Description | Key Functions/Processing |
|------|-------------|--------------------------|
| `app.py` | Flask management API + iptables control | `start_timer()`, `stop_timer()`, `get_remaining_time()`, `is_access_allowed()`, `block_https_traffic()`, `allow_https_traffic()` |
| `templates/index.html` | Frontend UI | `updateStatus()`, `formatTime()`, `setInterval()` |
| `data/config.json` | Configuration file | Time information persistence |

## Summary

1. **Data in one place**: Stored only in `config.json`
2. **Calculated every time**: Remaining time is derived from `end_time - now`
3. **Updated every second**: Frontend calls API periodically
4. **iptables control**: Block rule added automatically on expiry
5. **Time-based**: Evaluated by end time, not a countdown timer

This design achieves a robust time management system that **survives server and container restarts**.
