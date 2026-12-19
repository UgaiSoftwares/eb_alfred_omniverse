# complex_instructionの環境互換性・観測修正（2026-12-19）

[失敗分析](gpt6_luna_complex_instruction_failure_analysis.md)で発見した公式AI2-THORとの応答、物体状態、描画の差を修正した。対象はcomplex_instructionの失敗10件と、同評価の暗い観測を含む成功試行である。

## 行動と物体状態

| 試行・フロア | 修正と確認結果 |
| --- | --- |
| 4・FloorPlan422 | 公式と同様に閉じたToilet上のSoapBottleの取得優先度を下げる。汎用取得ではGarbageCan内の不可視個体を選択し、公式の取得・手持ちなしの配置失敗に一致した |
| 7・FloorPlan4 | 存在しないCoffeeTableの応答表記を公式に揃え、全7回のSpatula取得が公式と同じ個体になった。余分なDiningTableを統合し、CoffeeMachineも公式の食卓上に配置した |
| 9・FloorPlan304 | CD間隔を約0.247mから0.525mへ拡大し、接近方向・距離を調整した。最初の取得はCD_2、後続はCD_3となり、可視性と引き出しの開閉応答を含め公式と一致した |
| 19・FloorPlan401 | 公式の収納可能種別に合わせてTowelHolderへのSoapBarの配置を拒否する。失敗応答と石鹸を保持する状態が一致した |
| 32・FloorPlan326 | 公式に近い2.26mの長い机状DiningTableを使い、Bowl間隔を約0.197mから1.137mへ拡大した。余分なDeskを除去し、Watch_2〜4の別名を公式の親容器に対応させた。繰り返しBowl_2とその中のWatchを取得でき、途中GCも一致した |
| 34・FloorPlan24 | 開いたFridgeを向いた状態の放下が内部の棚に着地するよう補正した。25行動目でPanの親はNoneからFridgeになり、高さ0.039mから1.214mへ改善した。公式の収納先はFridge、高さ1.181mである。Appleの親はPanのまま保持する |
| 36・FloorPlan405 | 既存のシンク可視性修正を回帰検証した。今回も8行動目のSink探索失敗を公式どおり再現した |

汎用取得と番号付き探索を別の行動として維持し、物体間隔と探索姿勢から公式と同じ個体を選択するよう調整した。冷蔵庫への明示的な配置拒否も維持する。放下の修正は、開いている冷蔵庫を正面から観測する場合に収納先の支持面を選ぶ処理である。

## RGBと既存アセット

- 到達位置の検証を室内でも適用し、家具の衝突プロキシ内にカメラが入る場合は代替位置を選ぶ。complex_instruction全575観測の幾何監査で、家具プロキシ内のカメラが4件から0件に減少した。室外観測は0件。FloorPlan4では拡張した食卓を間仕切りの先に配置し、初期画像とSpatula探索時にテーブルを観測できるようにした。
- FloorPlan304では既存の木製机とCDメッシュを使用した。CDの元の虹色テクスチャを明示的に参照し、光沢を調整した。机上と取得時にCDが識別できることを確認した。
- FloorPlan401では3DAssets.devのCC0ワイヤー式ワゴンを使用した。付属の箱のメッシュを省き、上段のワイヤーデッキを収納面とする。4個のShelfは既存の板状メッシュを独立した壁棚として同じ位置に縦配置し、Cartと区別しやすくした。[アセットと加工記録](../isaac_sim/props/reference_inventory/WireShelving/README.md)
- FloorPlan311ではGrab3Dの既存テレビ・テレビ台メッシュから重複する家具と装飾を取り除き、テレビ画面を室内側へ向けた。テレビが台の上に支持され、Dresserがテレビ台と分かる視点へ変更した。
- FloorPlan326では既存の長机と空のボウルメッシュを採用した。棚と机の重複を調整し、腕時計と収容先を観測できるよう照明を補った。
- FloorPlan23の2軌跡ではNVIDIA SimReady Centralの `fixture_island_a01` を使用した。作業台状のDiningTableの長さ・高さ・位置を拡張し、周囲の椅子と物体を合わせて配置した。外部パックがない場合は既存の収納付きカウンターを代替描画する。
- FloorPlan202では既存Grab3Dのキーホルダーを使用し、ソファ上のPCやクッションから離れた座面を配置先にした。元の行動列では公式・移植版とも同じ鍵を2回拾うが、鍵が置かれたことを画像で確認できる。
- 冷蔵庫に扉の開閉状態と連動する内灯を追加した。FloorPlan19の冷蔵庫周辺は補助照明と探索距離も調整した。

