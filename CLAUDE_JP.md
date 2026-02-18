# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## プロジェクト概要

テレビからのHTTPS通信をiptablesで制御し、動画サービスの視聴時間を制限するシステム（video-time-guard）。

### 主な機能

1. **iptablesによるHTTPS通信制御** - テレビのIPからのポート443通信をブロック/許可
2. **時間制限管理** - スマホから視聴時間を設定
3. **管理WebUI** - モダンなグラスモーフィズムデザイン
4. **nsenterによるホストネットワーク制御** - コンテナからホストのiptablesを操作

## 技術スタック

- **管理UI**: Python 3.11 + Flask 3.0.0
- **通信制御**: iptables（nsenter経由でホストネットワーク名前空間を操作）
- **フロントエンド**: HTML/CSS/JavaScript（グラスモーフィズム、アニメーション）
- **コンテナ**: Docker + Docker Compose
- **データ永続化**: JSON ファイル（/app/data/config.json）

## アーキテクチャ

### ポート構成

- **8080** - 管理UI（Flask）

### iptablesによる通信制御

- テレビのIP（環境変数 `TV_IP` で設定、デフォルト: `192.168.1.100`）からのHTTPS通信（ポート443）をFORWARDチェーンで制御
- `nsenter --net=/host_ns` でホストのネットワーク名前空間に入りiptablesを実行
- Docker コンテナに `SYS_ADMIN` + `NET_ADMIN` ケーパビリティを付与
- `/proc/1/ns/net` をコンテナにマウント
- `/proc/sys/net/ipv4/ip_forward` をコンテナにマウント（起動時にIPフォワーディングを自動有効化）

### ネットワーク構成

テレビのデフォルトゲートウェイをこのホストに設定し、NAT（MASQUERADE）でインターネットへ転送します。

```
テレビ (TV_IP)
  ↓ デフォルトゲートウェイ = このホスト
このホスト (iptables FORWARD + MASQUERADE)
  ↓
インターネット（ルーター経由）
```

### ディレクトリ構造

```
video-time-guard/
├── app.py                 # Flask管理UIサーバー + iptables制御
├── templates/
│   └── index.html         # 管理UI（グラスモーフィズムデザイン）
├── data/                  # データ永続化ディレクトリ（Docker volume）
│   └── config.json        # 設定ファイル
├── doc/
│   ├── README.md          # ドキュメント一覧
│   └── TIME_MANAGEMENT.md # 残り時間管理の仕組み
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── README.md
├── CLAUDE.md
├── LICENSE
├── .gitignore
└── .dockerignore
```

## 動作フロー

### 1. テレビからの通信制御

```
テレビ → このホスト（デフォルトGW）→ FORWARD チェーン
                                          ↓
                                   iptablesルール確認
                                      ↓           ↓
                                REJECTルール   REJECTルールなし
                                あり            （ACCEPTルールで通過）
                                  ↓              ↓
                             TCP RST送信      MASQUERADEでNAT変換
                             （接続拒否）      → インターネットへ転送
                                              （動画視聴可能）
```

### 2. 時間設定（スマホ）

```
スマホ → 管理UI(8080) → Flask → config.json 更新
                                    ↓
                            iptablesルール操作
                                    ↓
                         HTTPS通信ブロック/許可
```

### 3. iptables制御

- `app.py` が `nsenter --net=/host_ns` 経由でiptablesコマンドを実行
- **起動時** (`setup_tv_routing()`):
  - IPフォワーディングを有効化（`/host_ip_forward` に `1` を書き込み）
  - `iptables -A FORWARD -s TV_IP -j ACCEPT` でルーティング用ACCEPTルールを追加
  - `iptables -A FORWARD -d TV_IP -m state --state RELATED,ESTABLISHED -j ACCEPT` で戻りパケットを許可
  - `iptables -t nat -A POSTROUTING -s TV_IP -j MASQUERADE` でNAT変換を設定
  - 設定ファイルの状態を読み込んでiptablesを復元
- **開始時**: `iptables -D FORWARD` でREJECTルールを削除（HTTPS許可）
- **停止時/時間切れ時**: `iptables -I FORWARD 1` でREJECTルールを先頭に追加（HTTPS拒否）
- ブロック方式: `REJECT --reject-with tcp-reset`（即座に接続拒否）
- 対象: テレビIP（環境変数 `TV_IP`）からのポート443宛通信

## 開発コマンド

### Docker操作

```bash
# コンテナをビルド
docker compose build

# コンテナを起動（バックグラウンド）
docker compose up -d

# コンテナを停止
docker compose down

# コンテナの状態確認
docker compose ps

# ログを確認（リアルタイム）
docker compose logs -f

# コンテナを再起動
docker compose restart

# コンテナをビルドし直して起動
docker compose up -d --build
```

### テスト

```bash
# 管理API - ステータス確認
curl http://localhost:8080/api/status

# 管理API - アクセス許可（30分）
curl -X POST http://localhost:8080/api/start \
  -H "Content-Type: application/json" \
  -d '{"minutes": 30}'

# 管理API - アクセス停止
curl -X POST http://localhost:8080/api/stop

# iptablesルール確認（ホスト側で実行）
sudo iptables -L FORWARD -n --line-numbers
```

### アクセス方法

- **管理画面**: http://localhost:8080/
- **API ステータス**: http://localhost:8080/api/status

## コンポーネント詳細

### app.py（Flask管理UI + iptables制御）

- Flask Webサーバーをポート8080で起動
- `nsenter` 経由でホストのiptablesを操作
- テレビIP: 環境変数 `TV_IP`（デフォルト: `192.168.1.100`）
- API エンドポイント:
  - `GET /` - 管理UI
  - `GET /api/status` - 現在の状態取得
  - `POST /api/start` - タイマー開始（iptablesブロックルール削除）
  - `POST /api/stop` - タイマー停止（iptablesブロックルール追加）
