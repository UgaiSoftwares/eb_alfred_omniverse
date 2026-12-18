# common_senseの環境互換性・観測修正（2026-12-18）

[失敗分析](gpt6_luna_common_sense_failure_analysis.md)で特定した公式AI2-THORとの行動応答差、初期配置、描画上の差を修正した。

## 実施内容

| 試行・フロア | 修正 |
| --- | --- |
| 0・FloorPlan4 | 公式の初期収納先に合わせてBowlをFridgeとDiningTableへ配置。支持面の空き位置を選んだ。食卓付近の照明を補った |
| 1・FloorPlan15 | Bowlを公式の2番目のCounterTopに配置。CoffeeMachineも公式の1番目のCounterTopへ移し、支持面を拡張して兄弟物体との干渉を解消した |
| 22・FloorPlan311 | 公式初期画像にあるテレビと周辺家具を観測できる位置・向きに初期カメラを調整した |
| 28・FloorPlan24 | 4口のコンロを独立した支持面と容量1で表し、既存の4口レンジの上面メッシュを適用。調理器具を公式の各バーナーに対応付けた。占有されたバーナーの探索・追加配置を拒否し、冷蔵庫付近の照明と探索距離を改善した |
| 30・FloorPlan23 | 不透明なCupを既存の透明な脚付きグラスに変更し、内底に合わせて食器の配置基準を調整した |
| 45・FloorPlan428 | Sink本体から対応するSinkBasinに配置するよう修正。2個の本体と水槽、2個の蛇口の対応を復元し、両水槽で洗浄できるようにした。閉じた便座蓋のあるToilet上の物体の取得優先度を公式に合わせた。初期視点をシャワー扉側へ移した |
| 49・FloorPlan326 | 棚の収納部からの取得時の高さ方向の空きを判定。棚に置いた物体を再探索する場合に室内側からの接近位置を選択し、初期視点と棚付近の照明を改善した |
| 39を含む全フロア | 室外に出る探索位置を検出し、支持家具の接近方向、室内範囲、カメラ近傍の代理形状との重複を調べて代替位置を選ぶ。候補がない場合は探索を失敗として扱う |

### 追加の公式実機調査

FloorPlan428ではSoapBar探索直後の公式メタデータに、便器の2個の石鹸が可視であることが記録されている。しかしToiletは開閉可能で閉じた状態のため、公式の取得候補の評価ではそれらの親容器にペナルティが適用され、CounterTop上の不可視の石鹸を選択して失敗していた。移植版では選択時のペナルティを追加し、便器タンク上の支持面としての配置可否とは独立させた。実物体の設置先は名前の類似性に依存せず本体・水槽の対応から解決する。公式から対応を確定できた101組のSink/BathtubとBasinの対応は全件一致した。

FloorPlan326では公式のAlarmClockが可視でも取得時に `Picking up object would cause it to collide` と報告されることを確認した。公式メッシュ測定値の高さ0.432mと棚間の約0.28mの間隔を取得時の判定に用いた。描画用寸法と取得時の参照クリアランスは個別に保持し、他の棚・物体にこの個別測定値を一般化していない。

FloorPlan24では公式実機で当該StoveBurnerの探索失敗と、既に物体が乗ったバーナーへの配置拒否を確認した。4口の独立した支持面の容量管理と占有時の探索拒否を追加した。公式における占有したバーナーのより詳細な可視判定には、他の収納状態での追加照合が必要である。

### アセットの出典

- 透明グラスはGrab3DのCC0 [Champagne Glass Tower](https://grab3d.com/models/food/champagne-glass-tower/) を使用。既存メッシュから最上段の空のグラスを抽出し、NVIDIAの既存OmniGlass材質を使用した。公式の透明脚付きCupに近いクープ型である。[原本・加工記録](../isaac_sim/props/reference_inventory/CoupeGlass/README.md)
- 4口コンロは既に同梱していたGrab3DのCC0 [oven](https://grab3d.com/models/food/oven/) の上面・4つのバーナーを抽出し、元のUV・材料を保持した。[加工記録](../isaac_sim/props/reference_inventory/README.md)

## 検証

最新のcommon_sense全50件の生成行動列を再生し、次の結果を確認した。

- 失敗7件の公式再生と、全行動の成否・応答メッセージ・採点・終了までの行動数が一致した。修正前の20行動の応答差を全件解消した。公式が無効行動上限で終了したcommon_sense[28]も20行動目で終了する。公式[28]の比較は500×500タイムアウト後の300×300再生を使用した。
- 元の生成行動列の最終SRは43/50（86.00%）、GCは88.67%。公式でも失敗する生成行動列が含まれており、修正後のモデル自由評価は未実施。
- common_sense全50件で室外に出る観測は10件から0件。初期観測50件も室内に収まることを確認した。
- 公式固定300試行の行動成否・メッセージ・初期/途中GC・終了理由は全300件で以前の公式照合済み結果と一致した。SR=99.67%、GC=99.83%。
- ユニットテスト66件成功。Bowl初期収納先、汎用Sinkからの2水槽の洗浄、棚内物体の室内側探索と時計の取得拒否、占有バーナーの配置拒否を回帰検証した。

Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で失敗7件の生成行動列と公式固定行動列を実行した（計14件）。全件で公式の成否・応答・途中採点に一致した。追加の支持面・照明・コンロ調整について対象試行を再描画した。冷蔵庫開扉時の平均グレー値は旧11.6～12.1/255から約56～59/255へ改善した。テレビ台・脚付きグラス・室内側から棚を観測する画像を得た。

## 記録

- [生成50試行の再生と公式照合](../results/common-sense-compatibility-repair/generated-comparison.json)
- [固定300試行の照合](../results/common-sense-compatibility-repair/fixed-comparison.json)
- [参照シンク・水槽対応表](../results/common-sense-compatibility-repair/fixture-pairs.json)
- [公式実機調査](../results/common-sense-compatibility-repair/source-probe/)
- [GPUの14件再生](../results/common-sense-compatibility-repair/isaac-comparison.jsonl)
- [変更後の追加GPU再生](../results/common-sense-compatibility-repair/isaac-final-recheck.jsonl)・[コンロと洗浄の最終再生](../results/common-sense-compatibility-repair/isaac-final-fixtures.jsonl)
- [改善後RGB](../results/common-sense-compatibility-repair/rgb/)
