# visual_appearanceの残存配置・干渉修正

2026-12-19。前回の[互換性修正](visual_appearance_compatibility_repair.md)で残った15軌跡、13フロアプランの初期配置を再点検した。軌跡別の変更は `isaac_sim/reference_interaction_refinements.json` に記録した。

## 修正内容

- 公式AI2-THORの個体別収納先を照合し、FloorPlan24・28の食材、食器、調理器具を適切な支持面へ移した。公式に存在しない余分なLadle計4個を除去した。
- 収納物を支持面の実寸法に合わせて再配置し、水平間隔・支持高さ・姿勢を調整した。収納容器を移す場合は中の物体も追従させた。
- 冷蔵庫と食卓、上段戸棚とカウンター、ソファとテレビ台・サイドテーブル・ゴミ箱の干渉を解消した。FloorPlan204のフロアランプと棚の干渉も修正した。
- FloorPlan207の2卓の収納物を公式の組み合わせに修正し、ノートPCなどを載せる天板の奥行きを拡張した。FloorPlan28ではカウンターの奥行きを調整し、コンロとの干渉を解消した。FloorPlan402ではゴミ箱内部の支持高さを修正し、SprayBottleを底面に置いた。
- 既存アセットを利用し、収納先・寸法・位置を軌跡別に調整した。変更候補の採用時には対象軌跡に対応する固定・保存済み生成行動列62件との互換性を確認した。

## 初期配置監査

従来の監査条件（水平はみ出し1cm超、支持面との差5cm超、同一収納先の物体プロキシの交差、家具プロキシの3軸の交差2.5cm超）で比較した。各問題種別の件数は重複を含む。

| 項目 | 修正前 | 修正後 |
|---|---:|---:|
| 問題候補の物体数 | 141 | 5 |
| 収納物のプロキシ重なり | 106 | 0 |
| 支持高さの差 | 27 | 4 |
| 水平はみ出し | 16 | 5 |
| 家具同士の干渉候補ペア | 17 | 0 |

棚・ベッド・コーヒーテーブルを加えた家具監査でも18→0ペア。新規の問題候補は0件。

残った5候補はFloorPlan402・405の掛けタオル4個（掛け具より下方に約30.5cm垂れる）とFloorPlan18のコンロ上のPan1個（支持面との高さの差は約0m）である。RGB画像で掛け具への支持とコンロ上の調理器具の支持を確認した。矩形プロキシを用いる監査のため、これらの候補は記録に残した。

## 互換性検証

- 公式固定300試行の応答・採点・終了理由が全件一致（SR99.67%、GC99.83%）。
- 保存済み生成行動列は全6カテゴリで修正前のSR・GCを維持。visual_appearanceは64%/74.33%、baseは84%/87%、common_senseは86%/88.67%、complex_instructionは80%/84.67%、long_horizonは84%/87%、spatialは76%/77.67%。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象15軌跡の生成・固定行動列30件を再生した。全件の応答・途中GC・終了理由が公式再生ログと一致した。追加探索10件で配置を画像確認した。
- ユニットテスト81件成功。GPT-6-lunaの自由再評価は未実施。

## 証跡

- [修正前後の配置監査](../results/residual-placement-repair/layout-audit.json)
- [固定300試行の比較](../results/residual-placement-repair/fixed-comparison.json)
- [visual_appearance生成50試行の比較](../results/residual-placement-repair/generated-comparison.json)
- [Isaac Sim再生ログ](../results/residual-placement-repair/isaac-comparison.jsonl)
- [残存候補のRGB確認](../results/residual-placement-repair/remaining-supports.jpg)
- [RGB観測](../results/residual-placement-repair/rgb/)
- [改善した配置のRGB一覧](../results/residual-placement-repair/repaired-layouts.jpg)