- 主要関数:
  - `run_iptables_command()` - `nsenter --net=/host_ns` でiptablesコマンド実行（リスト形式引数）
  - `setup_tv_routing()` - 起動時にIPフォワーディング有効化・ACCEPTルール・MASQUERADEを設定
  - `block_https_traffic()` - FORWARDチェーンにREJECTルールを追加
  - `allow_https_traffic()` - FORWARDチェーンからREJECTルールを削除
  - `is_access_allowed()` - 時間切れ確認 + 自動ブロック
  - `get_remaining_time()` - 残り時間を秒で返す

### templates/index.html（管理UI）

- グラスモーフィズムデザイン（`backdrop-filter: blur(20px)`）
- アニメーション付きグラデーション背景
- 50個の浮遊パーティクルエフェクト
- パルスアニメーション付き状態インジケーター
- リアルタイム更新（1秒ごと）

### 設定管理（config.json）

- 保存場所: `/app/data/config.json`
- Docker volumeでホストにマウント（`./data:/app/data`）
- 構造:
  ```json
  {
    "allowed_minutes": 30,
    "start_time": "2024-01-01T10:00:00",
    "end_time": "2024-01-01T10:30:00",
    "is_active": true
  }
  ```

### Docker構成（docker-compose.yml）

- ポート: `8080:8080`（管理UIのみ）
- ボリューム:
  - `./data:/app/data` - 設定ファイル永続化
  - `/proc/1/ns/net:/host_ns:ro` - ホストネットワーク名前空間アクセス
  - `/proc/sys/net/ipv4/ip_forward:/host_ip_forward` - ホストのIPフォワーディング制御
- ケーパビリティ: `SYS_ADMIN`, `NET_ADMIN`（iptables操作に必要）
- 環境変数: `TZ=Asia/Tokyo`, `TV_IP`（テレビのIPアドレス）

### Dockerfile

- ベース: `python:3.11-slim`
- 追加パッケージ: `util-linux`（nsenter）, `iptables`
- 公開ポート: 8080
- エントリポイント: `python app.py`

## 開発時の注意点

### iptablesの操作

- `nsenter --net=/host_ns` でホストのネットワーク名前空間に入る
- `iptables -I FORWARD 1` でチェーン先頭にルールを挿入（優先度最高）
- `iptables -D FORWARD` でルールを削除
- ルール追加前に既存ルールを削除して重複を防止
- `REJECT --reject-with tcp-reset` でTCP RSTを送信（接続を即座に拒否）
- コマンド実行は `subprocess.run()` でリスト形式の引数を使用（`shell=True` 不使用）
- 起動時に以下のルールを自動設定（`-C` で既存確認後、なければ追加）:
  - `iptables -A FORWARD -s TV_IP -j ACCEPT`（テレビ → インターネット）
  - `iptables -A FORWARD -d TV_IP -m state --state RELATED,ESTABLISHED -j ACCEPT`（戻りパケット）
  - `iptables -t nat -A POSTROUTING -s TV_IP -j MASQUERADE`（NAT変換）
- IPフォワーディング: `/proc/sys/net/ipv4/ip_forward`（コンテナ経由でホストに書き込み）

### タイムゾーン

- コンテナ環境変数で `TZ=Asia/Tokyo` を設定済み
- Python の `datetime.now()` は日本時間

### 時間制限

- 最小: 1分
- 最大: 180分（3時間）
- フロントエンドとバックエンドの両方で検証
- 時間切れ時に `is_access_allowed()` が自動でブロックルールを追加

### テレビIPの変更

- 環境変数 `TV_IP` で設定可能
- `docker-compose.yml` または `.env` ファイルで指定
- デフォルト値: `192.168.1.100`

### ブロック範囲

- 現在の実装ではテレビIPからの**全HTTPS通信**（ポート443）をブロック
- YouTube以外のHTTPSサイト（Netflix、Amazon Primeなど）もブロックされる
- HTTP通信（ポート80）は影響を受けない

## トラブルシューティング

### ブロックが機能しない

1. コンテナが起動しているか確認: `docker compose ps`
2. iptablesルールを確認: `sudo iptables -L FORWARD -n --line-numbers`
3. テレビのIPアドレスが `TV_IP` に正しく設定されているか確認
4. コンテナにケーパビリティが付与されているか確認
5. ログを確認: `docker compose logs | grep IPTABLES`

### 時間設定が反映されない

1. `/app/data/config.json` が正しく作成されているか確認
2. iptablesルールが正しく操作されているか確認
3. タイムゾーンが正しいか確認

### nsenterが失敗する

1. `/proc/1/ns/net` がマウントされているか確認
2. `SYS_ADMIN` ケーパビリティが付与されているか確認
3. コンテナ内で `nsenter --net=/host_ns iptables -L` を実行してテスト

### ポート競合

```bash
# ポート8080が使用中の場合
# docker-compose.yml の ports を変更
ports:
  - "9090:8080"  # 管理UI
```

## セキュリティ

- iptablesはカーネルレベルで通信を制御（バイパスが困難）
- 管理UIは認証なし（信頼できるネットワーク内で使用）
- 外部公開する場合は認証機能の追加を推奨
- コンテナに `SYS_ADMIN` + `NET_ADMIN` を付与しているため注意が必要

## 拡張機能の実装例

### 特定時間帯のみ許可

`app.py` の `is_access_allowed()` に時間帯チェックを追加:

```python
def is_access_allowed():
    now = datetime.now()
    # 18:00-21:00のみ許可
    if not (18 <= now.hour < 21):
        return False
    # 既存の時間制限チェック
    ...
```
