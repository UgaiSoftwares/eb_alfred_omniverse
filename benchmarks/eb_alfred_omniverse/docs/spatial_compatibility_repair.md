# spatial互換性修正

2026-12-19。対象はGPT-6-lunaのspatial全50件で確認した移植環境の差。比較元は[失敗分析](gpt6_luna_spatial_failure_analysis.md)および各試行の公式AI2-THOR再生ログ（500×500 RGB、seed 0）。

## 修正内容

| 試行 | フロア | 修正 |
|---|---|---|
| 23–25, 31 | 423 | 便座蓋によるToiletPaperの取得優先度、存在しないCabinetの除去、洗面台と蛇口の個体・別名・接近方向を公式に合わせた。 |
| 38 | 410 | SoapBar_2の接近方向を変更し、洗浄前後ともゴミ箱由来の同一石鹸を取得できるようにした。 |
| 39 | 214 | Boxの初期開閉状態を修正。Kenney Furniture KitのCC0段ボール箱を採用し、開閉に連動する2種類の外観を表示する。リモコンの接近距離と照明も改善した。 |
| 42 | 216 | FloorLampの初期点灯状態、DeskLampとSideTableの位置および支持物、ソファ上のLaptop等を調整した。 |
| 46 | 224 | 既存Laptopモデル2個とソファ座面の支持高さを調整。SideTable_2・3の新聞配置拒否、ソファ座面への未収納放下を再現した。 |
| 47, 48 | 16 | 上段Cabinetの別名・位置、Spoonの別名、Plateの収納拒否、Plate保持中の視点に応じた閉扉条件を修正した。PlateとLadleの配置も分離した。 |
| 45 | 311 | 公式にないDeskを除去し、既存Grab3Dテレビの画面とテレビ台を独立モデルとして使用した。 |
| 4 | 309 | PenとPencilの間隔を公式の約0.71 mに近づけた。 |

箱のアセット出典とライセンスは[CardboardBox README](../isaac_sim/props/reference_inventory/CardboardBox/README.md)に記録した。ソファ座面は実際のUSDメッシュに対するレイ交差で測定した（FloorPlan224で約0.53–0.54 m）。既存の家具・物体アセットを再利用した。

## 検証結果

- 公式失敗11件の生成行動列を再生し、29行動の応答差と途中採点差を全て解消。最終SR・GC・行動数・終了理由が全件一致した。試行38はSR 0から1、GC 2/3から1になった。
- 以前移植版で成功していた試行24・25も公式500×500で追加再生し、双方ともSR・GC=0となることを確認した。修正後の移植版も各10行動の応答・GC・終了理由が一致した。
- 公式固定行動列300件は、初期/途中GC、成否、応答、終了理由が全件一致（SR99.67%、GC99.83%）。
- 生成済みの全50件を同一行動で再生した結果はSR76.00%（38/50）、GC77.67%。修正前はSR78.00%、GC82.67%。公式と異なる成功2件と失敗1件の採点を訂正した結果である。
- 他カテゴリの生成済み行動列200件の再生では、従来の修正後のSR・GCを維持した。base 84%/87%、common_sense 86%/88.67%、complex_instruction 80%/84.67%、long_horizon 84%/87%。公式照合済み応答に新たな差なし。
- 初期収納物・家具配置の監査では対象10軌跡の問題数67→64件、新規問題0件。spatial全50件で室外カメラ0件。
- ユニットテスト77件成功。Isaac Sim 5.1.0、GPU 2、500×500 RGBで失敗11件の生成・固定行動列22件と追加2件を再生し、全24件が期待応答・途中GCと一致した。試行39の暗い観測は平均グレー値17.80/255から28.54/255に改善した。

GPT-6-lunaの自由再評価は未実施。固定行動列と保存済みモデル行動列の再生による互換性検証である。

## 検証ログ

- [全50件の生成行動列比較](../results/spatial-compatibility-repair/generated-comparison.json)
- [固定300件の比較](../results/spatial-compatibility-repair/fixed-comparison.json)
- [Isaac Sim再生ログ](../results/spatial-compatibility-repair/isaac-comparison.jsonl)
- [追加公式プローブ](../results/spatial-compatibility-repair/reference-probes/)
- [配置監査](../results/spatial-compatibility-repair/layout-audit.json)
- [RGB観測](../results/spatial-compatibility-repair/rgb/)
- [修正前後のRGB比較](../results/spatial-compatibility-repair/before-after.jpg)
- [FloorPlan216の最終調整後再生](../results/spatial-compatibility-repair/isaac-final-adjustments.jsonl)
