# long_horizon 互換性修正

## 対象

GPT-6-lunaのlong_horizon自由評価50件（SR84%、GC87%）について、[失敗分析](gpt6_luna_long_horizon_failure_analysis.md)で発見した5件16行動の応答差と、探索・家具・照明の観測差を修正した。試行番号は0始まり。

## 実装

- **切断・探索（10、49、41）** — 切断対象は閉容器の制約と現在位置からの距離で選択する。元個体の探索用ID・位置と切断片の由来を保持し、公式の別名解決に合わせて同じ元個体の切断片へ探索を切り替える。公式のレタス切断片数8に揃えた。FloorPlan1の作業台とレタス4個の位置・形状を測定値に合わせ、個体間隔を約0.230〜0.422mから0.288〜0.864mに拡張した。測定した接近方向も反映し、試行10・49の第6行動はともに4番目、第11・10行動はそれぞれ3番目のレタスを切断する。
- **不可視探索（0、31）** — 閉容器内で物体を発見できなくても、収納家具付近の観測へ移動する。FloorPlan11・13では失敗後の接近距離を補正し、扉と周辺家具が写るようにした。
- **収納家具の開閉（31、37）** — 追加公式プローブにより、Drawer_3はCabinet_2開扉時、Drawer_4はFridge開扉時に拒否されることを確認した。両引き出しは単独の探索・開扉では、空手でもナイフ保持中でも開く。FloorPlan2では冷蔵庫から未切断レタスを取得した直後の閉扉は失敗するが、冷蔵庫を再探索してから閉扉すると成功する。条件付きの開閉可否として実装し、拒否時は開閉状態を維持する。
- **家具と視認性（31、41）** — FloorPlan13の電子レンジをコンロ上の壁付け位置に移し、庫内収納物を補正して、既存のNVIDIA SimReadyアセットの庫内照明を追加した。冷蔵庫は前面と内部の照明を調整し、暗い観測となった軌跡では接近距離を調整した。FloorPlan21のSideTableは黒いNVIDIA SimReady Central `storage_shelf_basic_a01` に置き換え、3個のDiningTableは既存のGrab3D固形天板のアセットを使用して個別の測定寸法・支持高さに合わせた。支持面の変更に伴い収納物の位置を補正した。アセットの出典は[アセット記録](../isaac_sim/props/reference_inventory/README.md)に記載。

## 検証

| 項目 | 結果 |
|---|---|
| 失敗8件の生成行動列 | 公式の応答・初期/途中GC・最終採点・行動数・終了理由が全件一致。16行動の応答差を解消 |
| 追加公式プローブ | 7組48行動の応答・途中GCが一致 |
| 公式固定300試行 | 全件従来の公式照合結果と一致、SR99.67%、GC99.83% |
| ユニットテスト | 74件成功 |
| 生成済みlong_horizon 50件 | SR84%、GC87%を維持 |
| 既評価カテゴリの生成行動列 | base SR84%、GC87%、common_sense SR86%、GC88.67%、complex_instruction SR80%、GC84.67%を維持 |
| 初期収納物の支持・重なり監査 | 修正対象3軌跡で問題37→28件、新規の問題0件 |
| GPU 2、Isaac Sim 5.1.0、500×500 RGB | 失敗8件の生成・固定行動列の計16件を実機再生し、後続の開閉条件・家具修正後にも31・37・41を再生した。全件で公式応答・採点一致 |
| 暗い観測の再生 | 5試行16枚の平均グレー値9.11〜19.91/255が21.77〜55.56/255に改善 |

成功試行7の第7行動（切断後のBread探索）は修正前に成功していたが、追加の公式500×500プローブで公式も探索に失敗することを確認した。修正後の実機再生は公式プローブと一致し、生成行動列の最終SR/GCは1/1を維持した。

公式生成行動列の照合には元の失敗分析で取得した公式AI2-THORログを使用した。試行31の元の公式全行動再生は300×300、他は500×500である。開閉の追加プローブは500×500。今回の検証は生成済み行動列の再生であり、GPT-6-lunaの自由再評価は未実施。

## 証跡

- [生成行動列の比較](../results/long-horizon-compatibility-repair/generated-comparison.json)・[固定300件比較](../results/long-horizon-compatibility-repair/fixed-comparison.json)
- [追加公式プローブ](../results/long-horizon-compatibility-repair/additional-probe-comparison.json)・[公式メタデータとRGB](../results/long-horizon-compatibility-repair/reference-probes/)
- [Isaac Sim再生](../results/long-horizon-compatibility-repair/isaac-comparison.jsonl)・[追加再生](../results/long-horizon-compatibility-repair/isaac-final-comparison.jsonl)・[最終視点プローブ](../results/long-horizon-compatibility-repair/isaac-view-final-comparison.jsonl)・[壁付け電子レンジ最終再生](../results/long-horizon-compatibility-repair/isaac-mounted-microwave-comparison.jsonl)
- [支持・重なり監査](../results/long-horizon-compatibility-repair/layout-audit.json)・[RGB比較画像](../results/long-horizon-compatibility-repair/before-after-rgb.jpg)
