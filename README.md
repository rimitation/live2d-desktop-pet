# live2d-desktop-pet

1枚絵のキャラクターイラストから、瞬き・口パク・ゆるやかな揺れのある
「Live2D風」デスクトップペットを作るツールです。
VOICEVOXと連携して喋らせることもできます（音声の振幅に合わせて口が動きます）。

仕組みは単純で、パーツ分けはしません。ベース画像全体をゆっくり揺らし、
瞬きと口の動きだけ、表情差分から切り取った羽根付きパッチを重ねて表現します。

> **キャラクター画像は含まれていません。** 自分のイラストを用意してください。

## 必要なもの

- Python 3.10以上（レイヤー生成とブラウザ版サーバー用）
- `pip install -r requirements.txt`（numpy / Pillow / scipy）
- Node.js + Electron（デスクトップペット版。`pet/` で `npm install`）
- [VOICEVOX](https://voicevox.hiroshiba.jp/)（喋らせる場合。別途インストールし、エンジンを起動しておく）

## 1. 画像を用意する

同じキャンバスサイズ・白背景で、次の4枚を用意します。

1. ベース（通常の表情）
2. 目を閉じた差分
3. 口を少し開けた差分
4. 口を開けた差分

差分は顔以外がピクセル単位で一致していなくても大丈夫です。
目・口の周りの楕円パッチだけを使うためです。

## 2. レイヤーを生成する

```bash
python build_v6.py base.png eyes_closed.png mouth_small.png mouth_open.png
```

`viewer/layers/` に `character.png` と各パッチ、`meta.json` が出力されます。

- 目と口の位置は自動検出を試みます（右半分のピンク系の虹彩／顔下部の暗い横線）。
  検出位置はコンソールに表示されます。ずれる場合は `--eye X,Y` / `--mouth X,Y`
  でピクセル座標を直接指定してください
- 白いシャツなどが背景と一緒に消えてしまう場合は
  `--keep-region X0,Y0,X1,Y1` で保護する矩形を指定してください（複数可）

## 3a. ブラウザで表示する

```bash
python viewer/server.py
# ブラウザで http://127.0.0.1:8765/ を開く（音声は1回クリックで有効化）
```

## 3b. デスクトップペットとして表示する

```bash
cd pet
npm install
npm start
```

透明・枠なし・常に最前面のウィンドウが画面右下に出ます。

- ドラッグで移動、マウスホイールで拡大縮小
- ダブルクリックまたは Ctrl+Alt+T でクリック透過の切替
- Ctrl+Alt+S で表示／非表示
- トレイメニューからサイズ変更・終了
- トレイアイコンは `pet/tray.png` に自分の画像を置いてください（無くても起動します）

## 4. 喋らせる・動かす（制御API）

ペット版・ブラウザ版とも、同じ制御API（`POST http://127.0.0.1:8765/state`）を持ちます。
VOICEVOXエンジン（`127.0.0.1:50021`）が起動していれば、`speak` で音声合成して再生します。

```bash
# 喋らせる（speaker はVOICEVOXの話者ID。既定は 4）
curl -X POST localhost:8765/state -H 'Content-Type: application/json' \
  -d '{"speak":"こんにちは","speaker":4}'

# 字幕だけ出す（ブラウザ版のみ表示）
curl -X POST localhost:8765/state -d '{"caption":"こんにちは","captionSec":4}'

# うなずく / 傾ける / 口を開ける
curl -X POST localhost:8765/state -d '{"bounce":1}'
curl -X POST localhost:8765/state -d '{"tilt":2,"mouthOpen":0.8}'
```

`examples/speak.sh` に簡単な例があります。

### VOICEVOXの利用について

VOICEVOXおよび各音声ライブラリには、それぞれの利用規約があります。
生成した音声を公開・配布する場合は、**使用したキャラクター名のクレジット表記**
（例:「VOICEVOX:四国めたん」）など、規約の条件を必ず確認してください。
話者IDとキャラクターの対応はVOICEVOX側で確認できます。

## 注意

- 制御APIは `127.0.0.1` のみにバインドします。外部公開しないでください
- Electronのインストールで `postinstall` がブロックされる環境では、
  Electronのバイナリを手動で配置する必要がある場合があります

## ライセンス

MIT License（[LICENSE](LICENSE)）
