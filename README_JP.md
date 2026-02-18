# video-time-guard

テレビからのHTTPS通信をiptablesで制御し、動画サービスの視聴時間を制限するシステムです。

## 機能

- **HTTPS通信制御** - iptablesでテレビからのHTTPS通信をブロック/許可
- **時間制限機能** - スマホから視聴時間を設定（1〜180分）
- **スマホ管理UI** - ブラウザから簡単に時間設定
- **Docker対応** - 簡単にデプロイ可能

## 仕組み

1. Dockerコンテナからホストのiptablesを操作（nsenter経由）
2. テレビのIP（環境変数 `TV_IP` で設定）からのHTTPS通信（ポート443）をブロック/許可
3. デフォルトではHTTPS通信がブロックされた状態
4. スマホから時間を設定すると、その時間だけHTTPS通信を許可
5. 時間切れまたは手動停止でHTTPS通信を再びブロック

**注意**: 現在の実装ではテレビからの**全HTTPS通信**がブロック対象です（YouTube以外のHTTPSサイトも含む）。

## クイックスタート

### 1. テレビのIPアドレスを設定

環境変数 `TV_IP` でテレビのIPアドレスを設定します。

```bash
# .env ファイルを作成（推奨）
echo "TV_IP=192.168.1.100" > .env

# または docker-compose.yml の environment セクションで直接指定
```

### 2. サーバーでコンテナを起動

```bash
docker compose up -d
```

### 3. スマホから管理

ブラウザで以下にアクセス：

```
http://[サーバーのIPアドレス]:8080/
```

視聴時間を設定して「開始」ボタンをクリック。

## ポート

- **8080** - 管理UI（スマホからアクセス）

## セキュリティに関する注意

このシステムはDockerコンテナに以下の特権を付与しています：

- **SYS_ADMIN** - `nsenter` でホストのネットワーク名前空間にアクセスするために必要
- **NET_ADMIN** - iptablesルールを操作するために必要

これらの特権により、コンテナはホストのネットワーク設定を変更できます。**信頼できるネットワーク内**でのみ使用してください。管理UIには認証機能がないため、外部公開する場合は認証機能の追加やリバースプロキシの利用を推奨します。

## サーバーのIPアドレス確認

```bash
ip addr show | grep "inet " | grep -v 127.0.0.1
```

または

```bash
hostname -I
```

## 使い方

### 視聴時間の設定

1. スマホのブラウザで `http://[サーバーIP]:8080/` を開く
2. クイックボタン（15分/30分/60分）または任意の時間を入力
3. 「開始」ボタンをクリック
4. 設定した時間だけテレビでHTTPSサイトが視聴可能になる

### 視聴の停止

管理画面で「停止」ボタンをクリックすると即座にHTTPS通信がブロックされます。

## 必要な条件

- Docker + Docker Compose
- テレビとサーバーが同じネットワーク上にあること
- **テレビのデフォルトゲートウェイをこのサーバーのIPアドレスに設定すること**（テレビ側の設定）
  - サーバーがNATゲートウェイとして機能し、テレビのトラフィックをiptablesで制御します
  - IPフォワーディングの有効化・ACCEPTルール・MASQUERADEはコンテナ起動時に自動で設定されます

## 開発コマンド

```bash
# コンテナのビルド
docker compose build

# コンテナの起動
docker compose up -d

# ログの確認
docker compose logs -f

# コンテナの停止
docker compose down

# コンテナの再起動
docker compose restart
```

## テスト

### 管理API

```bash
# ステータス確認
curl http://localhost:8080/api/status

# アクセス許可（30分）
curl -X POST http://localhost:8080/api/start \
  -H "Content-Type: application/json" \
  -d '{"minutes": 30}'

# アクセス停止
curl -X POST http://localhost:8080/api/stop
```

### iptablesルール確認

```bash
# ホスト側でiptablesルールを確認（TV_IPに設定したアドレスで検索）
sudo iptables -L FORWARD -n --line-numbers
```

## トラブルシューティング

### ブロックが機能しない

1. コンテナが起動しているか確認: `docker compose ps`
2. iptablesルールを確認: `sudo iptables -L FORWARD -n --line-numbers`
3. テレビのIPアドレスが `TV_IP` に正しく設定されているか確認
4. ログを確認: `docker compose logs | grep IPTABLES`

### 管理画面にアクセスできない

```bash
# コンテナが起動しているか確認
docker compose ps

# ログを確認
docker compose logs
```

## 技術仕様

- **バックエンド**: Python 3.11 + Flask 3.0.0
- **通信制御**: iptables（nsenter経由でホストネットワーク名前空間を操作）
- **フロントエンド**: HTML/CSS/JavaScript（グラスモーフィズムデザイン）
- **コンテナ**: Docker + Docker Compose
- **Docker特権**: SYS_ADMIN + NET_ADMIN ケーパビリティ

## ドキュメント

- **[CLAUDE.md](CLAUDE.md)** - 開発者向けガイド（アーキテクチャ、開発コマンド）
- **[doc/TIME_MANAGEMENT.md](doc/TIME_MANAGEMENT.md)** - 残り時間管理の仕組み（詳細な動作フロー）

## ライセンス

MIT
