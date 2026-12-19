# 固定300試行の残存水平はみ出し修正

2026-12-19。[直前の配置監査](../results/remaining-placement-overlaps/placement-audit.json)で残った6配置操作（4軌跡、3フロアプラン）を修正した。

## 修正内容

既存のSimReady製ボウル・既存Grab3Dの皿・既存の角形ボウルを使用した。軌跡別の容器寸法、支持高さ、周囲の物体配置を `isaac_sim/reference_interaction_refinements.json` に記録した。

| フロア・運搬対象 | 容器 | 変更前の幅×奥行き（m） | 変更後（m） | はみ出し |
|---|---|---|---|---:|
| 17・Knife | Bowl | 0.16×0.16 | 0.25×0.25 | 2→0 |
| 16・Ladle | Plate | 0.19×0.19 | 0.31×0.31 | 2→0 |
| 28・Spatula | Bowl | 0.19×0.19 | 0.27×0.24 | 1→0 |
| 28・Knife | Bowl | 0.19×0.19 | 0.23×0.25 | 1→0 |

容器の寸法変更に合わせ、カウンター・食卓・サイドテーブル上の収納物を整理した。大皿は冷蔵庫との間隔を確保し、移動先の戸棚の内寸0.31×0.32mに収めた。描画時に皿が見えにくいことを確認したため、既存Grab3Dの白い皿へ交換した。収納先の戸棚には実測した棚面の高さ−0.39mと0mを設定し、底面に皿を置くように補正した。

描画アセットの寸法を実装と同じ方法で正規化し、容器メッシュの上面と調理器具メッシュの下面を重ねて支持高さを測定した。容器中心に対する支持面のオフセットを、17のBowlは−0.036m、16のPlateは0.0135m、28の2個のBowlは−0.0345mに設定した。既存アセットの実際の支持形状に合わせた補正である。

## 検証

| 公式配置監査 | 修正前 | 修正後 |
|---|---:|---:|
| 公式との成否一致 | 482/482 | 482/482 |
| 水平方向のはみ出し | 6 | 0 |
| 物体間の重なり | 0 | 0 |
| 収納内高さ超過 | 0 | 0 |
| 支持面の隙間 | 0 | 0 |

対象4軌跡の初期配置でも、同一収納先内の重なり候補ペア16→7件、水平はみ出し10→5件、5cm超の支持差9→9件、新規候補0件。

公式固定300試行の応答・途中GC・終了理由は全件一致（SR99.67%、GC99.83%）。6カテゴリの保存済み生成行動列300件の各試行のSR、GC、行動数、終了理由も維持した。ユニットテスト81件成功。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で6試行を再生し、公式応答・途中採点・終了理由に全件一致した。配置時の水平余裕は最小約2.15mm。追加の近接RGBで各容器の支持状態を確認した。GPT-6-lunaの自由再評価は未実施。

## 証跡

- [公式482配置操作の監査](../results/remaining-placement-overhangs/placement-audit.json)
- [対象軌跡の初期配置監査](../results/remaining-placement-overhangs/initial-layout-audit.json)
- [公式固定300試行の比較](../results/remaining-placement-overhangs/fixed-comparison.json)
- [Isaac Sim再生ログ](../results/remaining-placement-overhangs/isaac-comparison.jsonl)
- [USDメッシュの支持高さ測定](../results/remaining-placement-overhangs/mesh-contact-measurements.txt)
- [RGB観測](../results/remaining-placement-overhangs/rgb/)
- [修正後の4配置パターンの近接RGB](../results/remaining-placement-overhangs/repaired-supports.jpg)
