# base成功試行で判明した互換性差の修正

2026-12-19。[base成功試行の分析](gpt6_luna_base_success_analysis.md)で確認した過大な成功判定5件と、探索・取得個体・落下位置・観測の差を修正した。

## 行動処理と個体対応

| 試行 / FloorPlan | 修正内容 | 公式と修正後のGC |
|---|---|---:|
| 15・19 | 切断片への洗浄・加熱・冷却状態の継承を解除 | 50% |
| 22・27 | Apple/Tomatoの公式別名と収納先、閉じたMicrowave内のApple探索失敗後の食卓視点、再探索時の切断片取得を補正 | 75% |
| 30・302 | Book探索時の接近方向を補正してBook_3を取得。SideTable付近で手放した本のBedへの着地を再現 | 50% |
| 35・324 | Drawer内の携帯への失敗探索時にDresser上の別携帯の遮蔽を反映し、携帯をドレッサー奥側へ移動 | 0% |
| 47・224 | 一般名Drawerを公式に対応する独立収納家具へ変更し、新聞の配置拒否を反映。Drawer_2の成功行動は維持 | 0% |

切断時の処理フラグを新しい切断片から解除した。公式AI2-THORは処理済み個体IDに基づいて採点し、切断後の別IDを洗浄・加熱・冷却済みとして扱わない。この変更は共通の状態遷移に適用した。

FloorPlan27では一般名AppleをMicrowave内の個体へ、Apple_2・Apple_3をFridge内、Apple_4をDiningTable上の個体へ対応させた。探索失敗時に到達した公式の視点を食卓側へ補正した。食卓上のTomatoを正しい支持面に移し、洗った切断片と食卓上の未洗浄片の再取得差を再現した。FloorPlan302・324・224では、視点・収納先・配置適合性を軌跡別に補正した。224の公式ログは対象引き出しへの配置を拒否するが、旧AI2-THORメタデータでは引き出しの内寸を取得できないため、当該個体のNewspaper配置拒否を記録した。

- 20（207）は上段Shelfへの探索失敗応答と、それに続く配置成功を再現した。
- 2（408）は戸棚底面の実寸に合わせて2個のToiletPaperを並べ、探索方向を補正した。9行動目は公式と同じToiletPaper_3に対応する個体を取得した。
- 5（7）はシンク本体と盆の取得候補順位を補正し、10行動目は公式と同じButterKnifeを取得した。
- 36（405）は従来の修正結果を維持した。

## 観測・配置

既存のアセットを使用した。412の洗面台にあるFloorLampカテゴリの外観を既存の水栓モデルに変更し、石鹸の色と支持位置を修正した。326は木製の区画棚と木目のサイドテーブルに変更し、棚の実測支持高さ1.3864mへWatchを配置、照明を補った。SideTable探索時の平均グレー値27.3→69.8、Watch探索時39.9→89.5/255。Bowlも公式に近い灰色に変更した。4・19では既存のレタスモデルの寸法を細長い形状に調整し、4の木目天板を既存モデルで再現した。224の独立DrawerUnitは暗色に変更した。残る家具配置・アセット形状には近似がある。

変更した11軌跡の初期配置監査で新規の物体間重なり・はみ出し・支持面差は0件。全固定試行の配置操作482回の公式成否一致、水平はみ出し・収納物の重なり・収納内高さ超過・支持面の隙間は全項目0件を維持した。

## 検証結果

| 保存済み生成行動列（各50件） | 修正前SR / GC | 修正後SR / GC |
|---|---|---|
| base | 84% / 87% | 74% / 80.5% |
| common_sense | 86% / 88.67% | 84% / 86.67% |
| complex_instruction | 80% / 84.67% | 74% / 79.67% |
| long_horizon | 84% / 87% | 80% / 85% |
| spatial | 76% / 77.67% | 76% / 77.67% |
| visual_appearance | 64% / 74.33% | 64% / 74.33% |

base全50件の公式応答・途中GC・終了理由が全件一致した。保存済み生成行動列300件中、応答・途中採点・終了理由が変わった14件すべてを公式ログと照合し、全件一致した。common_sense[19]、complex_instruction[22]、long_horizon[17,33]は追加公式再生500×500で確認し、同一タスク・反復番号・行動列の公式ログも利用した。公式照合済みの生成150件は全件一致している。

公式固定300試行も全件一致（SR99.67%、GC99.83%）。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象17試行、外観最終調整後の2試行を含む計19回を再生し、全件でStubBackendの応答・途中GC・終了理由と一致した。ユニットテスト84件成功。GPT-6-lunaの自由再評価は未実施。

## 証跡

- [base全50件の公式照合](../results/base-success-compatibility-repair/base-generated-comparison.json)
- [固定300件の公式照合](../results/base-success-compatibility-repair/fixed-comparison.json)
- [配置操作監査](../results/base-success-compatibility-repair/placement-audit.json)
- [変更軌跡の初期配置監査](../results/base-success-compatibility-repair/layout-audit.json)
- [Isaac Sim再生ログ](../results/base-success-compatibility-repair/isaac-comparison.jsonl)
- [観測の修正前後RGB](../results/base-success-compatibility-repair/visual-comparison.jpg)
