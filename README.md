# Isaac Sim 講習用 コンテナ環境

Isaac Sim 5.1.0 を Livestream 経由で複数受講者に同時提供するための Docker 構成。
1 グループ = (Tailscale サイドカー + Isaac Sim + Web Viewer) × 1 セットで、A〜D の 4 グループを並走させる。

各グループは独立した Tailscale ノードとして tailnet に参加するため、受講者は自分の端末から
担当グループの Tailscale IP に直接接続できる。

---

## 目次

- [構成概要](#構成概要)
- [前提](#前提)
- [クイックスタート](#クイックスタート)
- [初回セットアップ詳細](#初回セットアップ詳細)
- [日常運用](#日常運用)
- [受講者への配布情報](#受講者への配布情報)
- [完全リセット](#完全リセット)
- [トラブルシュート](#トラブルシュート)

---

## 構成概要

```
train_Isaac_sim/
├── docker-compose.group-a.yml     # グループ A 用 compose (Tailscale + Isaac Sim + Web Viewer)
├── docker-compose.group-b.yml     # グループ B 用
├── docker-compose.group-c.yml     # グループ C 用
├── docker-compose.group-d.yml     # グループ D 用
├── .env.example                   # .env テンプレ (TS_AUTHKEY と各グループの Tailscale IP)
├── materials/                     # 教材の正本 (workspace-* / web-viewer-* に配布する元データ)
│   ├── scripts/
│   │   └── franka_drawer_demo.py  # Franka Open Drawer デモ (Script Editor 用)
│   └── web-viewer/
│       └── stream.config.json.template  # web-viewer の接続設定雛形
├── README.md
└── commands.md                    # よく使うコマンド集
```

各 compose ファイルは以下 3 サービスを起動する。

| サービス        | 役割                                                                       |
| --------------- | -------------------------------------------------------------------------- |
| `tailscale-{x}` | グループ専用 Tailscale ノード (`isaac-group-{x}` のホスト名で参加)         |
| `isaac-{x}`     | Isaac Sim 5.1.0 本体。`network_mode: service:tailscale-{x}` で同居         |
| `web-viewer-{x}`| NVIDIA web-viewer-sample (Vite dev server)。Tailscale 経由でブラウザに配信 |

Isaac Sim は `isaac-sim.streaming.sh` で起動し、
`--/app/livestream/publicEndpointAddress=${PUBLIC_IP_X}` で Tailscale IP を
Livestream の公開エンドポイントとして広告する。受講者は WebRTC クライアント
（または同居の web-viewer）からこの Tailscale IP に接続する。

### gitignore 対象（リポジトリには含まれない）

以下はホスト側にしか存在しない / 機密 / 大容量のため git 管理外。
clone してきた直後はこれらが空なので、後述の手順で揃える。

| パス                   | 中身                                                                |
| ---------------------- | ------------------------------------------------------------------- |
| `.env`                 | TS_AUTHKEY と各グループの Tailscale IP（**コミット禁止**）          |
| `web-viewer-{a,b,c,d}/`| NVIDIA-Omniverse/web-viewer-sample のクローン（4 グループ分）       |
| `workspace-{a,b,c,d}/` | コンテナの `/workspace` マウント先（教材スクリプト・USD などの配布先）|
| `ts-state-{a,b,c,d}/`  | Tailscale 永続 state（root 所有、再認証防止のため保持）             |

### キャッシュ・データの永続化

各グループ独立の named volume として以下を保持する（グループ間で混ざらない）。

- `isaac-kit-cache-{x}`     … `/isaac-sim/kit/cache`
- `isaac-ov-cache-{x}`      … `/root/.cache/ov`
- `isaac-pip-cache-{x}`     … `/root/.cache/pip`
- `isaac-gl-cache-{x}`      … `/root/.cache/nvidia/GLCache`
- `isaac-compute-cache-{x}` … `/root/.nv/ComputeCache`
- `isaac-logs-{x}`          … `/root/.nvidia-omniverse/logs`
- `isaac-data-{x}`          … `/root/.local/share/ov/data`

---

## 前提

- ホスト: Ubuntu 22.04 / NVIDIA Driver + `nvidia-container-toolkit` 導入済み
- Docker (動作確認: `Docker 29.2.1`) / `nvidia` ランタイム有効
- ローカルにビルド済みイメージ `isaac-sim-local:5.1.0` が存在すること
- Tailscale tailnet に参加可能な auth key（reusable 推奨）

---

## クイックスタート

すでに `.env` と各 `web-viewer-{x}/`・`workspace-{x}/` が揃っている場合の最短手順。
**初回はこの前に [初回セットアップ詳細](#初回セットアップ詳細) を実施すること。**

```bash
cd /home/wrs/train_Isaac_sim

# 順次起動 (前のインスタンスが "app ready" になるまで待つ)
for g in a b c d; do
  echo "[$(date +%T)] starting isaac-${g}..."
  docker compose -f docker-compose.group-${g}.yml up -d
  timeout 120 bash -c "until docker logs isaac-${g} 2>&1 | grep -q 'app ready'; do sleep 2; done"
  echo "[$(date +%T)] isaac-${g} ready"
  sleep 5
done
```

> **同時起動禁止**。consumer GPU 1 枚共有のため、Vulkan/CUDA の初期化レースで
> 複数インスタンスがクラッシュする。必ず順番に "app ready" を待ってから次を起動する。

その他の頻出コマンドは [commands.md](commands.md) を参照。

---

## 初回セットアップ詳細

clone 直後のホストで一度だけ実施する手順。所要時間およそ 30 分（Tailscale IP 確定の
往復で待ち時間が多い）。

### 1. `.env` の作成

```bash
cp .env.example .env
# エディタで TS_AUTHKEY を埋める (PUBLIC_IP_* は後で確定するので空のまま OK)
```

`.env` の中身は以下の通り。

```dotenv
TS_AUTHKEY=tskey-auth-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
PUBLIC_IP_A=       # 後述の手順で確定
PUBLIC_IP_B=
PUBLIC_IP_C=
PUBLIC_IP_D=
```

> **`.env` はコミットしない**。`.gitignore` で除外済みだが、誤って `git add -f` しないこと。

### 2. web-viewer の配備

各グループの `web-viewer-{x}/` に NVIDIA の web-viewer-sample をクローンし、
接続先 IP を埋めた `stream.config.json` を配置する。

```bash
# 4 グループ分クローン (各約 200MB + npm install で数百 MB)
for g in a b c d; do
  git clone https://github.com/NVIDIA-Omniverse/web-viewer-sample.git web-viewer-${g}
done

# 依存パッケージのインストール (compose 起動時にコンテナ側で実行されるのでホスト側は任意)
for g in a b c d; do
  (cd web-viewer-${g} && npm install)
done
```

`stream.config.json` は手順 3 で Tailscale IP が確定してから書き込むため、
ひとまず雛形をコピーしておく。

```bash
for g in a b c d; do
  cp materials/web-viewer/stream.config.json.template web-viewer-${g}/stream.config.json
done
```

### 3. Tailscale IP の確定

`.env` の `PUBLIC_IP_*` は初回起動時には未知なので、まず Tailscale サイドカー
だけを上げて割り当てられた IP を取得し、書き戻す。

```bash
# 順次起動 (これも GPU 競合は無いがクリーンに進めるため逐次)
for g in a b c d; do
  docker compose -f docker-compose.group-${g}.yml up -d tailscale-${g}
done

# 割り当て IP の確認
for g in a b c d; do
  printf "PUBLIC_IP_%s=" "${g^^}"
  docker exec tailscale-${g} tailscale ip -4
done
```

出力された IP を `.env` の各 `PUBLIC_IP_*` と `web-viewer-{x}/stream.config.json`
の `local.server` （雛形では `__PUBLIC_IP__`）に書き戻す。

```bash
# 例: グループ A の IP が 100.65.75.48 だった場合
sed -i 's|__PUBLIC_IP__|100.65.75.48|' web-viewer-a/stream.config.json
```

一度確定した IP は `ts-state-{x}/` に状態が残るので、以後の再起動では同じ IP が振られる。

### 4. 教材の配布

`materials/scripts/` の中身を各グループの `workspace-{x}/scripts/` に配る。

```bash
mkdir -p workspace-{a,b,c,d}/scripts
for g in a b c d; do
  cp -r materials/scripts/* workspace-${g}/scripts/
done
```

USD アセット等の追加配布物がある場合も同様に各 `workspace-{x}/` 直下に置く。
これらは `/workspace` としてコンテナにマウントされる。

### 5. Isaac Sim 本体の起動

`.env` の `PUBLIC_IP_*` 反映と Isaac Sim 起動を兼ねて `--force-recreate` する。

```bash
for g in a b c d; do
  echo "[$(date +%T)] starting isaac-${g}..."
  docker compose -f docker-compose.group-${g}.yml up -d --force-recreate
  timeout 180 bash -c "until docker logs isaac-${g} 2>&1 | grep -q 'app ready'; do sleep 2; done"
  echo "[$(date +%T)] isaac-${g} ready"
  sleep 5
done
```

初回はシェーダコンパイル等でかなり時間がかかる（5〜10 分／グループ）。
2 回目以降は named volume にキャッシュされて短縮される。

---

## 日常運用

頻出コマンドは [commands.md](commands.md) にまとめてある。代表例だけ抜粋。

```bash
# 単一グループの再起動 (環境変数を反映)
docker compose -f docker-compose.group-a.yml up -d --force-recreate isaac-a

# ログ追跡
docker logs -f isaac-a

# 停止
docker compose -f docker-compose.group-a.yml down

# 受講者作業のクリア (workspace のみ、キャッシュは残す)
sudo rm -rf workspace-a/* && cp -r materials/scripts workspace-a/scripts
```

---

## 受講者への配布情報

各受講者には担当グループの Tailscale IP を伝える。受講者の端末も同じ tailnet に join
していれば、その IP に直接到達できる。

| グループ | コンテナ        | Tailscale ホスト名 | エンドポイント   |
| -------- | --------------- | ------------------ | ---------------- |
| A        | `isaac-a`       | `isaac-group-a`    | `${PUBLIC_IP_A}` |
| B        | `isaac-b`       | `isaac-group-b`    | `${PUBLIC_IP_B}` |
| C        | `isaac-c`       | `isaac-group-c`    | `${PUBLIC_IP_C}` |
| D        | `isaac-d`       | `isaac-group-d`    | `${PUBLIC_IP_D}` |

接続方法は 2 通り。

1. **Omniverse Streaming Client 等の WebRTC クライアント**
   接続先に `${PUBLIC_IP_{X}}` を指定する。
2. **同居の web-viewer (ブラウザ)**
   `http://${PUBLIC_IP_{X}}:5173` を開く（Vite dev server の既定ポート）。

### 作業ディレクトリの受け渡し

`./workspace-{x}/` がコンテナ内 `/workspace` にマウントされる。受講者の成果物や
追加配布物はこのディレクトリ経由で授受する。

```bash
# 教材の追加配布 (グループ A のみ)
cp -r /path/to/additional_lesson ./workspace-a/

# 全グループに同じ教材を配布
for g in a b c d; do
  cp -r /path/to/additional_lesson ./workspace-${g}/
done
```

---

## 完全リセット

> **要注意**: キャッシュ volume を消すと次回起動でシェーダコンパイル等が再走する（数分〜10 分）。
> `ts-state-{x}/` を消すと `TS_AUTHKEY` を再消費して再認証になる（Tailscale IP も変わり得る）。

```bash
# 1. キャッシュ volume を含めて全削除
for g in a b c d; do
  docker compose -f docker-compose.group-${g}.yml down -v
done

# 2. Tailscale 状態を削除 (root 所有のため sudo)
sudo rm -rf ts-state-{a,b,c,d}

# 3. 受講者の成果物をクリア
sudo rm -rf workspace-{a,b,c,d}/*

# 4. (任意) web-viewer の node_modules もクリア
for g in a b c d; do
  rm -rf web-viewer-${g}/node_modules
done
```

---

## トラブルシュート

### Livestream に繋がらない

```bash
# Isaac Sim 側が広告中の IP を確認
docker exec isaac-a env | grep PUBLIC_IP
```

`.env` の値とずれていたら `docker compose -f docker-compose.group-a.yml up -d --force-recreate isaac-a` で作り直す。

### Tailscale が再認証を要求する

`ts-state-{x}/` の権限・中身を確認。意図せず消えていた場合は `TS_AUTHKEY` を消費して再 join される
（reusable key であればそのまま使える）。

### GPU が見えない

```bash
docker exec isaac-a nvidia-smi
```

失敗時はホスト側の `nvidia-container-toolkit` の状態と Docker daemon の `default-runtime` を確認。

### ディスク不足

```bash
docker system df
df -h /dev/nvme0n1p2
```

Isaac Sim のキャッシュ volume が肥大化しやすい。長期運用時は `docker system prune` や
不要グループの `down -v` を検討。詳細は [commands.md](commands.md#完全リセット-要注意) 参照。

### コンテナ名衝突 / 野良 Isaac Sim コンテナ

`commands.md` の [トラブルシュート節](commands.md#トラブルシュート) に詳述。
