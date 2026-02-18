# 残り時間管理の仕組み

このドキュメントでは、動画サービス視聴制限システムにおける残り時間管理の仕組みを詳しく解説します。

## データの保存場所

残り時間などの情報は **`/app/data/config.json`** ファイルに保存されています。

Dockerコンテナ内のパスは `/app/data/config.json` ですが、`docker-compose.yml` で `./data:/app/data` とマウントされているため、ホスト側では `./data/config.json` として永続化されます。

## データ構造

```json
{
  "allowed_minutes": 30,
  "start_time": "2024-01-01T10:00:00",
  "end_time": "2024-01-01T10:30:00",
  "is_active": true
}
```

### フィールド説明

| フィールド | 型 | 説明 |
|-----------|-----|------|
| `allowed_minutes` | number | 設定された視聴時間（分） |
| `start_time` | string or null | 開始時刻（ISO 8601形式） |
| `end_time` | string or null | 終了予定時刻（ISO 8601形式） |
| `is_active` | boolean | 現在アクティブかどうか |

### 状態の例

#### 停止中
```json
{
  "allowed_minutes": 0,
  "start_time": null,
  "end_time": null,
  "is_active": false
}
```

#### アクティブ（30分設定）
```json
{
  "allowed_minutes": 30,
  "start_time": "2024-01-01T10:00:00",
  "end_time": "2024-01-01T10:30:00",
  "is_active": true
}
```

## アーキテクチャ概要

残り時間管理は2つのコンポーネントで構成されています：

```mermaid
graph TB
    A[フロントエンド<br/>templates/index.html] -->|GET /api/status<br/>1秒ごと| B[Flask管理API<br/>app.py]
    B -->|読み書き| C[(config.json)]
    B -->|nsenter経由| D[iptables<br/>ホストネットワーク名前空間]
    E[テレビ] -->|HTTPS通信| F[ルーター]
    F -->|FORWARDチェーン| D
    G[スマホ] -->|時間設定| B
    G -->|UI表示| A
```

**コンポーネント間の連携:**

1. **フロントエンド (templates/index.html)**
   - 役割: ユーザーインターフェース
   - 動作: 1秒ごとにAPIを呼び出して残り時間を取得・表示

2. **Flask管理API (app.py)**
   - 役割: 時間設定の管理、API提供、iptables操作
   - 動作:
     - 時間設定を受け付け、config.jsonに保存
     - 残り時間を計算してフロントエンドに返却
     - nsenter経由でiptablesルールを追加/削除

## 動作フロー

### 1. 時間設定の流れ

```mermaid
sequenceDiagram
    participant U as ユーザー(スマホ)
    participant F as フロントエンド
    participant A as app.py
    participant C as config.json
    participant I as iptables

    U->>F: 「30分」を入力して「開始」ボタンをクリック
    F->>A: POST /api/start {"minutes": 30}
    Note over A: 1. 入力値の検証<br/>1〜180分の範囲内かチェック
    Note over A: 2. 時刻の計算<br/>now = 10:00:00<br/>end_time = 10:30:00
    A->>C: save_config() で保存
    A->>I: allow_https_traffic()<br/>iptables -D FORWARD ... REJECT
    Note over I: ブロックルールを削除<br/>→ HTTPS通信が通過可能に
    A->>F: {"success": true, "message": "30分間のアクセスを許可"}
    F->>U: 成功メッセージを表示
```

**処理の詳細:**

1. **ユーザー操作 (スマホ)**
   - 視聴時間（例: 30分）を入力
   - 「開始」ボタンをクリック

2. **APIリクエスト**
   - `POST /api/start`
   - リクエストボディ: `{"minutes": 30}`

3. **app.py:start_timer() の処理**

   **ステップ1: 入力値の検証**
   ```python
   if minutes <= 0 or minutes > 180:
       return error  # 1～180分の範囲内かチェック
   ```

   **ステップ2: 時刻の計算**
   ```python
   now = datetime.now()          # 2024-01-01 10:00:00
   end_time = now + timedelta(minutes=30)  # 10:30:00
   ```

   **ステップ3: config作成・保存**
   ```python
   config = {
       "allowed_minutes": 30,
       "start_time": "2024-01-01T10:00:00",
       "end_time": "2024-01-01T10:30:00",
       "is_active": True
   }
   save_config(config)
   ```

   **ステップ4: iptablesでHTTPS通信を許可**
   ```python
   allow_https_traffic()
   # → nsenter --net=/host_ns iptables -D FORWARD -s <TV_IP> -p tcp --dport 443 -j REJECT ...
   ```

