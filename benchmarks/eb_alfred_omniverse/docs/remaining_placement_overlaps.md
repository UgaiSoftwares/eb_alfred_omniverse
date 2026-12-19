# 固定300試行の残存配置干渉修正

2026-12-19。全固定試行の[以前の配置監査](../results/entrance-alignment/verified/placement-audit.json)で残っていた、運搬・収納操作後の物体プロキシの重なり14件を対象とした。直近の互換性修正を反映した監査では20件（8軌跡、7フロアプラン）を検出した。

## 修正内容

既存のUSDアセットを用い、`isaac_sim/reference_interaction_refinements.json` に支持面と初期物体の配置を軌跡別に記述した。公式の配置先に運搬対象を載せる領域を確保した。

| フロア | 対象物体 | 修正 | 配置干渉の件数 |
|---|---|---|---:|
| 16 | Lettuce | コーヒーメーカー横のカウンターを20cm延長 | 5→0 |
| 8 | Ladle | コーヒーメーカー手前のカウンターを10cm拡張し、Fork・Penを再配置 | 5→0 |
| 17 | Pan | コーヒーメーカー横の天板を20cm延長 | 4→0 |
| 8 | Pan | カウンターを10cm延長し、鉢植え・食材・ケトルの配置を調整 | 1→0 |
| 224 | Box | ドレッサー幅を10cm拡張し、携帯電話・カード・本などを再配置 | 1→0 |
| 14 | Pan | 2個のPanを載せる空間を確保し、調理器具を再配置 | 1→0 |
| 2 | Knife | コンロ脇のカトラリーを回転・移動して空間を確保 | 2→0 |
| 28 | Bowl | サイドテーブル上のパン・ナイフ・ボトルを再配置 | 1→0 |

対象軌跡の初期配置監査でも、新たな支持・はみ出し・重なり候補は発生していない。

## 検証

| 公式482配置操作の監査 | 修正前 | 修正後 |
|---|---:|---:|
| 公式との成否一致 | 482 | 482 |
| 収納物同士の重なり | 20 | 0 |
| 収納内高さ超過 | 0 | 0 |
| 支持面の隙間 | 0 | 0 |
| 横方向のはみ出し | 6 | 6 |

- 公式固定300試行の応答・途中GC・採点・終了理由が全件一致（SR99.67%、GC99.83%）。
- 6カテゴリの保存済み生成行動列300件で、直前の修正後の各試行のSR、GC、行動数、終了理由を維持した。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象20試行を再生した。公式との応答・途中GC・終了理由は全件一致し、対象の配置操作後の重なりは全件0件。RGB画像を保存した。
- ユニットテスト81件成功。GPT-6-lunaの自由再評価は未実施。

## 証跡

- [修正前の監査](../results/remaining-placement-overlaps/audit-before.json)
- [公式ログとの配置監査](../results/remaining-placement-overlaps/placement-audit.json)
- [固定300試行の比較](../results/remaining-placement-overlaps/fixed-comparison.json)
- [Isaac Sim再生ログ](../results/remaining-placement-overlaps/isaac-comparison.jsonl)
- [RGB観測](../results/remaining-placement-overlaps/rgb/)
- [修正後のRGB一覧](../results/remaining-placement-overlaps/repaired-placements.jpg)
