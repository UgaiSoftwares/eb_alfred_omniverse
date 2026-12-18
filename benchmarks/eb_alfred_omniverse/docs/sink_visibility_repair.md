# FloorPlan405のシンク探索互換性修正（2026-12-18）

## 原因

base[36]（`trial_T20190907_080903_889497`、repeat 2）の6行動目 `find a Sink` に残っていた差を調査した。公式AI2-THORではシンク本体の `Sink|-03.02|+00.87|+00.21` と流しの内側の `Sink|-03.02|+00.87|+00.21|SinkBasin` が別の物体IDを持つ。公式の一般名探索は、両候補の現在の可視性、エージェントからの距離により探索対象を選ぶ。

移植版は一般名 `Sink` を常に `SinkBasin` に対応付けていた。また、閉じた収納内のClothを探索して失敗すると、公式では最大20箇所の到達可能位置を試した後に位置が変わるが、移植版は従来のカメラ位置を保持していた。

公式300×300および500×500で探索候補を直接観測した。シンク本体を選んだ探索では、両解像度とも20位置×5俯角の100視点すべてで、画像内検出が存在し物体の `visible` が偽となった。内側のSinkBasinを選んだ場合は探索成功を確認した。Cabinetを開閉した状態だけで成功・失敗を決められない。

| 公式の探索直前の状態 | Sink本体までの距離 | SinkBasinまでの距離 | 選択と結果 |
| --- | ---: | ---: | --- |
| モデルの失敗行動列（Cloth探索失敗後） | 1.673205m | 1.678213m | Sink本体、失敗 |
| 固定行動列（Clothを浴槽から取得後） | 1.610781m | 1.607839m | SinkBasin、成功 |
| 固定行動列（Faucet作動後） | 0.519244m | 0.518698m | SinkBasin、成功 |

## 実装

`tasks/reference_navigation.py` に、公式初期スナップショットの到達可能位置、物体座標、初期位置・向き・俯角を持つ参照ナビゲーション幾何の計算を追加した。現在の参照身体位置から、60度の視野と距離による可視性評価、および候補個体の距離による順位を計算する。探索成功時は最寄りの位置、閉じた収納などで探索失敗時は最大20番目の候補位置と最後の俯角を参照位置として保持する。

対象軌跡の公式座標・38箇所の到達可能位置、シンク本体の観測済み不可視属性および本体・内側の候補対応は `isaac_sim/reference_interaction_refinements.json` の `navigation` に保存した。既存USDのシンクは共有メッシュを利用し、モデルの生成行動列や正解タスクを参照する判定は追加していない。参照幾何による選択を適用するのは今回検証した軌跡である。物理シミュレータ内の全視線の厳密なレイキャストや全フロアの到達可能位置の完全再現には追加検証を要する。

## 検証

- 既存の試行36の生成15行動列（公式300×300）をStubBackendで再生し、全15行動の成否、応答メッセージ、GCが公式と一致した。6行動目は公式と同じ `Cannot move to a visible view of Sink`。
- 公式300×300・500×500の探索・開閉プローブと、正常行動・失敗行動の短いプローブ4組、計27行動について、成否と応答メッセージが一致した。
- 公式固定300試行の初期GC、全ステップの応答・途中GC、最終SR/GC、終了理由が従来の公式照合済み結果とすべて一致（SR 99.67%、GC 99.83%）。ユニットテスト62件成功。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象の生成15行動列と公式固定11行動列を再生した。両方とも公式との全行動成否・応答メッセージ・途中GCが一致した。生成行動列はSR=0、GC=1/3、固定行動列はSR=1、GC=1である。

## 記録

- [試行36の全行動照合](../results/sink-visibility-repair/base-36-comparison.json)
- [公式500×500の視点別可視判定](../results/sink-visibility-repair/source-500/source-views.jsonl)
- [公式失敗行動列のシンク探索前のメタデータ](../results/sink-visibility-repair/source-prefix/before-sink.json)
- [公式固定行動列のシンク探索前のメタデータ](../results/sink-visibility-repair/source-fixed-poses/before-sink-0.json)
- [公式プローブの照合](../results/sink-visibility-repair/probe-comparison.json)
- [固定300試行の照合](../results/sink-visibility-repair/fixed-comparison.json)
- [GPU実行結果](../results/sink-visibility-repair/isaac-comparison.jsonl)
- [GPU RGB](../results/sink-visibility-repair/rgb/)