NVIDIAの島型家具は既存の取得スクリプトで固定リビジョンから入手できる。出典とライセンスは[SimReady Central](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844)および取得したライセンスファイルに記録した。元のGrab3DモデルはCC0で、加工したコンポーネントは[アセット記録](../isaac_sim/props/reference_inventory/README.md)にまとめた。

## 検証

- 失敗10件の生成済み行動列の初期・途中・最終GC、成否、応答、行動数、終了理由が全件公式と一致した。前回の9行動の比較差を解消した。試行34の終了前の収納状態、試行7・9・32の取得個体も別途照合した。
- complex_instruction全50件の生成済み行動列を再生し、SR=80.00%（40/50）、GC=84.67%を維持した。
- 公式固定300件の初期GC・行動成否・応答・途中GC・終了理由は全件従来の照合結果と一致した（SR=99.67%、GC=99.83%）。
- 以前のcommon_sense生成50件のSR86.00%、GC88.67%と、base生成50件の修正済みSR84.00%、GC87.00%を維持した。common_sense失敗7件の既存公式応答照合も全件一致した。
- ユニットテスト71件成功。CD、Bowl、TowelHolder、冷蔵庫放下、衝突するカメラの回帰を追加した。
- 変更対象の初期収納物の幾何監査で、新規の水平支持範囲外、支持高さ差、兄弟物体の重なりは検出されなかった。以前から存在する代理形状による収納誤差は監査ログに残っている。

GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0で失敗10件の生成・固定行動列（計20件）と暗い観測のあった成功2件を再生した。22件全てで期待した成否・応答・途中GCに一致した。修正前の暗い8観測は全て平均グレー値20/255以上になった。

| 試行 | 行動 | 修正前の平均グレー値 | 修正後 |
| ---: | --- | ---: | ---: |
| 7 | Spatula探索・取得 | 0.00 / 0.00 | 125.93 / 127.48 |
| 12 | SoapBar探索・取得 | 4.34 / 4.59 | 58.40 / 60.19 |
| 28 | Fridge開扉 | 9.31 | 59.81 |
| 32 | Watch探索・取得、Desk探索 | 6.34 / 6.36 / 4.38 | 40.33 / 42.44 / 109.29 |

試行32のDesk探索は、修正後は公式と同様に存在しない物体として失敗するため、前の視点が保持される。

## 記録

- [生成行動列50件の照合](../results/complex-instruction-compatibility-repair/generated-comparison.json)
- [固定300件の照合](../results/complex-instruction-compatibility-repair/fixed-comparison.json)
- [取得個体・収納状態の追跡](../results/complex-instruction-compatibility-repair/object-state-comparison.json)
- [カメラ衝突監査](../results/complex-instruction-compatibility-repair/camera-collision-audit.json)・[配置監査](../results/complex-instruction-compatibility-repair/layout-audit.json)
- [過去のcommon_sense再生](../results/complex-instruction-compatibility-repair/previous-common-sense-comparison.json)・[過去のbase再生](../results/complex-instruction-compatibility-repair/previous-base-comparison.json)
- [最終GPU照合20件](../results/complex-instruction-compatibility-repair/isaac-final-comparison.jsonl)・[暗い観測の成功2件](../results/complex-instruction-compatibility-repair/isaac-dark-observation-recheck.jsonl)
- [アセット参照先の確認](../results/complex-instruction-compatibility-repair/visual-asset-sources.json)
- [修正後RGB](../results/complex-instruction-compatibility-repair/rgb/)

GPT-6-lunaの自由評価の再実行は未実施である。