### 2. 残り時間表示の流れ（1秒ごとに更新）

```mermaid
sequenceDiagram
    participant B as ブラウザ(スマホ)
    participant A as app.py:status()
    participant G as app.py:get_remaining_time()
    participant C as config.json
    participant F as formatTime()

    Note over B: setInterval(updateStatus, 1000)<br/>1秒ごとに自動実行

    B->>A: GET /api/status
    A->>C: load_config() で読み込み
    C-->>A: end_time: "10:30:00"
    A->>G: get_remaining_time() を呼び出し
    Note over G: now = 10:15:00<br/>end_time = 10:30:00
    Note over G: remaining = (10:30:00 - 10:15:00)<br/>= 900秒
    G-->>A: 900
    A-->>B: {"is_allowed": true, "remaining_seconds": 900}
    B->>F: formatTime(900)
    Note over F: 900秒 → "15:00"
    F-->>B: "15:00"
    Note over B: 画面に「15:00」と表示<br/>1秒後に「14:59」に更新
```

**処理の詳細:**

1. **定期実行の開始 (index.html)**
   ```javascript
   updateStatus();  // 即座に1回実行
   setInterval(updateStatus, 1000);  // 1秒ごとに繰り返し実行
   ```

2. **app.py:status() の処理**
   ```python
   config = load_config()           # config.jsonを読み込み
   allowed = is_access_allowed()    # アクセス可否を判定
   remaining = get_remaining_time() # 残り時間を計算

   return jsonify({
       'is_allowed': allowed,
       'remaining_seconds': remaining,  # 900秒
       'allowed_minutes': config['allowed_minutes']
   })
   ```

3. **app.py:get_remaining_time() の処理**
   ```python
   now = datetime.now()                           # 10:15:00
   end_time = datetime.fromisoformat(config['end_time'])  # 10:30:00
   remaining = (end_time - now).total_seconds()   # 900秒
   return max(0, int(remaining))
   ```

4. **フロントエンドでの表示**
   ```javascript
   function formatTime(seconds) {  // seconds = 900
       const minutes = Math.floor((900 % 3600) / 60); // 15
       const secs = 900 % 60;                         // 0
       return "15:00";
   }
   timer.textContent = formatTime(data.remaining_seconds);
   ```

### 3. 時間切れ時の自動ブロック

```mermaid
sequenceDiagram
    participant B as ブラウザ(スマホ)
    participant A as app.py:is_access_allowed()
    participant C as config.json
    participant I as iptables

    B->>A: GET /api/status（1秒ごと）
    A->>C: load_config()
    Note over A: now = 10:30:01<br/>end_time = 10:30:00<br/>now > end_time → 時間切れ
    A->>C: is_active = false に更新
    A->>I: block_https_traffic()<br/>iptables -I FORWARD 1 ... REJECT
    Note over I: ブロックルールを追加<br/>→ HTTPS通信がブロックされる
    A-->>B: {"is_allowed": false, "remaining_seconds": 0}
    Note over B: 表示: "00:00"<br/>ステータス: "アクセス不可"
```

**app.py:is_access_allowed() の処理:**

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
        # 時間切れ: 設定をリセット & iptablesでブロック
        config['is_active'] = False
        config['start_time'] = None
        config['end_time'] = None
        save_config(config)
        block_https_traffic()  # ← iptablesブロックルール追加
        return False

    return True
```

## 重要なポイント

### 1. データは1箇所に保存

すべての時間情報は `/app/data/config.json` のみに保存されます。

**メリット:**
- データの不整合が発生しない
- シンプルで理解しやすい

### 2. 計算は毎回リアルタイム

残り時間は保存されず、毎回 `end_time - now` で計算されます。

**保存されるもの:**
```json
{
  "end_time": "2024-01-01T10:30:00"
}
```

**保存されないもの:**
```json
{
  "remaining_seconds": 900
}
```

**メリット:**
- サーバー再起動しても正確
- Dockerコンテナが落ちても問題なし

### 3. フロントエンドは1秒ごとに更新

```javascript
setInterval(updateStatus, 1000);  // 1000ms = 1秒
```

ブラウザが1秒ごとにAPIを呼び出し、最新の残り時間を取得して表示します。

### 4. 時間切れ時の自動ブロック

`is_access_allowed()` が時間切れを検知すると、自動的に:
1. `config.json` の `is_active` を `false` に更新
2. `block_https_traffic()` でiptablesブロックルールを追加

これにより、ブラウザからのステータス確認時に時間切れが検知され、自動的にブロックが有効になります。

### 5. 時刻ベースの判定

タイマーではなく**終了時刻（end_time）で判定**します。

**タイマー方式（採用していない）:**
```python
remaining_seconds = 1800  # 30分 = 1800秒
while remaining_seconds > 0:
    time.sleep(1)
    remaining_seconds -= 1
