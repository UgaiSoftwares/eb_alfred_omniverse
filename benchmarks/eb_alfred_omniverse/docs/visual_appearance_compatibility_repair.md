# visual_appearance互換性修正

2026-12-19。GPT-6-lunaのvisual_appearance全50件で確認した互換性差を修正した。比較元は[失敗分析](gpt6_luna_visual_appearance_failure_analysis.md)と各試行の公式AI2-THOR再生ログ（17件500×500、38のみ300×300、seed 0）。

## 行動処理・配置

| 試行 | フロア | 修正 |
|---|---|---|
| 25 | 28 | KnifeのDrawer・DiningTableへの初期収納先、PanのCounterTopとSideTableへの配置拒否、切断後のTomatoの元個体への接近を修正。 |
| 29 | 16 | Plateを閉じた上段Cabinet内に復元。Bowlも公式の収納先であるMicrowaveに移した。 |
| 31 | 24 | CounterTop_2と上段Cabinetに対するPan配置拒否を反映。 |
| 35 | 405 | 複数Faucetの洗浄先の関連付け、浴槽側Faucet選択と通水後の失敗応答を再現。 |
| 41 | 21 | Knife収納先、Potato切断片数6と切断後の元個体への接近、3食卓の支持高さと収納先、電子レンジの位置を修正。 |
| 18 | 204 | 食卓の大きさと配置領域、Vase探索時の接近方向を補正。第10・18行動の取得個体を公式と一致させた。 |

FloorPlan204の第9行動後、食卓上3個のVaseの水平個体間隔を約0.13–0.27mから0.41–0.63mに改善した（公式0.47–0.78m）。全5回のVase取得個体を公式に対応させた。

## 観測の改善

既存アセットに対して個体別の色・材質・テクスチャを指定できるようにした。参照モデルの再利用時にも色と材質を識別し、別軌跡の同名物体に前の状態を残さない。USDの論理位置が正しくてもRTXで直前の形状・姿勢が残る現象を3→11の連続再生で確認したため、交換する外観参照に一意のUSD子パスを与え、再描画時に蓄積画像をリセットする。最終の連続再生で青灰色の角形Bowlが正しい食卓上に表示されることを確認した。

- 28、18、16、21の黒・白の食卓やSideTableは、Kenney CC0の矩形・円形の連続天板を使い分けた。21の追加食卓2個の天板高さは0.10→0.80mに補正し、公式に対応するトースター・ナイフ・電子レンジなどを支持面へ移した。
- 303、204では黄色・青色の扁平なVaseを既存Ginger Jarで再現し、白・暗色のVaseは既存Grab3Dモデルを活用した。204のDeskは黒色、309のDeskは白色の既存モデルに変更した。
- 207のFloorLampを緑色シェードのKenneyモデルに替え、探索方向を補正した。212のPillowを赤色に戻し、WateringCanを木製棚の下段へ配置した。
- 214の対象Shelfを上下2枚の茶色の支持面として配置し、公式の上段高さ1.45mに合わせた。棚上の3物体も移動し、照明を追加した。402のゴミ箱から公式にないトイレットペーパーと石鹸を除去して緑色のSprayBottleの識別性を改善した。
- 24、21のPotは公開されている角形Roasting PanとGrill Panを採用し、元モデルのラックとリブを除去して公式に近い空の金属容器とした。28の角形Bowlは同じ公開Grill Panの本体を利用し、取っ手とリブを除去して青灰色の陶器仕上げに変更した。18のKnifeは元のSimReadyテクスチャの柄部分を黄色に変更し、刃の色を保持した。303、204、212の初期開扉済みBoxには既存Kenneyの開閉別モデルを適用した。

使用モデルとライセンスは[家具アセット](../isaac_sim/props/reference_inventory/AppearanceFurniture/README.md)・[調理器具と花瓶アセット](../isaac_sim/props/reference_inventory/AppearanceCookware/README.md)に記録した。

## 検証

- 失敗18件の生成行動列で、公式との応答・途中GC・終了行動数・終了理由が全件一致。24行動の成否差を解消した。試行25のGCは公式に一致する0.25となった。
- 生成済み全50件の再生でSR 64%（32/50）、GC 74.33%。修正前はSR 64%、GC 74.83%で、試行25のGC差を訂正した。
- 公式固定行動列300件は初期・途中GC、応答、採点、終了理由が全件一致（SR99.67%、GC99.83%）。
- 他5カテゴリの保存済み生成行動列の再生で、従来の修正後SR・GCを維持した。base 84%/87%、common_sense 86%/88.67%、complex_instruction 80%/84.67%、long_horizon 84%/87%、spatial 76%/77.67%。公式照合済み応答に新規差なし。
- 対象15軌跡の初期収納物・家具配置監査は問題156→141件、新規の支持・兄弟物体干渉および家具衝突0件。visual_appearance全50件で室外カメラ0件。
- ユニットテスト81件成功。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で失敗18件の生成・固定行動列計36件を再生し、全件が期待応答・途中GC・終了理由と一致した。最終調整後に追加30行動列を再生し、同じ比較項目の全一致を確認した。

GPT-6-lunaの自由再評価は未実施。修正された環境に対する保存済み行動列の再生結果である。

## 証跡

- [生成行動列全50件の比較](../results/visual-appearance-compatibility-repair/generated-comparison.json)
- [固定300件の比較](../results/visual-appearance-compatibility-repair/fixed-comparison.json)
- [Isaac Sim再生ログ](../results/visual-appearance-compatibility-repair/isaac-comparison.jsonl)
- [最終調整後の再生](../results/visual-appearance-compatibility-repair/isaac-final-adjustments.jsonl)・[角形ボウルとじょうろの再確認](../results/visual-appearance-compatibility-repair/isaac-final-views-unique.jsonl)
- [配置監査](../results/visual-appearance-compatibility-repair/layout-audit.json)
- [RGB観測](../results/visual-appearance-compatibility-repair/rgb/)

- [修正前後のRGB比較（1）](../results/visual-appearance-compatibility-repair/before-after-1.jpg)・[修正前後のRGB比較（2）](../results/visual-appearance-compatibility-repair/before-after-2.jpg)
