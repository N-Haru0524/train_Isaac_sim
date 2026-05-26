# よく使うコマンド集

`train_Isaac_sim` リポジトリで頻繁に使うコマンドをまとめる。
詳細な背景は [README.md](README.md) を参照。

---

## 起動 / 停止

### 全グループ一括

> **重要: 同時起動禁止**。consumer GPU 1 枚共有のため、Vulkan/CUDA の初期化レースで複数インスタンスがクラッシュする。
> 固定 sleep (30/40 秒) でも前のインスタンスが完全レディ前に次が来ると巻き込まれて落ちるので、**ログから "app ready" を検知してから次を起動する**。

```bash
# 起動 (前のインスタンスが "app ready" になってから次を起動)
cd /home/wrs/train_Isaac_sim
for g in a b c d; do
  echo "[$(date +%T)] starting isaac-${g}..."
  docker compose -f docker-compose.group-${g}.yml up -d
  timeout 120 bash -c "until docker logs isaac-${g} 2>&1 | grep -q 'app ready'; do sleep 2; done"
  echo "[$(date +%T)] isaac-${g} ready"
  sleep 5  # GPU 状態が落ち着く余裕
done
# 4 グループ合計 約 3 分

# 停止
for g in a b c d; do
  docker compose -f docker-compose.group-${g}.yml down
done
```

### 単一グループ ({x} = a/b/c/d)

```bash
# 起動
docker compose -f docker-compose.group-{x}.yml up -d

# 停止 (volume は残す)
docker compose -f docker-compose.group-{x}.yml down

# 永続データも含めて完全削除
docker compose -f docker-compose.group-{x}.yml down -v

# 環境変数の変更を反映して再生成
docker compose -f docker-compose.group-{x}.yml up -d --force-recreate isaac-{x}
```

### 再起動

```bash
# 単一グループの再起動 (Isaac Sim のみ)
docker restart isaac-{x}

# 単一グループの再起動 (Tailscale 含む両方)
docker restart isaac-{x} tailscale-{x}

# compose 経由での再起動
docker compose -f docker-compose.group-{x}.yml restart

# 全グループまとめて再起動
for g in a b c d; do
  docker compose -f docker-compose.group-${g}.yml restart
done
```

---

## 状態確認

```bash
# 起動中コンテナの一覧
docker ps --format 'table {{.Names}}\t{{.Status}}'

# 全 isaac/tailscale コンテナ (停止中含む)
docker ps -a --filter "name=isaac-" --filter "name=tailscale-"

# ネットワーク確認
docker network ls | grep train_isaac_sim
```

---

## ログ確認

```bash
# Isaac Sim のログ追跡
docker logs -f isaac-{x}

# 最新 100 行のみ
docker logs --tail 100 isaac-{x}

# Tailscale 側のログ
docker logs -f tailscale-{x}
```

---

## Tailscale 関連

```bash
# 割り当て IP を確認
docker exec tailscale-{x} tailscale ip -4

# Tailscale ステータス
docker exec tailscale-{x} tailscale status

# Isaac Sim 側が広告中の IP を確認
docker exec isaac-{x} env | grep PUBLIC_IP
```

---

## コンテナ内に入る / 確認

```bash
# Isaac Sim コンテナに shell で入る
docker exec -it isaac-{x} bash

# GPU が見えているか確認
docker exec isaac-{x} nvidia-smi

# 環境変数の確認
docker exec isaac-{x} env
```

---

## 完全リセット (要注意)

> キャッシュ削除で次回起動が大幅に遅くなる。ts-state 削除で再認証が必要。

```bash
# キャッシュ volume を全削除
for g in a b c d; do
  docker compose -f docker-compose.group-${g}.yml down -v
done

# Tailscale 状態を削除
sudo rm -rf ts-state-{a,b,c,d}

# 受講者の成果物をクリア
sudo rm -rf workspace-{a,b,c,d}/*
```

---

## 教材配布

リポジトリ同梱の教材は `materials/` 配下が正本。各 `workspace-{x}/scripts/` に配る。

```bash
# materials/scripts/ を全グループに配布
for g in a b c d; do
  mkdir -p workspace-${g}/scripts
  cp -r materials/scripts/* workspace-${g}/scripts/
done

# 追加教材を全グループに配布
for g in a b c d; do
  cp -r /path/to/extra_lesson ./workspace-${g}/
done

# 特定グループのみ
cp -r /path/to/extra_lesson ./workspace-a/
```

---

## ディスク管理

```bash
# Docker のディスク使用状況
docker system df

# 未使用リソースの削除
docker system prune

# ホストのディスク使用率 (Isaac Sim のディスクが圧迫されやすい)
df -h /dev/nvme0n1p2
```

---

## トラブルシュート

### コンテナ名衝突 (`Conflict. The container name "/xxx" is already in use`)

前回の `up` が中途半端に終わった、または `down` せずに再度 `up` したときに発生する。
新しい `up` が同名コンテナを作ろうとして既存コンテナと衝突する。

```bash
# 残骸を含めて一度きれいに片付ける
docker compose -f docker-compose.group-{x}.yml down

# 上記でも消えない孤児コンテナがあれば名指しで削除
docker rm -f isaac-{x} tailscale-{x} web-viewer-{x}

# 改めて up
docker compose -f docker-compose.group-{x}.yml up -d
```

> **予防**: 起動前は必ず `docker compose ... down` を入れる。特に for ループでまとめて起動するときは、
> 前回の状態を引きずらないよう冒頭で全グループ `down` してから回すのが安全。

### 身に覚えのない Isaac Sim コンテナが GPU を掴んでいる

`docker ps` に `hopeful_jepsen` のような auto-generated 名のコンテナが居て、`nvcr.io/nvidia/isaac-sim:5.1.0`
が動いているケース。これは **compose 経由ではなく、手動 `docker run` で起動した残骸**。
イメージの entrypoint (`/isaac-sim/runheadless.sh`) が常駐するため、`docker run ... ls /isaac-sim/` のような
調査コマンドでも Isaac Sim が裏で起動し続けて GPU・ポート (47998/udp, 49100/tcp) を掴んでしまう。

```bash
# compose 管轄かどうかを判別 (compose ラベルの有無)
docker inspect <name> --format '{{.Config.Labels}}' | grep -o 'com.docker.compose.[^ ]*'
# 空なら compose 外 → 安全に削除可

# compose 外の Isaac Sim コンテナを全部止める
docker ps --filter "ancestor=nvcr.io/nvidia/isaac-sim:5.1.0" --format '{{.Names}}' \
  | xargs -r docker rm -f
```

> **見分け方の決め手**: 名前が auto-generated / `container_name` 指定の `isaac-{a..d}` でない / イメージが
> `isaac-sim-local:5.1.0` ではなく `nvcr.io/nvidia/isaac-sim:5.1.0` / `com.docker.compose.*` ラベルが無い。
> いずれかが当てはまれば compose 外の野良コンテナ。

### `up` 失敗後の中途半端な状態を確認

```bash
# Created だけで Up していないコンテナを含めて確認
docker ps -a --filter "name=isaac-" --filter "name=tailscale-" --filter "name=web-viewer-"
```