```

**時刻ベース方式（採用）:**
```python
end_time = "2024-01-01T10:30:00"
if datetime.now() > datetime.fromisoformat(end_time):
    # 時間切れ
```

**メリット:**
- サーバー再起動しても正確
- プロセスが停止しても時間は進む

## 停止処理

「停止」ボタンを押したときの処理：

```python
@app.route('/api/stop', methods=['POST'])
def stop_timer():
    config = load_config()
    config['is_active'] = False
    config['start_time'] = None
    config['end_time'] = None
    save_config(config)
    block_https_traffic()  # iptablesブロックルール追加
    return jsonify({'success': True, 'message': 'アクセスを停止しました'})
```

`is_active` を `False` にし、iptablesでHTTPS通信をブロックすることで、即座にアクセスが制限されます。

## タイムラインの例

```
10:00:00 - ユーザーが「30分」を設定して開始
           ├─ config.json: start_time: "10:00:00", end_time: "10:30:00", is_active: true
           └─ iptables: ブロックルール削除 → HTTPS通信許可

10:15:00 - ブラウザが残り時間を取得
           ├─ 計算: 10:30:00 - 10:15:00 = 15分 = 900秒
           └─ 表示: "15:00"

10:29:59 - ブラウザが残り時間を取得
           ├─ 計算: 10:30:00 - 10:29:59 = 1秒
           └─ 表示: "00:01"

10:30:01 - ブラウザがステータスを取得
           ├─ is_access_allowed() が時間切れを検知
           ├─ config.json: is_active = false に更新
           ├─ iptables: ブロックルール追加 → HTTPS通信ブロック
           └─ 表示: "00:00"（アクセス不可）
```

## 動作確認コマンド

### 残り時間を確認

```bash
# APIで確認
curl http://localhost:8080/api/status | jq

# 出力例
{
  "is_allowed": true,
  "remaining_seconds": 900,
  "allowed_minutes": 30
}
```

### config.jsonを直接確認

```bash
# Dockerコンテナ内
docker exec video-time-guard cat /app/data/config.json | jq

# ホスト側
cat ./data/config.json | jq
```

### iptablesルールを確認

```bash
# ホスト側でブロックルールの有無を確認
sudo iptables -L FORWARD -n --line-numbers
```

### ログで動作を確認

```bash
docker compose logs -f | grep IPTABLES

# 出力例
[IPTABLES] Blocking HTTPS traffic from 192.168.1.100
[IPTABLES] Success: iptables -I FORWARD 1 -s 192.168.1.100 -p tcp --dport 443 -j REJECT --reject-with tcp-reset
```

## 関連ファイル

| ファイル | 説明 | 主な関数/処理 |
|---------|------|-------------|
| `app.py` | Flask管理API + iptables制御 | `start_timer()`, `stop_timer()`, `get_remaining_time()`, `is_access_allowed()`, `block_https_traffic()`, `allow_https_traffic()` |
| `templates/index.html` | フロントエンドUI | `updateStatus()`, `formatTime()`, `setInterval()` |
| `data/config.json` | 設定ファイル | 時間情報の永続化 |

## まとめ

1. **データは1箇所**: `config.json` のみに保存
2. **計算は毎回**: 終了時刻から現在時刻を引いて残り時間を算出
3. **更新は1秒ごと**: フロントエンドが定期的にAPIを呼び出し
4. **iptables制御**: 時間切れ時に自動でブロックルール追加
5. **時刻ベース**: タイマーではなく終了時刻で判定

この設計により、**サーバー再起動やコンテナの再起動にも耐えられる**堅牢な時間管理システムを実現しています。
