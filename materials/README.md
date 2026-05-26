# materials/

受講者の `workspace-{a,b,c,d}/` および `web-viewer-{a,b,c,d}/` に配布する
教材・テンプレートのマスターコピー。各グループのディレクトリはホスト側で
独立に生成されるため、ここを正本として配布スクリプト等で同期する。

## 構成

```
materials/
├── scripts/
│   └── franka_drawer_demo.py   # /workspace/scripts に配布する Isaac Sim Script Editor 用デモ
└── web-viewer/
    └── stream.config.json.template  # 各 web-viewer-{x}/ に配布、__PUBLIC_IP__ を Tailscale IP に置換
```

## 配布手順

ルート README の「初回セットアップ」節を参照。
