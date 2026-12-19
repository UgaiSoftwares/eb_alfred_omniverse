# EB-ALFRED Omniverse 実装履歴

## 2026-12-16

- **Phase 0** 公式 EmbodiedBench コミット、EB-ALFRED データリビジョン、Isaac Sim 5.1.0 を固定した。行動語彙と採点のコード上の根拠、データの利用条件を[互換性仕様](benchmarks/eb_alfred_omniverse/docs/benchmark_compatibility.md)に記録した。
- **Phase 1** 公式 split と trajectory を内部の `TaskSpec` に変換するローダーと JSON Schema を追加した。公式タスク ID、分割、指示、元シーンの初期条件、専門家行動数を保持する。シミュレーターなしで環境 API を実行できるようにした。
- **Phase 2–3** FloorPlan4 用の簡易 USD キッチン、対象アセット、Isaac Sim の一人称 RGB を実装した。公式の高位行動を隠れた状態機械で処理し、配置・開閉・トグル・加工結果を USD に反映する。おたまとへらの試行は、参照側の複数個体と初期配置に合わせた。
- **Phase 4** 7 種類のタスクの条件別採点、サブセット集計、評価 CLI、JSONL ログ、公式 AI2-THOR の参照再生スクリプトを追加した。成功・部分成功・失敗を含むユニットテスト 7 件が通過した。
- **Phase 5** 公式 FloorPlan4 の 3 試行に行動列を適用した。Isaac Sim を同一プロセス内で各 2 回実行し、行動応答と条件別採点の再現性を検証した。Isaac Sim の起動時に GPU 初期化が失敗した環境では `CUDA_VISIBLE_DEVICES` を解除し、RGB の取得は Replicator の同期ステップで確認した。
- **対象範囲** 他フロアへの拡張、接触・収納適合性の照合、公式全サブセットの評価は未完了。計画で任意とされた物理ロボット拡張（Phase 6）は未実装。

実行コマンドは[ベンチマーク README](benchmarks/eb_alfred_omniverse/README.md)を参照。

## 公式環境との比較結果

- `base[0]` のおたま洗浄と `base[7]` のへら洗浄は、AI2-THOR と Isaac Sim で初期 GC、10 行動の応答、途中採点、終了理由が一致し、最終 SR / GC は両方とも 1 / 1。
- `long_horizon[30]` のトマト切断・冷却は、11 行動目で AI2-THOR が冷蔵庫への配置を拒否した。最終 SR / GC は AI2-THOR が 0 / 0.5、Isaac Sim が 1 / 1。既知差異として[比較結果](benchmarks/eb_alfred_omniverse/docs/benchmark_compatibility.md#2026-12-16-の初回比較結果)に記録した。
- RGB は 500×500 の uint8 で取得した。同一初期視点の再取得では画素値に平均約 1.98 / 255 の差があった。今回の試行では起動を除いて約 0.43–0.72 秒を要した。

## 2026-12-16 追加実装

- **シーン拡張** FloorPlan7・15 のキッチン配置と FloorPlan408 の浴室を追加した。同じ Isaac Sim プロセスで USD のサブレイヤーを切り替え、ログに試行単位のシーン版を記録するようにした。キッチン → 浴室 → キッチンの順で切り替え、各リセット直後に 500×500 の RGB を検証した。
- **配置の互換性** トマト試行で AI2-THOR の低レベルエラーが `No valid positions to place object found` であることを確認した。その試行の冷蔵庫に限り、切ったトマトの配置失敗を再現した。17 行動の応答と途中採点が一致し、最終 SR / GC は双方とも 0 / 0.5 になった。
- **参照比較** 再生列 3 本と `compare_replays` CLI を追加した。比較は試行 ID、分割、アノテーション番号で照合し、行動・応答・条件達成率・終了理由の差を JSON に出力する。FloorPlan7 と 15 の可搬容器タスクと FloorPlan408 の二物体配置を追加した。公式環境と比較した全 6 試行で、行動ごとの応答・採点と終了理由が一致した。
- **回帰検証** ユニットテスト 10 件が通過した。Isaac Sim の 6 試行を 2 回ずつ再生し、行動ログとスコアが一致した。全フロアと全サブセットへの展開、一般的な接触・収納適合性の再現、任意の物理ロボット拡張は未完了。

再生ファイルと実行手順は [README](benchmarks/eb_alfred_omniverse/README.md)、測定値は[追加比較](benchmarks/eb_alfred_omniverse/docs/benchmark_compatibility.md#2026-12-16-の追加比較)を参照。

## 2026-12-16 NVIDIA アセットの組み込み

- Isaac Sim 5.1 のアセット概要と Omniverse の無料配布パックを確認した。SimReady Furniture & Misc の食卓、戸棚、ボウル、皿、へら、スプーンを既存のシーンに USD 参照として追加した。ローカルの展開先を `--simready-root` で指定し、試行ログから実際に参照したアセットを確認できる。
- MDL 共有ファイルを含む展開物で検証した。旧版パックの `SimPBR` が要求する `baking_annotations.mdl` には Isaac Sim 5.1 付属のファイルを使用し、赤い代替表示が解消されたことを RGB で確認した。準備手順と配布元は [README](benchmarks/eb_alfred_omniverse/README.md#nvidia-simready-アセットで描画する) に記載した。
- 対応モデルのない物体の描画には簡易形状を使う。全物体の採点・衝突形状はベンチマーク側で管理する。ユニットテスト 10 件が通過した。
- 材質の依存関係を解決した構成で、Isaac Sim の代表 6 試行を 2 回ずつ実行した。全試行で公式 AI2-THOR と行動ごとの成否・応答、採点、終了理由が一致した。ログで 6 種類の USD 参照を確認した。

## 2026-12-16 SimReady Central・室内テクスチャ・RGB 画像

- SimReady Central の NVIDIA データセットから、CC BY 4.0 のおたま、シンク、水栓、電子レンジを固定リビジョンで取得する CLI を追加した。Furniture & Misc パックと併用して 4 モデルの USD 参照を確認した。
- キッチンの床に木目、壁に塗装プラスター、浴室の床と壁にタイルを適用した。Poly Haven の CC0 テクスチャを使い、出典をアセットとともに記録した。
- Isaac Sim の一人称 RGB を 768×768 PNG で出力した。キッチン画像は `/tmp/omni-next/kitchen_rgb.png` に保存した。新しい外観で 6 試行を 2 回再生し、公式 AI2-THOR と全試行で行動応答・採点・終了理由が一致した。

## 2026-12-16 冷蔵庫アセット

- SimReady Central の CC BY 4.0 モデル `appliance_refrigerator_a01` を追加した。固定リビジョンの取得対象に USD と依存する MDL を含めた。キッチン内に扉が向くよう参照を回転し、既存の状態機械で開閉・収納・冷却を処理する。
- 食卓上の卓上ランプを ProjectSim by Kaedim の CC BY 4.0 の Desk Lamp USD に置き換えた。取得コマンドはデータセットのリビジョンを固定し、参照テクスチャも取得する。外観モデルの物理設定は無効にし、転倒や接触で既存の採点条件が変わらないようにした。
- GPU 2 を CLI とバックエンドの既定値に設定した。実際に Kit が GPU 2 を選んだことをログで確認した。
- 冷蔵庫と卓上ランプを配置した 768×768 の RGB を、作業領域直下の `kitchen_rgb.png` に保存した。GPU 2 上の代表 6 試行で参照環境と行動応答・採点・終了理由が一致した。描画は完了したが、一部の外観モデルで PhysX の警告が出る。

## 2026-12-16 浴室の追加試行と外観アセットの物理分離

- FloorPlan419 のタオル回収・浴槽への配置と、FloorPlan422 のスプレーボトル回収・便器への配置を追加した。元環境の初期コンテナに合わせた配置と再生ファイルを用意した。
- タオル・便器・スプレーボトルは NVIDIA の公開 USD を使用し、浴槽は独自の USD とした。浴槽内部の配置高さを設定し、タオルの位置が縁より低くなることをテストした。
- 外観 USD の剛体・衝突スキーマを匿名ステージで除去した。取り込み元のファイルには編集を加えていない。従来の剛体ネストと三角メッシュ衝突の警告は再生ログで解消を確認した。ユニットテスト 11 件が通過した。
- GPU 2 で最終版の 8 試行を 2 回再生した。各試行の行動応答と採点は反復間で一致した。公式 AI2-THOR との比較でも全 8 試行の行動応答、採点、終了理由が一致した。比較 JSON と FloorPlan419・422 の RGB 画像を `benchmarks/eb_alfred_omniverse/results/bathroom-extension/` に保存した。

## 2026-12-16 リビングシーンと照明タスク

- FloorPlan201・204・218・223・224 のリビングを追加した。公式試行で確認した初期配置に合わせ、保持物の親容器やリモコンの複数個体を設定した。コーヒーテーブルとソファは NVIDIA の公開 USD を使用し、フロアランプや小物は独自 USD を使用した。
- フロアランプと卓上ランプの点灯を USD の照明強度に同期した。GPU 2 の同一視点で RGB が変わることを確認した。ユニットテストではランプが視界から外れた際に照明条件が未達成となり、再び視界に入ると成功することを確認した。
- 新規 7 試行を含む代表 15 試行で AI2-THOR と行動応答・途中採点・終了理由が一致した。新規試行は `base` 5 件、`common_sense` と `complex_instruction` 各 1 件。ユニットテスト 12 件が通過した。
- 最終版は GPU 2 で全 15 試行を 2 回再生し、反復間のログと公式環境との比較を確認した。リビングの 768×768 RGB 画像と比較 JSON は `benchmarks/eb_alfred_omniverse/results/living-room-extension/` に保存した。

## 2026-12-16 寝室シーンと引き出し収納

- FloorPlan302・304・326・329 の寝室を追加した。机、棚、本、マグには NVIDIA の USD を使用し、ベッド、引き出し、CD、腕時計は独自 USD を使用した。
- 公式環境のオブジェクト座標で最下段が `Drawer_3` であることを確認した。CD の再生列は、1枚目を収納後に下段を閉め、2枚目を拾って同じ段を開け直す。初回の試行では同じ CD を拾い直して GC 0.5 で終わった。
- 引き出しの開閉で内容物も移動し、閉じた状態では内容物が視界に入らない。複数の同種物体が視界内にある場合、把持対象の選択に距離を使う。引き出しの移動、視認性、2枚の最終収納を回帰テストで確認した。
- GPU 2 で新規4試行を含む代表19試行を2回ずつ再生した。全試行で公式 AI2-THOR と行動応答・途中採点・終了理由が一致した。ユニットテスト13件が通過した。寝室の全景、下段を開いた状態の RGB、比較 JSON を `benchmarks/eb_alfred_omniverse/results/bedroom-extension/` に保存した。

## 2026-12-16 キッチンの洗浄・切断・加熱・冷却

- FloorPlan16・17・19 を追加し、既存の FloorPlan15 とあわせてレタスの洗浄と冷却、リンゴ・パン・トマトの加熱を含む7試行を追加した。レタスには独自 USD、リンゴ・パン・トマト・包丁には NVIDIA 公開 USD を使う。
- 公式環境では、高位の切断操作は空の手でも成功する。切断後、元の容器に残る切片を個体として保持するよう実装し、加熱・冷却・洗浄の履歴を切片ごとに管理する。レタス洗浄では、残った切片だけで配置条件が成立しても、洗浄済みの切片を同じ場所に置くまでは全条件が成立しないことをテストした。
- SimReady の電子レンジ・冷蔵庫の本体と衝突形状を固定し、扉と付属のパネルをモデルのヒンジ位置で回転させる。GPU 2 で扉の開閉前後の USD 変換と RGB を確認した。切片の外観と物理挙動は近似。
- 最終版で GPU 2 を使って代表26試行を2回再生した。新規7試行を含む全26試行で、公式 AI2-THOR と行動応答・途中採点・終了理由が一致した。ユニットテスト14件が通過した。RGB画像と比較 JSON は `benchmarks/eb_alfred_omniverse/results/kitchen-processing-extension/` に保存した。

## 2026-12-16 既存 USD アセットの追加利用

- NVIDIA Residential パックのベッド、クッション、フロアランプを追加した。`--residential-root` または `EB_ALFRED_RESIDENTIAL_ROOT` で有効にできる。ベッドはマットレスの上面を配置判定の高さに合わせ、付属クッションを非表示にした。フロアランプの点灯にはベンチマークの USD ライトを使う。
- SimReady Central からバターナイフ、カップ、キーホルダー、ゴミ箱、トイレットペーパーホルダー、紙ロールを追加した。紙ロールはトイレットペーパーの寸法に合わせた。採用した USD のファイル名とリビジョンは `visual_assets` に記録する。取得方法は [README](benchmarks/eb_alfred_omniverse/README.md#nvidia-residential-パックを追加する) に記載した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で代表26試行を2回実行した。反復間でログが一致し、公式 AI2-THOR とも全26試行の行動応答・途中採点・終了理由が一致した。SR は 96.15%、GC は 98.08%。ユニットテスト14件が通過した。
- 768×768 の RGB 画像、照明のオン・オフ、9モデルの出典、比較 JSON を [results/existing-assets/](benchmarks/eb_alfred_omniverse/results/existing-assets/) に保存した。旧版 SimReady の一部の材質属性とシミュレーション時刻補間は警告を出す。

## 2026-12-16 公式6サブセットの互換性検証

- `spatial` の2試行と `visual_appearance` の4試行を追加した。浴室のスプレーボトル配置、キッチンの洗浄と容器の移動、リビングの照明と新聞配置を、既存のシーンとアセットで検証した。
- 公式のタスク ID・反復番号と行動ファイルを固定した32試行のマニフェストを追加した。Isaac Sim と AI2-THOR の両 CLI で `--compatibility-suite` から実行できる。`compare_replays --reference-dir` で参照 JSON をまとめて読み込み、`--require-match` で参照不足や不一致を終了コードに反映する。[実行手順](benchmarks/eb_alfred_omniverse/README.md#固定互換性セット)
- Isaac Sim 5.1.0、GPU 2、シード 0、768×768 で32試行を2回実行した。所要時間を除くログは反復間で一致し、各回のシミュレーター例外は0件だった。試行時間の中央値は約1.22秒と1.35秒。新規6試行はいずれも SR / GC が 1 / 1、全体は SR 96.88%、GC 98.44%。ユニットテスト15件が通過した。
- AI2-THOR の同一インスタンスを複数試行で使った際に、パンの加熱試行で途中の視認判定が変わった。参照スクリプトは試行ごとに別プロセスで環境を初期化する。
- 公式 AI2-THOR の一括コマンドで32試行の参照 JSON を再生成し、GPU 2 の両回で、初期 GC・行動ごとの成否と応答・途中採点・終了理由が全32試行で一致した。[比較結果・集計・実行時間](benchmarks/eb_alfred_omniverse/results/compatibility-suite/)

## 2026-12-16 リビングと寝室のフロア追加

- FloorPlan207・213・229 のリビングと FloorPlan313 の寝室を追加した。鍵2組の棚への配置、リモコンを持ってランプを点灯する2試行、本のソファへの配置、本2冊の机への配置を公式環境で再生し、固定セットを37試行へ拡張した。
- FloorPlan207 では `find a Shelf_2` で2つ目の棚を明示した。FloorPlan213 には参照環境で確認した3台のリモコンと配置先を追加した。アームチェア、棚、鍵、本、ベッド、ランプなどは既存のアセットを再利用し、収納家具には Furniture & Misc のキャビネット USD を流用した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で37試行を2回実行した。実行時間を除くログは反復間で一致し、全37試行で公式 AI2-THOR と初期 GC、行動応答、途中採点、終了理由が一致した。新規5試行は SR / GC が 1 / 1。全体は SR 97.30%、GC 98.65%。ユニットテスト15件が通過した。
- FloorPlan207 の棚とソファの間に隙間を設け、FloorPlan229 はソファ座面の実測高さに本を合わせた。768×768 の RGB 画像4枚、比較結果、実行時間、アセット出典を [results/living-bedroom-expansion/](benchmarks/eb_alfred_omniverse/results/living-bedroom-expansion/) に保存した。

## 2026-12-16 固形石けんの浴室タスク

- FloorPlan401 と FloorPlan412 を追加した。公式 `base[19]` は棚からワゴンへの石けん移動、`base[12]` は別々の洗面ボウルから同じ便器への石けん2個の配置。初期の親容器を公式 AI2-THOR のログで確認し、固定セットを39試行に拡張した。
- 固形石けんとトレー付きワゴンには SimReady Central の既存 USD を使った。配置面はワゴンのトレーと、タンクのない便器モデルのふたの高さに合わせた。石けん2個の回帰テストで GC が 0.5 から 1 に進むことを確認した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で39試行を2回再生した。全試行で公式 AI2-THOR と初期 GC、行動応答、途中採点、終了理由が一致した。新規2試行の SR / GC は 1 / 1、全体は SR 97.44%、GC 98.72%。ユニットテスト16件が通過した。RGB 画像2枚と比較 JSON は [results/bathroom-soap/](benchmarks/eb_alfred_omniverse/results/bathroom-soap/) に保存した。

## 2026-12-16 洗浄と可搬容器タスクの追加

- FloorPlan20 と公式 `base[21]`、`base[26]`、`base[28]`、`base[32]` を追加し、固定セットを43試行へ拡張した。皿とレタスの洗浄、洗ったトマトの切片の電子レンジへの配置、腕時計を入れたボウルの移動を公式環境で再生した。
- 試行ごとの初期物体の除外を追加した。レタス洗浄では冷蔵庫にレタスがない状態を再現し、同じフロアの別試行での初期配置をテストで確認した。食器用スポンジには NVIDIA SimReady Central の既存 USD を使用した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で43試行を2回実行した。全43試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。新規4試行は SR / GC が 1 / 1、全体は SR 97.67%、GC 98.84%。ユニットテスト17件が通過した。FloorPlan20 の RGB 画像と比較 JSON は [results/cleaning-and-placement/](benchmarks/eb_alfred_omniverse/results/cleaning-and-placement/) に保存した。

## 2026-12-17 可搬容器と複数物体の追加試行

- FloorPlan23 のキッチンと FloorPlan311 の寝室を追加した。ナイフ入りカップの食卓への移動、鉛筆入りボウルの収納家具への移動、カード2枚の配置を追加し、既存フロアの本と鍵の別指示も含めて固定セットを49試行に拡張した。
- FloorPlan311 の初期配置は公式 AI2-THOR の親容器に合わせた。鉛筆は SimReady Central の USD、収納家具は Furniture & Misc のキャビネット USD を流用し、カードは薄い簡易形状で表した。鉛筆入りのボウルを移動しても同じボウルに鉛筆が残ることを回帰テストで確認した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で49試行を2回完走し、出力した行動・採点ログは実行時間を除いて一致した。公式 AI2-THOR との比較も全49試行で一致し、新規6試行の SR / GC は 1 / 1 だった。全体は SR 97.96%、GC 98.98%。ユニットテスト18件が通過した。
- シーン切り替え直後の RGB で食卓が表示されないフレームがあったため、FloorPlan23 の画像は描画が揃ったフレームを取得した。RGB 画像と比較 JSON は [results/nested-receptacles/](benchmarks/eb_alfred_omniverse/results/nested-receptacles/) に保存した。

## 2026-12-17 シーン切り替え直後の RGB 取得

- 切り替え直後に解像度だけが有効な RGB を返し、家具や材質の描画が追いつかない場合があった。室内シェルの切り替え時にレンダラーの累積状態をリセットし、物体構成が変わった直後はストリーミング停止後の有効フレームを3回確認する。通常の姿勢更新は最初の有効なフレームを返す。
- GPU 2、500×500 で6つの観測について、最初の RGB と同じ状態を8回追加撮影した後の RGB を比較した。画素の平均絶対差は全6観測で減少し、最大値は 5.88 から 1.62（8ビット RGB）になった。画像と測定値は [results/rgb-scene-transitions/](benchmarks/eb_alfred_omniverse/results/rgb-scene-transitions/) に保存した。
- GPU 2、シード 0 で固定セット49試行を再生した。全49試行で公式 AI2-THOR と初期 GC、行動応答、途中採点、終了理由が一致した。ストリーミング中の RGB の待機、通常の取得、タイムアウトを含むユニットテスト21件が通過した。

## 2026-12-17 FloorPlan8・27 の洗浄試行

- キッチンの FloorPlan8・27 と公式 `base[22]`、`base[42]`、`base[49]` を追加した。NVIDIA の既存 USD と現在のキッチンシーンを再利用し、固定セットを公式300試行のうち52試行に拡張した。
- 公式ログでは FloorPlan8 のおたまに親容器が設定されていないため、初期 GC が 0 になるようにした。FloorPlan27 では食卓からスライスを始め、流しで洗ったリンゴの切片を同じ食卓へ戻す。洗った切片を戻す前の GC が 0.75 であることをユニットテストで確認した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で52試行を再生した。全試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致し、全体は SR 98.08%、GC 99.04% だった。ユニットテスト22件が通過した。比較 JSON と FloorPlan8 の RGB は [results/kitchen-cleaning-expansion/](benchmarks/eb_alfred_omniverse/results/kitchen-cleaning-expansion/) に保存した。

## 2026-12-17 浴室の洗浄タスクとタオル配置

- FloorPlan405・427 を追加し、FloorPlan408 にタオルと浴槽を追加した。布巾を洗って戸棚に入れる1試行、スポンジを洗って浴槽へ移す2試行、タオルを浴槽へ移す1試行を固定セットに加えた。
- 布巾は SimReady Central の既存 USD を使用した。布巾を直接探す行動では公式環境の探索に時間がかかったため、公式環境でも成功した浴槽からの回収手順を採用した。スポンジの試行では洗浄前から浴槽内にある個体と、洗って戻す個体を区別し、途中 GC が 2/3 になることをテストした。
- Isaac Sim 5.1.0、GPU 2、シード 0 で固定セット56試行を再生した。全試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。全体は SR 98.21%、GC 99.11%。ユニットテスト23件が通過した。比較 JSON と FloorPlan408 の RGB は [results/bathroom-cleaning-expansion/](benchmarks/eb_alfred_omniverse/results/bathroom-cleaning-expansion/) に保存した。

## 2026-12-17 携帯電話・カップ・鍵の配置試行

- FloorPlan6・202・324 と公式 `base[35]`、`base[43]`、`base[48]` を追加した。固定セットは公式300試行のうち59試行になった。
- カップ、スプーン、鍵、家具には既存の USD を再利用した。携帯電話には Grab3D の CC0 スマートフォン USDZ を採用した。元ファイルと4枚の材質テクスチャを使い、USD ラッパーで Z-up のシーンに合わせた。[出典とライセンス](benchmarks/eb_alfred_omniverse/isaac_sim/props/grab3d_smartphone/README.md)再生列では収納家具の上にある `CellPhone_2` を選ぶ。鍵の試行ではテレビ台側の `KeyChain_4` を指定し、ソファに置いた鍵の再把持を避ける。
- FloorPlan6 では初期状態でスプーンがカップに入り、カップは採点対象のシンクボウル外にある。シンク脇のカウンターを初期の置き面に使った。
- Isaac Sim 5.1.0、GPU 2、シード 0 で最終アセットを含む59試行を再生し、全試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。新規3試行は SR / GC が 1 / 1、全体は SR 98.31%、GC 99.15%。ユニットテスト24件が通過した。RGB と比較 JSON は [results/placement-expansion/](benchmarks/eb_alfred_omniverse/results/placement-expansion/) に保存した。

## 2026-12-17 調理器具の配置試行

- FloorPlan3・24 と、既存 FloorPlan17 の別試行を追加した。公式 `base[34]` はリンゴの切片入りの鍋を冷蔵庫に入れる、`base[38]` はへら入りの片手鍋をカウンターへ運ぶ、`base[46]` は包丁を電子レンジ用のサイドテーブルに置く。固定セットを公式300試行のうち62試行へ拡張した。
- 銅鍋、片手鍋、卓上コンロには SimReady Central の既存 USD を使った。FloorPlan24 の再生列では、電子レンジの中のリンゴに向かうと公式環境で視認に失敗するため、カウンター上の `Apple_3` を選ぶ。切片を入れた鍋とコンロに残る別の鍋をユニットテストで区別した。
- Isaac Sim 5.1.0、GPU 2、シード 0 で62試行を実行した。全62試行で公式 AI2-THOR と初期 GC、行動応答、途中採点、終了理由が一致した。全体の SR は 98.39%、GC は 99.19%。ユニットテスト25件が通過した。RGB 画像3枚、比較結果、アセット出典は [results/cookware-placement/](benchmarks/eb_alfred_omniverse/results/cookware-placement/) に保存した。

## 2026-12-17 固定セットへの10試行追加

- 公式300試行のうち72試行、37フロアに対応した。追加分は `base[44]`、`base[47]`、`common_sense[0]`・`[22]`、`complex_instruction[2]`・`[19]`・`[34]`、`spatial[46]`、`visual_appearance[46]`、`long_horizon[17]`。既存の8軌跡は各試行の公式 repeat index で再生する。
- FloorPlan212 に既存の棚と照明を配置し、Grab3D の CC0 じょうろ USDZ を採用した。[出典とライセンス](benchmarks/eb_alfred_omniverse/isaac_sim/props/grab3d_watering_can/README.md)
- FloorPlan224 の新聞2部には既存の新聞・収納家具・引き出しを再利用した。公式環境で新聞を収容できる `Drawer_2` を再生列で指定し、引き出しを閉めて1部目を再把持せずに2部目を収納できることを回帰テストで確認した。
- Isaac Sim 5.1.0、GPU 2、シード 0、384×384 で72試行を実行した。スタブと Isaac Sim の両方で全72試行の初期 GC・行動応答・途中採点・終了理由が公式 AI2-THOR と一致した。追加10試行の SR / GC は 100% / 100%、全体は 98.61% / 99.31%。ユニットテスト26件が通過した。比較結果と RGB は [results/ten-trial-expansion/](benchmarks/eb_alfred_omniverse/results/ten-trial-expansion/) に保存した。

## 2026-12-17 寝室・浴室を中心に10試行追加

- 固定セットを公式300試行のうち82試行に拡張した。追加分は `spatial[26]`・`[32]`・`[45]`、`visual_appearance[32]`・`[36]`、`common_sense[8]`・`[36]`、`complex_instruction[38]`・`[47]`、`long_horizon[27]`。既存の37フロア上で、5軌跡の配置を追加し、別の5試行では検証済みの行動列を再利用した。
- マグ、本、クッション、卓上ランプ、布巾、浴槽、家具には既存 USD を使用した。各軌跡の配置はリセット時に読み込む。FloorPlan405 の配置試行では2番目の戸棚から布巾1枚を回収する。従来の洗浄試行に戻すと元の布巾2枚の配置に復元されることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全82試行で、初期 GC・行動応答・途中採点・終了理由が公式 AI2-THOR と一致した。追加10試行は SR / GC が 100% / 100%、全体は 98.78% / 99.39%。ユニットテスト27件が通過した。比較結果と RGB は [results/bedroom-bathroom-expansion/](benchmarks/eb_alfred_omniverse/results/bedroom-bathroom-expansion/) に保存した。

## 2026-12-17 キッチンの調理器具を中心に10試行追加

- 固定セットを公式300試行のうち92試行に拡張した。追加分は `spatial[0]`・`[10]`・`[11]`、`visual_appearance[29]`・`[31]`・`[33]`、`common_sense[29]`・`[35]`、`complex_instruction[11]`・`[44]`。既存の37フロア上で4軌跡に配置を追加し、別の6試行は既存の配置と行動列を再利用した。
- FloorPlan16・27 では、おたま、バターナイフ、包丁、マグ、引き出しに既存の USD を再利用した。バターナイフの試行は公式環境で視認できる `ButterKnife_4` を指定した。包丁の試行は、別個体が元の引き出しに残り、選んだ包丁がマグの中に入ったまま運ばれることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全92試行で、初期 GC・行動応答・途中採点・終了理由が公式 AI2-THOR と一致した。追加10試行は SR / GC が 100% / 100%、全体は 98.91% / 99.46%。ユニットテスト28件が通過した。比較結果と RGB は [results/kitchen-utensil-expansion/](benchmarks/eb_alfred_omniverse/results/kitchen-utensil-expansion/) に保存した。

## 2026-12-17 容器の運搬・加熱・照明を中心に10試行追加

- 固定セットを公式300試行のうち102試行に拡張した。追加分は `spatial[9]`・`[22]`・`[33]`、`visual_appearance[5]`・`[15]`・`[38]`、`long_horizon[40]`、`common_sense[37]`、`complex_instruction[36]`・`[39]`。既存の37フロアに4軌跡の配置を追加し、別の6試行は既存の配置と行動列を使用した。
- 既存の家電、調理器具、家具、照明を再利用した。フォークには NVIDIA SimReady の既存 USD を割り当て、カードには寝室試行と同じ簡易形状を使用した。FloorPlan8 では切片を入れたフライパンがコンロにある間の GC が 0.5 で、指定したカウンターへ置くと完了することを回帰テストで確認した。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全102試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加10試行は SR / GC が 100% / 100%、全体は 99.02% / 99.51%。ユニットテスト29件が通過した。比較結果と RGB は [results/container-heating-expansion/](benchmarks/eb_alfred_omniverse/results/container-heating-expansion/) に保存した。

## 2026-12-17 箱・スプレーボトル・おたまの運搬を中心に10試行追加

- 固定セットを公式300試行のうち112試行、38フロアに拡張した。追加分は `spatial[18]`・`[40]`・`[47]`・`[49]`、`common_sense[11]`・`[17]`・`[40]`、`complex_instruction[24]`・`[43]`、`visual_appearance[35]`。4軌跡の配置を追加し、別の6試行で既存の配置と行動列を再利用した。
- 浴室の FloorPlan415 を追加した。箱は NVIDIA SimReady の既存モデルを割り当て、スプレーボトル、家具、調理器具は従来の USD を再利用した。FloorPlan16 は軌跡の設定で `Cabinet_20` を保持し、皿とおたまが一緒に収まることを回帰テストで確認した。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全112試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加10試行は SR / GC が 100% / 100%、全体は 99.11% / 99.55%。ユニットテスト30件が通過した。比較結果と RGB は [results/household-placement-expansion/](benchmarks/eb_alfred_omniverse/results/household-placement-expansion/) に保存した。

## 2026-12-17 浴室の収納・洗浄を中心に20試行追加

- 固定セットを公式300試行のうち132試行、43フロアに拡張した。FloorPlan409・410・413・417・428 を追加した。新しい6軌跡は `spatial[3]`・`[5]`・`[8]`・`[27]`・`[38]`・`[43]`。
- 別の14試行は検証済みのシーンと行動列を再利用した。対象は `common_sense[3]`・`[7]`・`[15]`・`[19]`・`[20]`・`[25]`・`[42]`、`complex_instruction[9]`・`[18]`・`[32]`・`[35]`・`[48]`、`visual_appearance[23]`・`[44]`。
- 石けん、スプレーボトル、洗面台、トイレ、収納家具、引き出しには既存 USD を再利用した。FloorPlan428 では、選択した石けんだけが2番目の洗面台で洗浄され、洗浄前にトイレ上にある石けんは未洗浄のままであることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全132試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.24% / 99.62%。ユニットテスト31件が通過した。比較結果と RGB は [results/bathroom-storage-expansion/](benchmarks/eb_alfred_omniverse/results/bathroom-storage-expansion/) に保存した。

## 2026-12-17 浴室の収納・洗浄とキッチンの加熱を含む20試行追加

- 固定セットを公式300試行のうち152試行、48フロアに拡張した。FloorPlan14・402・403・407・429 を追加した。新しい5軌跡は `spatial[1]`・`[13]`・`[20]`・`[41]`、`long_horizon[21]`。
- 別の15試行は既存の配置と行動列を使用した。対象は `common_sense[1]`・`[2]`・`[10]`・`[13]`・`[16]`・`[31]`・`[34]`・`[44]`、`complex_instruction[12]`・`[14]`・`[25]`・`[33]`、`spatial[6]`・`[48]`、`visual_appearance[24]`。
- 調理器具、洗面台、収納家具、清掃用品、電子レンジは既存 USD を再利用した。FloorPlan407 では、戸棚を閉めて1本目を再把持せずに2本目を同じ戸棚へ運べることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全152試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.34% / 99.67%。ユニットテスト32件が通過した。比較結果と RGB は [results/cleaning-heating-expansion/](benchmarks/eb_alfred_omniverse/results/cleaning-heating-expansion/) に保存した。

## 2026-12-17 加熱・冷却・卓上照明を含む20試行追加

- 固定セットを公式300試行のうち172試行、52フロアに拡張した。FloorPlan11・12・25・316 と、`long_horizon[0]`・`[2]`・`[14]`、`visual_appearance[10]` の4軌跡を追加した。
- 別の16試行は既存の配置と行動列を使用した。対象は `common_sense[4]`・`[6]`・`[9]`・`[21]`・`[24]`・`[26]`・`[28]`・`[45]`、`complex_instruction[3]`・`[13]`・`[16]`・`[20]`・`[31]`・`[45]`、`spatial[44]`、`visual_appearance[13]`。
- 電子レンジ、冷蔵庫、ゴミ箱、卓上ランプ、机、ボウル、食材には既存 USD を再利用した。FloorPlan25 では、冷却した切片だけをゴミ箱に運び、残りの切片が流しに残ることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全172試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.42% / 99.71%。ユニットテスト33件が通過した。比較結果と RGB は [results/temperature-and-light-expansion/](benchmarks/eb_alfred_omniverse/results/temperature-and-light-expansion/) に保存した。

## 2026-12-17 冷却と二個体の運搬を含む20試行追加

- 固定セットを公式300試行のうち192試行に拡張した。既存の52フロアに4軌跡の配置を追加した。新しい軌跡は `long_horizon[7]`・`[16]`、`visual_appearance[4]`・`[34]`。
- 別の16試行は既存の配置と行動列を再利用した。対象は `long_horizon[18]`・`[24]`、`visual_appearance[0]`・`[45]`、`spatial[14]`・`[21]`、`common_sense[12]`・`[18]`・`[27]`・`[32]`・`[49]`、`complex_instruction[4]`・`[5]`・`[10]`・`[21]`・`[29]`。
- 冷蔵庫、電子レンジ、パン、トマト、コンロ、フライパン、収納家具、スプレーボトルには既存 USD を使用した。FloorPlan14 では、1個目のフライパンで途中 GC が 0.5 となり、2個目を同じカウンターに置くと完了することを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全192試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.48% / 99.74%。ユニットテスト34件が通過した。比較結果と RGB は [results/cooling-and-pair-placement-expansion/](benchmarks/eb_alfred_omniverse/results/cooling-and-pair-placement-expansion/) に保存した。

## 2026-12-17 ペン・ろうそく・花瓶・ジャガイモを含む20試行追加

- 固定セットを公式300試行のうち212試行に拡張した。既存の52フロアに4軌跡の配置を追加した。新しい軌跡は `common_sense[43]`、`spatial[30]`、`visual_appearance[16]`、`long_horizon[33]`。
- 別の16試行は検証済みのシーンと行動列を再利用した。対象は `long_horizon[19]`・`[46]`、`common_sense[14]`・`[33]`・`[38]`・`[41]`・`[46]`、`complex_instruction[0]`・`[1]`・`[7]`・`[17]`・`[22]`・`[28]`・`[49]`、`spatial[15]`、`visual_appearance[1]`。
- NVIDIA SimReady の既存モデル4件を取得し、固定リビジョンとライセンスを既存の取得手順で管理した。FloorPlan311 ではペンを入れたマグだけが収納家具へ移り、食卓にあった別のマグがその場に残ることを回帰テストで確認した。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全212試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.53% / 99.76%。ユニットテスト35件が通過した。比較結果と RGB は [results/household-assets-expansion/](benchmarks/eb_alfred_omniverse/results/household-assets-expansion/) に保存した。

## 2026-12-17 冷却・加熱・収納を含む20試行追加

- 固定セットを公式300試行のうち232試行、56フロアに拡張した。FloorPlan2・26・303・309 を追加し、既存の FloorPlan415 にはソープボトル収納用の配置を追加した。新しい5軌跡は `long_horizon[6]`・`[26]`、`spatial[4]`、`visual_appearance[2]`・`[43]`。
- 別の15試行は検証済みの配置と行動列を再利用した。対象は `common_sense[30]`・`[39]`、`complex_instruction[8]`・`[15]`・`[23]`・`[27]`・`[30]`・`[40]`・`[41]`・`[42]`、`long_horizon[36]`・`[48]`、`spatial[16]`・`[28]`、`visual_appearance[17]`。
- NVIDIA SimReady の既存ソープディスペンサーを採用した。ペン、マグ、布巾、卓上ランプ、食材、家電にも既存 USD を再利用した。FloorPlan415 では、1本目の収納後に引き出しを閉め、2本目を同じ引き出しに入れることを回帰テストで確認した。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全232試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.57% / 99.78%。ユニットテスト36件が通過した。比較結果と RGB は [results/storage-and-kitchen-expansion/](benchmarks/eb_alfred_omniverse/results/storage-and-kitchen-expansion/) に保存した。

## 2026-12-17 収納・照明・加熱冷却を含む20試行追加

- 固定セットを公式300試行のうち252試行、62フロアに拡張した。FloorPlan18・21・310・327・414・418 を追加し、既存 FloorPlan2・26・303 の別軌跡にも対応した。追加した9軌跡は `common_sense[48]`、`spatial[35]`、`visual_appearance[6]`・`[20]`・`[30]`・`[49]`、`long_horizon[11]`・`[12]`・`[42]`。
- 別の7試行では今回追加した軌跡の行動列を使用した。対象は `spatial[12]`・`[36]`、`visual_appearance[7]`・`[8]`・`[21]`、`long_horizon[41]`・`[45]`。従来のシーンと行動列も `complex_instruction[37]`・`[46]`、`long_horizon[37]`・`[43]` の4試行に再利用した。
- 食器、家具、家電、花瓶、鍵、ソープボトル、食材には既存 USD を再利用した。FloorPlan2 は公式環境で把持できるカウンター上の `Tomato_2` を切る。既存の流しのトマトを残し、切片1個を加熱して食卓用のカウンターに戻すことを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全252試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.60% / 99.80%。ユニットテスト37件が通過した。比較結果と RGB は [results/multi-room-expansion/](benchmarks/eb_alfred_omniverse/results/multi-room-expansion/) に保存した。

## 2026-12-17 食材の温度操作・引き出し収納・照明の20試行追加

- 固定セットを公式300試行のうち272試行、65フロアに拡張した。FloorPlan30・206・423 を追加し、FloorPlan18 の別軌跡に対応した。新しい7軌跡は `long_horizon[1]`・`[13]`・`[23]`・`[25]`、`spatial[23]`・`[29]`、`visual_appearance[37]`。
- 今回追加した再生列は `long_horizon[4]`・`[20]`・`[29]`・`[32]`・`[35]`・`[38]`・`[39]`、`spatial[24]`・`[25]`、`visual_appearance[27]`・`[28]` にも使用した。`visual_appearance[12]`・`[18]` は従来の配置と行動列を再利用した。
- 食材、家電、包丁、トイレットペーパー、照明、家具は既存 USD を再利用し、カードには従来と同じ簡易形状を用いた。FloorPlan423 では参照と同じ `Drawer_5` に収納する。FloorPlan18 では収納済みの包丁を再把持せず、2本目を同じ引き出しへ運ぶことを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全272試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行は SR / GC が 100% / 100%、全体は 99.63% / 99.82%。ユニットテスト38件が通過した。比較結果と RGB は [results/temperature-drawer-expansion/](benchmarks/eb_alfred_omniverse/results/temperature-drawer-expansion/) に保存した。

## 2026-12-17 冷蔵庫・収納・容器運搬の20試行追加

- 固定セットを公式300試行のうち292試行、70フロアへ拡張した。FloorPlan1・13・28・214・323 を追加し、12軌跡の初期配置に対応した。
- 追加分は `common_sense[23]`・`[47]`、`complex_instruction[26]`、`long_horizon[8]`・`[10]`・`[15]`・`[28]`・`[34]`・`[47]`・`[49]`、`spatial[31]`・`[39]`、`visual_appearance[3]`・`[11]`・`[14]`・`[19]`・`[25]`・`[26]`・`[41]`・`[42]`。
- 既存の家電・収納家具・調理器具・箱・リモコン・食材の USD を再利用した。金庫とカードには簡易形状を使用した。FloorPlan1 では、同じレタスから切り出した2個だけを冷蔵庫へ運び、残り5個がカウンターに留まることを回帰テストで確認した。
- Isaac Sim 5.1.0 を GPU 2、シード 0、384×384 で実行した。スタブと Isaac Sim の全292試行で公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加20試行の SR / GC は 100% / 100%、全体は 99.66% / 99.83%。ユニットテスト39件が通過した。比較結果、RGB、使用アセット一覧は [results/final-trajectory-expansion/](benchmarks/eb_alfred_omniverse/results/final-trajectory-expansion/) に保存した。

## 2026-12-17 固定セットの残り8試行を移植

- 公式6サブセットの全300試行、計73フロアを固定セットに登録した。追加試行は `long_horizon[31]`、`spatial[2]`・`[19]`・`[34]`・`[37]`・`[42]`、`visual_appearance[9]`・`[39]`。FloorPlan203・216・426 を追加した。
- オットマンと胸像には NVIDIA Residential の既存 USD、バット、コーヒーメーカー、ラバーカップ、テニスラケット、ティッシュ箱には Grab3D の CC0 USDZ を使った。食材、家電、家具、照明には従来のアセットを再利用した。[NVIDIA Residential](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html#residential-assets-pack) · [Grab3D の利用条件](https://grab3d.com/about/)
- FloorPlan26 の初期 GC 1/3、マグを取り出した時点の GC 0、同じマグを洗ってコーヒーメーカーに戻した時点の成功を回帰テストに追加した。
- スタブと Isaac Sim 5.1.0（GPU 2、シード 0、384×384）の全300試行で、公式 AI2-THOR と初期 GC・行動応答・途中採点・終了理由が一致した。追加8試行はすべて成功し、全体の SR / GC は 99.67% / 99.83%。ユニットテスト40件が通過した。[比較結果と RGB](benchmarks/eb_alfred_omniverse/results/complete-fixed-suite/)

## 2026-12-17 全73フロアの既存アセット監査

- 公式300試行の130軌跡と全73フロアを精査した。簡易形状5カテゴリ（カウンター、カード、タオル掛け、金庫、テレビ台）と独自モデル7カテゴリ（浴槽、CD、引き出し、レタス、新聞、リモコン、腕時計）を公開アセットに置き換えた。
- カウンターは既存の家具の上に載る場合は天板のみを使い、単体の場合は収納付きモデルの上端を元の配置高さに合わせる。金庫は元のヒンジで開閉し、CD、引き出し、タオル掛けは必要な部分を取り出して使用した。[Grab3D](https://grab3d.com/about/) · [Mint のカード](https://mint.gg/free-3d-models/plastic-credit-card) · [Quaternius のタオル掛け](https://poly.pizza/m/8R9fXwL11r)
- リンゴ、パン、レタス、トマトの切断後の外観を既存モデルに置き換えた。ジャガイモの切片には SimReady のジャガイモを寸法調整して使う。[Mint のリンゴ](https://mint.gg/free-3d-models/apple-slice-wedge) · [Quaternius Ultimate Food Pack](https://quaternius.com/packs/ultimatefood.html)
- Isaac Sim 5.1.0（GPU 2、シード 0、384×384）で全300試行を照合した。並列実行で描画待ちがタイムアウトした3試行は単独実行で完了した。全試行で初期 GC・行動応答・途中採点・終了理由が公式 AI2-THOR と一致し、SR / GC は 99.67% / 99.83%。アセットパックを指定した全試行で、初期配置の全オブジェクトに描画モデルが割り当てられた。ユニットテスト42件が通過し、全73フロアとスモーク用キッチンの RGB を保存した。[使用アセット一覧、RGB、比較結果](benchmarks/eb_alfred_omniverse/results/floor-plan-asset-audit/)

## 2026-12-17 Phase 5 の再監査と配置・収納の照合

- 全73フロアを再点検した。支持家具のない流しを既存の収納付きシンク・洗面台に置き換え、戸棚は既存モデルのヒンジ付き扉を使用した。収納棚、小物の同梱代替モデル、トイレットペーパーにも既存モデルを用いた。[Grab3D のキッチンシンク](https://grab3d.com/models/furniture/kitchen-sink/) · [洗面台](https://grab3d.com/models/furniture/bathroom-sink/) · [戸棚](https://grab3d.com/models/furniture/kitchen-cabinet/)
- 公式環境から代表7試行の配置後の姿勢と収納先を取得した。描画メッシュの中心線を調べ、FloorPlan414 のラバーカップを中段のない戸棚に配置して約19 cmの上方余裕を確保した。代表ケースのシンク・便器で、配置直後の底面と描画面の差を約1～4 mmに調整した。冷蔵庫の棚やコーヒーメーカーには描画面と論理配置の高さの差が残る。
- Isaac Sim 5.1.0（GPU 2、256×256、シード0、4並列）で公式6サブセット各50試行を再生した。全300試行で公式 AI2-THOR の行動応答・途中採点・終了理由と一致し、SR 99.67%、GC 99.83%。配置・落下482操作の成否も一致した。軸平行プロキシでは、水平のはみ出し46件と同じ容器内の物体同士の重なり84件を検出した。描画の起動を除く試行時間は中央値2.68秒、95パーセンタイル6.35秒だった。[評価ログ、配置監査、RGB](benchmarks/eb_alfred_omniverse/results/placement-and-asset-reaudit/)

## 2026-12-17 Phase 6 の固定台座ロボット派生トラック

- NVIDIA の Franka Panda USD、平行グリッパ、RMPflow を用いた PhysX 派生環境を追加した。石けんの把持、持ち上げ、運搬、配置、落下を高位命令から実行する。両指の接触と保持、禁止接触、配置後の静止と目標区画への収まりを計測する。[NVIDIA の Franka USD](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)
- GPU 2 で通常の往路・復路と障害物負例を各2回実行した。通常4試行はすべて成功し、障害物が目標を塞ぐ2試行では降下を拒否した。試行ログと RGB は互換性評価とは別に保存した。ユニットテスト46件が通過した。[物理ロボット結果](benchmarks/eb_alfred_omniverse/results/physical-robot-phase6/)

## 2026-12-17 外部パックなしで使える既存アセットを全フロアに拡張

- 公式固定セットの73フロア・130軌跡を再監査した。外部の NVIDIA パックを指定しない場合に簡易形状へ落ちていた冷蔵庫、電子レンジ、机、ソファ、食器、食材などに既存モデルを同梱し、48カテゴリを補完した。NVIDIA パックが利用できる場合は、タンク付き便器を除いて既存の参照優先順位を維持する。[同梱モデルの出典](benchmarks/eb_alfred_omniverse/isaac_sim/props/fallback/README.md)
- 全浴室の便器を Grab3D のタンク付きモデルに差し替え、タンクのふたへ配置する。代表シーンで紙ロール・ティッシュ箱と描画メッシュの支持面との差を4.5 mm以内と確認した。同梱の冷蔵庫、電子レンジ、戸棚では、扉が開き閉じた位置に戻ることを確認した。
- 外部アセットパックを指定せずに、Isaac Sim 5.1.0（GPU 2、256×256、シード0）で公式全300試行を再生した。全試行で初期配置の全オブジェクトに描画アセットが割り当てられた。初期 GC、行動応答、途中採点、終了理由は公式 AI2-THOR と一致し、SR 99.67%、GC 99.83%。ユニットテスト48件が通過し、全73フロアの RGB を保存した。[試行別の使用アセット、RGB、比較結果](benchmarks/eb_alfred_omniverse/results/bundled-asset-audit/)

## 2026-12-18 EmbodiedBench 評価ランナーとの接続

- EmbodiedBench-AIST の `embodiedbench.main` に `env=eb-alf-omniverse` を追加するインストーラーを実装した。既存の Python 3.9 の VLMPlanner と Isaac Sim 5.1.0 の Python 3.11 を別プロセスで接続する。公式の固定セット300試行、公式プロンプトと few-shot 例、RGB・行動 ID・フィードバックの交換、複数行動計画と失敗時の再計画、SR/GC・モデル応答・トークン使用量の保存に対応した。
- このマシンの `/home/ugai/AOI/EmbodiedBench-AIST` に登録し、公式データと既存 NVIDIA アセット3パックを `/home/ugai/.local/share/eb-alfred-omniverse/` に保存した。既定の GPU は2、seed は0、RGB は500×500。起動時の外部 USD 材質コンパイルを考慮し、描画安定待ちの上限を120秒に延長した。
- 模擬 Chat Completions API を用いた実機統合テストで、`base[0]` のおたま洗浄試行が10行動で成功し、SR/GC = 1/1。500×500 RGB が API リクエストに含まれ、モデル名 `gpt-5.6-luna` が送信された。初回の256×256・外部アセット試行では描画安定待ちタイムアウトを観測した。ユニットテストは50件成功。モデル一覧 API でも `gpt-5.6-luna` が利用可能であることを確認した。
- 実 API でも `env=eb-alf-omniverse model_name=gpt-5.6-luna exp_name=baseline eval_sets=[base] +selected_indexes=[0] n_shots=0` を実行した。GPU 2、seed 0、500×500 RGB で全30行動を完走し、API 応答とシミュレーターの終了、集計ファイルを確認した。試行結果は SR=0、GC=1/3（step_limit）。結果は `benchmarks/eb_alfred_omniverse/results/embodiedbench/live-8it6lysk/` に保存した。公式300試行の GPT 評価は未実施。

## 2026-12-18 GPT-6-luna 接続・評価

- モデル API で `gpt-6-luna` を確認した。従来の `max_tokens` が HTTP 400 で拒否されたため、EmbodiedBench-AIST の `embodiedbench/planner/remote_model.py` の GPT-6 系にも GPT-5 系と同じ `max_completion_tokens` と温度引数の省略を適用した。
- GPT-5.6-luna と同じ条件（公式 `base[0]`、FloorPlan4、GPU 2、seed 0、500×500 RGB、`n_shots=0`）で実評価を完了した。7行動後に空の計画を返して終了し、SR=0、GC=1/3。API と環境の例外はなく、ユニットテスト50件が成功した。結果は `benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-kfzzf185/` に保存した。

## 2026-12-18 GPT-6-luna base 50試行

- `model_name=gpt-6-luna exp_name=baseline eval_sets=[base]` で公式 base 全50試行の実評価を開始した（GPU 2、seed 0、500×500 RGB、few-shot 10、down_sample_ratio=1）。出力先は `benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-k0ddavo1/`。
- 50試行すべてを完了し、固定セットとのタスク ID・repeat_idx の照合で欠落と重複がないことを確認した。SR 88.00%（成功44/50）、GC 90.67%、平均8.4行動。例外0件、API 69回、入力417,783トークン、出力51,791トークン、実行時間約10分56秒。失敗したのは base[19,25,34,37,44,48] で、5件が空の計画による終了、1件が30行動上限に到達した。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-k0ddavo1/summary.json)

## 2026-12-18 GPT-6-luna base 失敗分析

- 失敗6試行の指示、モデル計画、行動応答、RGB、固定参照行動列を照合した。対象カテゴリの解釈違いが5件、同一鍵の再取得が1件。公式コードの AI2-THOR に生成済み行動列を再生し、全6試行の最終 SR/GC と終了理由が移植版と一致した。base[44] は500×500の初期化が停止したため300×300で再生した。
- 自由行動での互換性差として、base[25] の Pen と base[34] の Pan の探索成否、base[37] の Cup への追加収納時の拒否・保持状態を確認した。元の50試行の成績は保持した。[失敗分析と改善優先順位](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_base_failure_analysis.md)

## 2026-12-18 全フロアプランの簡易アセット棚卸し

- 73フロア、130軌跡、300試行の初期物体4,423件を既存の描画監査と照合し、現在の外部パックあり・なしの USD 参照選択も確認した。未割当の初期描画モデル0件。ローポリゴンの既存モデル・切片の近似として6カテゴリ（タオル掛け、パン・レタス・トマト・リンゴ・ジャガイモの切片）が23フロアに残る。全フロア別一覧と物体 ID・モデル出典の CSV を保存した。[棚卸し結果](benchmarks/eb_alfred_omniverse/docs/simplified_asset_inventory.md)

## 2026-12-18 タオル掛けの既存アセット調査

- 取得済み NVIDIA SimReady・Residential・Furniture & Misc の検索と SimReady の3,285モデルの名称索引を確認し、壁付けタオルバーに該当する専用モデルを確認できなかった。外部候補として Sweet Home 3D の Andrew Kator & Jennifer Legaz 製 Towel-rack を取得した。OBJ は3,164頂点・3,014面、タオルを含まないバーおよび支持部の2オブジェクトで、CC BY 3.0 US の帰属表示を条件に改変・再配布可能。FloorPlan408・419 の置き換え候補とした。[配布ページ](https://www.sweethome3d.com/free-3d-models/)・[取得ファイル](benchmarks/eb_alfred_omniverse/results/towel-rack-search/katorlegaz-towel-rack.zip)
- Innerscene の CC0 クローム製タオルバーも候補として発見したが、直接の取得試行ではモデルの代わりにダウンロード制限の通知が返された。現時点は候補調査までで、シーンへの反映は実施していない。

## 2026-12-18 タオル掛けの置き換え

- Andrew Kator & Jennifer Legaz の壁付け Towel-rack（CC BY 3.0 US、3,014面）を Isaac Sim 5.1 Asset Converter で USD に変換し、出典・原本・ライセンスとともに同梱した。FloorPlan408・419 では取付部を浴室の壁面に合わせ、独立したタオルの位置をバーに合わせた。[モデル出典](benchmarks/eb_alfred_omniverse/isaac_sim/props/katorlegaz_towel_rack/README.md)
- GPU 2、500×500 RGB、既存3パック指定で両フロアの全10固定試行を再生し、SR/GC=1/1、例外0件。初期 GC、行動応答、途中採点、終了理由は前回の参照照合済みの結果と一致した。ユニットテスト50件成功。簡易・近似アセット一覧からタオル掛けを除外し、残り5カテゴリ・21フロアとした。[描画・集計](benchmarks/eb_alfred_omniverse/results/towel-rack-replacement/)

## 2026-12-18 切断食材5カテゴリの外観改善と次の改善案

- レタスは Grab3D の元モデルの連結成分から外葉を分離した。トマト、パン、リンゴ、ジャガイモは NVIDIA SimReady の元メッシュを2平面でクリップし、元の外皮 UV・テクスチャを維持した切片を作成した。断面には CC0 写真をテクスチャとして使用し、すべてのモデルを USD として同梱した。隣接する切片の描画上の間隔を調整し、既存の論理切片数・採点・衝突プロキシを維持した。[モデルの出典と加工方法](benchmarks/eb_alfred_omniverse/isaac_sim/props/derived_food_slices/README.md)
- GPU 2、500×500 RGB で5種類の切断後の画像を取得した。該当する公式固定67試行すべてで、参照照合済みの旧ログと初期GC、行動応答、途中採点、最終SR/GC・終了理由が一致した。SR=98.51%（66/67）、GC=99.25%、例外0件。既知のトマトの1件は旧環境と同じ部分達成で終了した。初回の描画プレビューではトマト切断時の描画安定待ちがタイムアウトしたが、別プロセスでの再描画と食材別の全67試行は完了した。ユニットテスト51件成功。[集計・RGB](benchmarks/eb_alfred_omniverse/results/food-slice-improvement/)
- [食材以外の品質改善案](benchmarks/eb_alfred_omniverse/docs/asset_quality_improvement_plan.md) に、物体集合・カテゴリの視覚的識別性、収納・接触判定、壁・床・家具配置と視点の改善候補を優先順位付きで整理した。NVIDIA SimReady の島型家具・カート・シンク下収納などの既存モデル候補も記録した。

## 2026-12-18 食材以外の品質改善

- 公式 AI2-THOR の固定セット130軌跡・全73フロアの初期 RGB、物体 ID・カテゴリ・親容器・姿勢・到達可能位置を取得した。参照メタデータの物体総数は8,458件（構造部品を含む）。公式データから不足カテゴリを抽出し、既存の著作物・アセットパックを使って2,051個の非食材を補完した。既存の物体個体をアンカーに座標を整合させ、床・支持面・壁への配置候補に収まる物体を選んだ。実行時に目標カテゴリや参照行動列を使わず、軌跡 ID に対応した固定の補完データを読み込む。
- FloorPlan311 に Pen とテレビ、FloorPlan24 に Pan 2個を追加した。FloorPlan23 は公式 RGB にある椅子付き食卓を採用した。FloorPlan401 には NVIDIA SimReady の金属製キャスター付きカートと Grab3D の白い棚を使用し、既存モデルから工具用パネル・棚の装飾物を除いた。FloorPlan202 の鍵4個の公式別名順を明示した。新規モデルの出典・ライセンスは [reference_inventory](benchmarks/eb_alfred_omniverse/isaac_sim/props/reference_inventory/) に記録した。
- 実メッシュの中心線測定結果から、カートの支持面、ジョウロの底、Dresser 上のテレビ、コンロ上のフライパン、Cup の内底の高さを調整した。Cup/Mug に細長い食器・文房具を縦に収納し、FloorPlan23 の Cup に2個目を入れる場合の拒否と再試行後の落下を再現した。支持面の空き位置を探索することで、固定482回の配置操作に対する代理形状の重なりを、補完直後の207回から34回に減らした（従来の監査は84回）。横方向のはみ出しは従来46回から11回に減少し、全482回の配置応答は公式と一致した。
- 参照到達可能範囲をアンカーに合わせて全73フロアの床・壁寸法を設定し、手前と反対側の壁、天井、室内照明を追加した。既存の床・壁テクスチャを再利用した。公式の開口部、全静的構造、視点の完全再現は引き続き差分が残る。
- CPU 固定300試行は初期 GC、行動応答、途中採点、終了理由が以前の照合済み結果と一致し、SR=99.67%、GC=99.83%。ユニットテスト53件成功。既存の失敗6試行の生成行動再生では、Pen/Pan の探索成否と Cup の追加収納時の応答が公式と一致した。細部のメッセージ差は2件残った。[物体差分、配置監査、RGB、評価結果](benchmarks/eb_alfred_omniverse/results/nonfood-quality-improvement/)

- 最終版のIsaac Sim 5.1.0（GPU 2、500×500、seed 0）固定300試行を完了した。公式 AI2-THOR との全300件の照合が一致し、SR=99.67%、GC=99.83%、例外0件。全9,129件の初期物体に描画アセットを割り当て、全73フロアの対照画像と対象操作のRGBを保存した。[最終集計・RGB](benchmarks/eb_alfred_omniverse/results/nonfood-quality-improvement/verified/)
- GPT-6-luna の前回失敗したbase 6件を公式・改善版で同条件（10-shot、seed 0、5件500×500、base[44]のみ公式初期化停止により両環境300×300）で自由評価した。SR は両環境33.33%、GC は公式44.44%・改善版47.22%（改善前の同6件は SR=0%、GC=22.22%）。FloorPlan401・311（カート、Dresser）が成功に改善し、鍵の2個取得は公式のみ成功した。base全50件での改善後の自由評価は未実施。個別の結果と残る課題を [品質改善計画・実施結果](benchmarks/eb_alfred_omniverse/docs/asset_quality_improvement_plan.md) に記録した。[自由評価比較](benchmarks/eb_alfred_omniverse/results/nonfood-quality-improvement/gpt6-comparison.json)

## 2026-12-18 個体数・収納部・開口部・初期カメラの再改善

- 公式の130軌跡の初期スナップショットと前回の物体 ID 対応表を使用し、既存モデルが配置されていた物体の追加個体も含めて補完した。4,397個の状態レコードを追加し、軌跡単位の合計は4,047個から8,444個になった。公式8,458個に対するカテゴリ別不足数（個体数の差の正部分）は4,644から635へ減少した。既存カウンターの支持部や追加引き出し本体を含むため、カテゴリ別過剰数621件は残る。[カテゴリ別集計](benchmarks/eb_alfred_omniverse/results/reference-layout-refinement/category-counts.csv)
- Grab3D の元モデルを加工した引き出し本体380件に独立して開閉可能な引き出しを組み合わせ、Drawer を26件から587件、Cabinet を97件から921件に増やした。コンロの4口レンジ・ノブ、棚の段、流しの外枠と盆を既存モデルの部品に対応付けた。卵、絵画、ポスター、シャワー扉やガラスも既存アセットで追加した。[素材と加工の出典](benchmarks/eb_alfred_omniverse/isaac_sim/props/reference_inventory/README.md)
- Cabinet、Drawer、Fridge、Microwave の実メッシュ中心線を測定し、収納物の高さと使用可能な棚面を補正した。複数段を持つ容器では空きと上方余裕を持つ棚面を選択する。固定482回の配置操作は全件公式応答と一致した。横方向のはみ出し8回、収納内高さ超過0回、代理支持面の高さ差0回、兄弟物体の重なり42回。[配置監査](benchmarks/eb_alfred_omniverse/results/reference-layout-refinement/placement-audit-final.json)
- 63フロアの公式 Window 全193個（130軌跡単位）に位置・向きを設定し、テクスチャ付き壁メッシュに矩形開口を設けた。公式メタデータの分離型シャワーには、既存のシャワー本体・独立した開閉扉8件・固定ガラス4件を配置した。公式の室内出入口の座標と実際の壁ポリゴンはメタデータから取得できていない。
- 公式エージェントの初期水平位置・向き・カメラ俯角をアンカー座標変換で反映した。公式環境でカメラ高差0.675m・画角60度を確認し、移植版の初期カメラに適用した。移植版座標系に変換した公式位置との水平差の中央値は2.27mから0m、平均0.099m。98軌跡で変換後の座標と一致し、32軌跡は壁や家具との衝突回避位置を使用した。
- CPU固定300試行の初期GC・行動応答・途中採点・終了理由は前回の照合済み結果とすべて一致した。SR=99.67%、GC=99.83%、ユニットテスト54件成功。最終版のGPU 2、500×500 RGBでの固定セット再検証を実施中。

- 最終版のIsaac Sim 5.1.0（GPU 2、500×500 RGB、seed 0）で全300試行を再生した。並列実行の1プロセスで描画の安定待ちが長引いたため、未完了8試行を新しいプロセスで実行した。最終300件すべてで公式の初期GC、行動応答、途中採点、終了理由が一致し、SR=99.67%、GC=99.83%、例外0件。19,703件の初期物体に描画アセットを対応付けた（そのうち1,299件は既存モデルの部分形状を共有する構成部品）。全73フロアの比較RGBと収納・開口部の診断RGBを保存した。[固定評価](benchmarks/eb_alfred_omniverse/results/reference-layout-refinement/verified/)・[診断画像](benchmarks/eb_alfred_omniverse/results/reference-layout-refinement/details/)

## 2026-12-18 不足個体・室内出入口・収納物の追加改善

- 公式130軌跡の初期物体を再照合し、既存の公開モデルを用いた574レコード（うち扉・枠147件、共有モデル部品16件）を追加した。公式カテゴリ別の不足は635個から214個へ減少した。公式 Unity シーンのメッシュ・コライダー計測で、3,315件の名前付き物体の寸法を取得した。[残存不足一覧](benchmarks/eb_alfred_omniverse/results/reference-completion/remaining-objects.csv)
- AI2-THOR のローカル Unity シーンから70フロアの97箇所の出入口を検出した（実際の扉・枠メッシュ81、壁断面による推定16）。既存の CC0 扉・枠アセットと壁開口を130軌跡の174箇所に適用した。窓193件を保持した。矩形室内への投影差の中央値0.981m、最大2.847mが残る。公式座標の根拠と変換結果を記録した。[出入口一覧](benchmarks/eb_alfred_omniverse/results/reference-completion/entrance-positions.csv)
- 支持面の実寸を踏まえ、トイレのタンク上面・便座蓋への配置、補完物の空き領域探索、薄い物体の積み重ねを調整した。公式482回の配置操作の応答は全件一致し、重なり42→14件、横方向はみ出し8→6件、収納内高さ超過・支持面隙間0件。ユニットテスト55件成功。[配置監査](benchmarks/eb_alfred_omniverse/results/reference-completion/placement-audit.json)・[実施詳細](benchmarks/eb_alfred_omniverse/docs/asset_quality_improvement_plan.md#物体不足出入口収納物の追加改善)
- 出入口の内側0.46mの代理領域を監査したところ、174箇所中59箇所は初期物体と重ならず、115箇所は既存家具等との重なりが残った。公式の壁・家具配置を再構成する際の残存課題として、[入口前の代理形状監査](benchmarks/eb_alfred_omniverse/results/reference-completion/entrance-clearance.json)に記録した。
- 最終版のIsaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で公式固定300試行を再生し、全300件の初期GC・行動応答・途中採点・終了理由が公式と一致した。SR=99.67%、GC=99.83%、例外0件。描画アセットの割当は初期物体21,058/21,058件、うち共有メッシュ部品1,322件。補完データ・監査JSONの再生成一致を確認した。[全73フロア比較RGB](benchmarks/eb_alfred_omniverse/results/reference-completion/verified/all-floor-comparison.jpg)・[公式固定評価照合](benchmarks/eb_alfred_omniverse/results/reference-completion/verified/reference-comparison.json)

## 2026-12-18 残存不足214個の追加と室内出入口の干渉解消

- 残存していた公式カテゴリ不足214個を47フロア、86軌跡に全件追加した。既存公開モデルのカウンター・サイドテーブル等60レコードも支持面として追加し、130軌跡の初期物体は9,292レコードとなった。公式親カテゴリを持つ189個中135個は同じカテゴリに、残り54個は空いている代替支持面または床面に配置した。[復元個体一覧](benchmarks/eb_alfred_omniverse/results/reference-finished/restored-objects.csv)
- 公式Unityの測定壁区間を利用して28フロアの48箇所を間仕切り開口として再構成した。その他の入口は室内外周壁面を調整し、公式変換位置との水平差の中央値0.981→0.643m、平均0.997→0.772m、最大2.847→2.229m。全174箇所の入口前の物体干渉を115→0件に削減し、扉枠相当領域の残存干渉21件も窓・壁付け家具等の微調整で全件解消した。窓開口193箇所を保持した。室内床面積の拡大率は中央値1.116倍、最大1.959倍である。[出入口位置](benchmarks/eb_alfred_omniverse/results/reference-finished/entrance-positions.csv)・[干渉監査](benchmarks/eb_alfred_omniverse/results/reference-finished/entrance-clearance.json)
- CPU固定300試行の公式照合は全件一致。公式配置操作482件の成否一致、横方向はみ出し6件、開放面の物体同士の重なり14件、閉じた収納内高さ超過・支持面隙間0件を維持した。ユニットテスト56件成功。GPU 2で全300試行を再生し、扉枠の追加調整を行った21軌跡の50試行と比較画像用の代表2試行を最終データで追加再生した。全300試行の公式照合に成功し、SR=99.67%、GC=99.83%、例外0件。描画アセットは初期物体21,700/21,700件に割り当てた。補完データと監査JSONの再生成一致を確認した。[全73フロア比較RGB](benchmarks/eb_alfred_omniverse/results/reference-finished/verified/all-floor-comparison.jpg)・[公式固定評価照合](benchmarks/eb_alfred_omniverse/results/reference-finished/verified/reference-comparison.json)。[詳細](benchmarks/eb_alfred_omniverse/docs/asset_quality_improvement_plan.md#残存不足の全補完と出入口の干渉解消)

## 2026-12-18 出入口の1.5m超の位置誤差と収納先54件の追加修正

- 公式座標の移植版変換位置から1.5mを超えていた23箇所（14フロア・23軌跡）を再配置した。測定壁面の向きと寸法に沿って間仕切りを調整し、必要な家具・収納物・構成部品をまとめて移動した。FloorPlan203では同型の出入口の公式位置への割当を修正した。全174出入口で位置誤差1.5m超0件、中央値0.621m・平均0.648m・最大1.478m。入口前・扉枠の代理形状の物体干渉0件を維持した。[全174出入口の位置差](benchmarks/eb_alfred_omniverse/results/entrance-position-repair/entrance-positions.csv)・[最終干渉監査](benchmarks/eb_alfred_omniverse/results/entrance-position-repair/final-clearance.json)
- 公式の収納先カテゴリが異なっていた54個（38軌跡）を全件修正した。調理器具29件は既存五徳21件・追加の既存CC0携帯コンロ8件を利用した。引き出し内の横倒し収納、家具の支持面再配置、12件の追加支持家具、FloorPlan412の実測寸法に合わせたシンク照明、浴槽カーテン・窓カーテン・TV台の公式部品関係を復元した。公式親カテゴリを持つ追加物体189/189件でカテゴリが一致した。不足カテゴリ0個、初期物体9,312レコード。[収納先修正一覧](benchmarks/eb_alfred_omniverse/results/storage-repair/corrected-receptacles.csv)・[最終監査](benchmarks/eb_alfred_omniverse/results/storage-repair/final-inventory.json)
- CPU固定300試行は全件公式照合一致、公式配置操作482/482件一致、開放面の重なり14件、水平はみ出し6件、閉じた収納内高さ超過・支持面隙間0件を維持した。ユニットテスト58件成功。GPU 2、500×500 RGB、seed 0で最終300試行を再検証した。全300件公式照合一致、SR=99.67%、GC=99.83%、例外0件、初期描画アセット21,743/21,743件割当済み。両方の補正データ・監査JSONの再生成一致を確認した。[全73フロア比較RGB](benchmarks/eb_alfred_omniverse/results/storage-repair/verified/all-floor-comparison.jpg)・[公式固定評価照合](benchmarks/eb_alfred_omniverse/results/storage-repair/verified/reference-comparison.json)。

## 2026-12-18 出入口の位置誤差0.8m超の修正

- 全174出入口のうち位置誤差0.8mを超えていた33フロア・61軌跡の73箇所を再配置した。公式座標変換と測定壁面の向き・開口寸法を維持し、間仕切りと外周開口の候補探索、家具と収納物の一体移動を行った。位置誤差0.8m超73→0箇所、中央値0.621→0.352m、平均0.648→0.366m、最大1.478→0.788m。入口前・扉枠の代理形状干渉0件、窓開口193件、公式カテゴリ不足0件、追加物体の公式収納先カテゴリ189/189件の一致を維持した。初期カメラへの新たな物体の重なりは0件。475個の非出入口物体を移動し、最大移動量はFloorPlan309のベッドと収納物の2.592mであった。[位置誤差一覧](benchmarks/eb_alfred_omniverse/results/entrance-alignment/entrance-positions.csv)・[最終監査](benchmarks/eb_alfred_omniverse/results/entrance-alignment/final-clearance.json)
- CPU固定300試行は全件公式照合一致。GPU 2で初回の修正データによる全300試行を再生し、家具の移動量を追加調整した3軌跡の9試行を最終配置で追加再生した。全300件で公式の初期GC・行動応答・途中採点・終了理由が一致し、SR=99.67%、GC=99.83%、例外0件。配置482回の成否一致、初期描画アセット21,743/21,743件割当済み、ユニットテスト58件成功。[全73フロア比較RGB](benchmarks/eb_alfred_omniverse/results/entrance-alignment/verified/all-floor-comparison.jpg)・[公式固定評価照合](benchmarks/eb_alfred_omniverse/results/entrance-alignment/verified/reference-comparison.json)。[詳細](benchmarks/eb_alfred_omniverse/docs/asset_quality_improvement_plan.md#出入口の位置誤差を08m以下に調整)

## 2026-12-18 READMEのキッチンRGB更新

- 最新の室内・収納配置を適用したFloorPlan28（`trial_T20190906_195919_700947`）をIsaac Sim 5.1.0、GPU 2、768×768 RGBで描画し、READMEの `kitchen_rgb.png` を更新した。撮影位置 `(-1.57, 1.83, 1.72)`、注視点 `(0.62, -0.25, 0.90)`、画角72度の室内確認用視点を使用した。

## 2026-12-18 GPT-6-luna base 50試行の再評価

- 最新の出入口0.8m以下・収納先修正版を、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[base]` から、公式base 50試行、GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0、few-shot 10件で実行した。前回と同じ50件のタスクIDであることを確認した。
- SR=82.00%（41/50）、GC=86.33%、平均行動数9.30、システム例外0件。終了理由は成功41件、モデル終了8件、行動上限1件。前回のSR88.00%、GC90.67%からそれぞれ6.00、4.34ポイント低下した。モデル評価は1回の実行結果であり、固定参照行動の互換性照合とは区別する。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/planner.jsonl)

## 2026-12-18 GPT-6-luna 最新base 50試行の失敗分析

- 失敗9件の生成行動列を公式AI2-THORで再生し、移植版の個体ID・状態遷移・採点・RGBを照合した。base[41, 45]は同じ18行動で公式成功・移植版失敗となり、洗浄前後のスポンジの取得個体の差を特定した。残り7件は公式でも失敗した。base[34, 37, 46]では配置応答や探索別名の差も確認した。公式再生の2件は500×500でタイムアウトしたため300×300で完了した。
- 前回の生成50行動列を現在のStubBackendで再生し、全50件のSR・GCが前回と一致した（SR88.00%、GC90.67%）。6件の1行動置換診断で全件成功し、今回の失敗9件の公式固定行動列は両環境で成功した。base50の初期探索別名には公式にない106個および不足27個が存在した。
- 個別原因・診断結果・優先改善項目を[失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_latest_base_failure_analysis.md)にまとめ、[照合ログとRGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/)を保存した。今回は分析を実施し、実行実装や評価条件の変更は行っていない。

## 2026-12-18 環境の行動処理・探索別名・観測の互換性修正

- 公式130軌跡の初期物体ID・収納対応から探索別名を再構成し、追加探索・開閉行動の内容と順序を130/130軌跡で一致させた。base50の余分な探索別名106件・不足27件を解消した。Cabinet、Mug、Boxの収納・開閉属性も補正した。探索失敗後に配置を試みる場合は公式と同様に失敗応答を返し、手持ちを保持する。
- FloorPlan427の浴槽内配置の基準位置を調整し、同一の生成行動列でbase[41,45]が18行動目に成功した。FloorPlan24ではPanの初期収納先を修正し、空き領域のないCounterTopと参照再生で拒否されたFridgeへの配置を再現した。FloorPlan3は間仕切りの奥の照明とMicrowave探索距離を改善し、平均グレー値10.4→41.45/255とした。
- StubBackendで公式固定300試行の初期GC・全行動成否・メッセージ・途中GC・終了理由が全件従来の公式照合済み結果と一致（SR99.67%、GC99.83%）。ユニットテスト61件成功。失敗9件の生成行動列について公式再生と成否・メッセージ・GCが全件一致し、環境側の差があった5件はIsaac Sim 5.1.0、GPU 2、500×500、seed 0でも全件一致した。最新の生成50行動列の再生はSR84%、GC87.00%（2件改善、1件別名修正で失敗）。base[36]の追加公式再生はSR=0、GC=1/3で修正後と一致し、Sink探索の成否差1件が残ることを確認した。閉じた収納内の取得優先度・開閉済み容器の応答も修正した。モデルの自由再評価は未実施。[修正内容・検証](benchmarks/eb_alfred_omniverse/docs/environment_compatibility_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/environment-compatibility/)

## 2026-12-18 試行36のシンク探索の可視性修正

- FloorPlan405の公式シンク本体とSinkBasinを別個の探索候補として扱った。公式300×300、500×500の探索プローブでは、本体を選んだ場合は各100視点の全てでメタデータの可視性が偽（画像内検出は存在）、内側を選んだ場合は成功した。失敗したCloth探索後は公式身体位置から本体が5.0mm近く、固定行動の浴槽探索後は内側が2.9mm近いと確認した。
- 公式初期座標・38到達可能位置・俯角から参照探索位置を保持し、候補の可視性と距離により一般名Sinkの探索対象を決める処理を追加した。試行36の第6行動を含む15行動すべての成否・応答メッセージ・途中GCが公式と一致した。公式プローブ4組27行動も全応答一致。固定300試行は全件従来の公式照合結果と一致（SR99.67%、GC99.83%）、ユニットテスト62件成功。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で生成行動15件と固定行動11件を再生し、両方とも全応答・採点が公式と一致した（生成行動SR=0、GC=1/3、固定行動SR/GC=1/1）。参照ナビゲーション幾何は対象軌跡に適用した。[修正と検証](benchmarks/eb_alfred_omniverse/docs/sink_visibility_repair.md)・[公式・移植版照合ログ](benchmarks/eb_alfred_omniverse/results/sink-visibility-repair/)

## 2026-12-18 GPT-6-luna common_sense 50試行の自由評価

- 最新の行動互換性・シンク探索修正版を、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[common_sense]` で評価した。公式common_sense 50件・36フロア、GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0、few-shot 10件。公式の全50タスクID・順序が一致し、重複・欠落なし。
- SR=86.00%（43/50）、GC=88.67%、平均行動数9.38、実行例外0件、モデルAPI呼出80回、実行時間約13分53秒。失敗7件はcommon_sense[0,1,22,28,30,45,49]、うち6件がモデル終了、1件が30行動上限。モデル自由評価の1回の結果。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/planner.jsonl)・[観測RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/observations/)

## 2026-12-18 GPT-6-luna common_sense失敗7件の互換性分析

- 失敗7件の生成行動列を公式AI2-THORで再生し、全件で最終SR・GCが移植版と一致（全件失敗）。6件は500×500で完了し、common_sense[28]は500×500のタイムアウト後300×300で完了した。[0,1,28,45,49]の5件で計20行動の応答差を検出した。[28]は公式が20行動目に無効行動上限で終了。公式固定行動列は両環境の全7件でSR・GC=1を確認した。
- [0,1]はBowlの初期収納先の差が原因で、診断中に親容器を公式に合わせると全応答が一致した。[28]は満杯のStoveBurnerへの探索・配置の差（後続の取得と配置にも影響）、[45]はSoapBarの取得応答差に加え、シンク本体に収納した石鹸が水槽側の蛇口で洗浄されない不具合を確認した。診断で配置先を対応する水槽に変えるだけで、[45]の元の11行動がSR・GC=1になった。公式のシンク本体–水槽101対応のうちFloorPlan428の1組に誤対応が残っていた。
- [49]は棚内物体への探索でカメラが室外へ0.335m出た。全50件のカメラ監査では[39,49]の2件で10観測が室外となった。[30]は公式の透明な脚付きCupが移植版の不透明なカップであり、モデルが外観を理由にGlassbottleへ切り替えていた。[22]はテレビ台の探索名と初期観測の問題が関係する可能性を確認した。
- [失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_common_sense_failure_analysis.md)に個別要因と改善の優先順位を整理し、[公式照合ログ・個体追跡・診断RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/)を保存した。今回は分析を実施し、診断用インメモリ変更を本番実装に適用していない。

## 2026-12-18 common_senseで判明した環境互換性・描画の修正

- FloorPlan4・15のBowlの親容器を公式と一致させ、FloorPlan15ではCoffeeMachineの収納先も修正し支持面を拡張して新規干渉を解消した。FloorPlan428のシンク本体とBasinの対応および2つの蛇口の洗浄先を補正し、汎用Sinkからの洗浄を水槽に対して実行する仕様にした。照合可能な公式シンク・浴槽本体–Basin対応101/101組が一致。公式実機の追加プローブにより、閉じた便座蓋によるSoapBar選択順位の差を確認し修正した。
- FloorPlan24の4口のコンロを独立の容量1の支持面に分け、既存Grab3Dレンジから抽出したCooktopメッシュを使用した。占有バーナーの探索・配置拒否を再現した。FloorPlan326の公式AlarmClock取得が接触で拒否されることを実機確認し、測定した棚間隔と時計高さに基づく取得可否を設定した。室外探索位置の代替候補を選ぶ処理を追加し、common_sense全50件の室外観測10→0件とした。
- FloorPlan23のCupはGrab3DのCC0シャンパングラス塔から抽出した透明脚付きグラスへ変更し、内底位置を補正した。FloorPlan311・428・326の初期視点、FloorPlan24・4・15・326の照明を改善した。冷蔵庫開扉時の平均グレー値は約12→約56～59/255。[素材記録](benchmarks/eb_alfred_omniverse/isaac_sim/props/reference_inventory/CoupeGlass/README.md)
- common_senseの失敗7件の全生成行動列の公式応答差20件を解消し、採点・終了行動数も一致した。公式固定300試行の比較が全件一致（SR99.67%、GC99.83%）、ユニットテスト66件成功。GPU 2、500×500 RGBで失敗7件の生成・固定行動列の計14件を実行し、公式と全件一致。最終調整後の追加再生も実施した。生成50行動列のSR86%、GC88.67%は維持。モデルの自由再評価は未実施。[実装と検証](benchmarks/eb_alfred_omniverse/docs/common_sense_compatibility_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/common-sense-compatibility-repair/)

## 2026-12-18 GPT-6-luna complex_instruction 50試行の自由評価

- common_senseの互換性修正後の実装（コミット `190f426`）を、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[complex_instruction]` で評価した。公式complex_instruction 50件・37フロア、GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0、few-shot 10件。公式全50タスクIDと順序が一致し、重複・欠落なし。
- SR=80.00%（40/50）、GC=84.67%、平均行動数10.50、実行例外0件、モデルAPI呼出97回（全件HTTP 200）、実行時間約15分34秒。失敗10件はcomplex_instruction[4,7,9,19,25,32,34,36,37,48]、うち7件がモデル終了、3件が30行動上限。モデル自由評価の1回の結果。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/planner.jsonl)・[観測RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/observations/)

## 2026-12-18 GPT-6-luna complex_instruction失敗10件の互換性分析

- 失敗10件の生成行動列を公式AI2-THORで再生した。8件は500×500、試行34・36は500×500がタイムアウトしたため300×300で完了。全件で最終SR・GC・行動数・終了理由が一致し、公式でも全件失敗した。5件（4,7,9,19,32）の計9行動に差があり、うち1行動は応答の大文字小文字のみの差。公式固定行動列では両環境の全10件がSR・GC=1。試行36のSink探索失敗は公式と一致した。
- 試行9・32ではCD_2・Bowl_2探索後に別個体を取得する差を確認した。公式に比べて個体間隔がそれぞれ約0.528→0.247m、1.136→0.197mに縮小していた。接近方向のみのインメモリ変更で最初の取得個体を一致させ、試行32では途中GC差も解消した。試行4のSoapBottle取得・19のTowelHolderへの配置制約・32の余分なDeskにも差があった。試行34は公式でPanが冷蔵庫内、移植版では床に放下されており、応答一致後の状態差を確認した。
- 全50件の室外観測は0件、平均グレー値20/255未満は8枚（4試行）。試行7の2枚は冷蔵庫内部のカメラによる完全な黒画像で、GPU 2の500×500診断で接近方向を変えると平均0→約113/255に改善した。試行32はWatchの棚内照明が不足していた。試行19・25・32・37の目標関連家具の外観・姿勢、および試行48のソファ上の鍵の識別性にも改善余地を確認した。
- 個別の原因・診断結果・優先改善項目を[失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_complex_instruction_failure_analysis.md)に整理し、[公式照合ログ・個体追跡・診断RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/)を保存した。診断用変更はインメモリで行い、本番の評価実装には適用していない。

## 2026-12-19 complex_instructionで判明した環境互換性・観測修正

- FloorPlan422のSoapBottleの取得優先度、TowelHolderの収納種別制約、存在しないCoffeeTableの応答表記を公式に対応させた。FloorPlan304のCD間隔を0.247→0.525m、FloorPlan326のBowl間隔を0.197→1.137mに広げて探索・取得対象を一致させ、Watchの別名と余分なDeskを修正した。FloorPlan24の冷蔵庫再開扉後のPan放下は床から内部支持面（高さ0.039→1.214m、公式1.181m）に変わり、AppleもPan内に維持した。全失敗10件の生成行動列で公式との応答差9行動を解消し、Storage状態・取得個体も個別に照合した。
- FloorPlan4の余分な食卓を統合して間仕切りとの干渉を避けた。室内位置でも家具プロキシとのカメラ衝突検査を適用し、全50件575観測の家具内カメラ4→0件、室外0件。既存のCDの虹色テクスチャを復元して机を変更し、FloorPlan326の長机・空のBowl、311のテレビとテレビ台、23のNVIDIA SimReady Centralのアイランド、401のCC0ワイヤー式ワゴン、202の鍵とソファ座面を改善した。アセットの出典を各READMEに記録。初期収納物監査は問題94→83件（新規の支持・兄弟物体干渉なし）。冷蔵庫の開扉連動内灯も追加した。
- 公式固定300件の初期/途中GC・応答・終了理由が全件一致（SR99.67%、GC99.83%）。ユニットテスト71件成功。GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0で失敗10件の生成・固定行動列計20件と成功2件を再生し、全22件の期待応答・採点に一致。修正前の暗い8観測（平均グレー値0.0〜9.31/255）は40.33〜127.48/255に改善した。生成済みのcomplex_instruction全50件はSR80%、GC84.67%、common_sense全50件はSR86%、GC88.67%、base全50件はSR84%、GC87%を維持した。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/complex_instruction_compatibility_repair.md)・[最終検証ログとRGB](benchmarks/eb_alfred_omniverse/results/complex-instruction-compatibility-repair/)

## 2026-12-19 GPT-6-luna long_horizon 50試行の自由評価

- complex_instructionの互換性修正後の作業ツリーを、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[long_horizon]` で評価した。公式long_horizon全50件・16フロア、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、few-shot 10件。公式全50タスクIDと順序が一致し、重複・欠落なし。実行中のIsaac SimのワーカーとGPU 2での描画をプロセスおよび試行ログで確認した。
- SR=84.00%（42/50）、GC=87.00%、平均行動数19.04、実行例外0件、モデルAPI呼出77回（全件HTTP 200）、実行時間約21分01秒。失敗8件はlong_horizon[0,8,10,31,37,38,41,49]、うち4件がモデル終了（2件は無行動）、4件が30行動上限。モデル自由評価の1回の結果。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-long-horizon50-iqBFMJZg/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-long-horizon50-iqBFMJZg/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-long-horizon50-iqBFMJZg/planner.jsonl)・[観測RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-long-horizon50-iqBFMJZg/observations/)

## 2026-12-19 GPT-6-luna long_horizon失敗8件の互換性分析

- 失敗8件の生成行動列を公式AI2-THORで再生した。7件は500×500、試行31は500×500でのタイムアウト後300×300で完了した。最終SR・GCは全件一致し、公式でも全件失敗した。5件（10,31,37,41,49）で計16行動の応答差（成否14、メッセージのみ2）を確認した。試行31は公式が28行動目に無効行動上限で終了した。公式固定行動列は全8件で公式ログとStubBackendのSR・GC=1を確認した。
- 試行10・49ではFloorPlan1のレタス個体間隔と切断対象選択の差、生成切断片数（公式8、移植版7）と元個体IDの差を確認した。接近方向・選択順の診断変更で両試行の第6行動を成功させた。試行41にも切断後のApple探索差があった。試行0・31では閉容器内の探索失敗後、公式は収納家具付近に移動するが移植版は元の観測を保持した。
- 試行31の引き出し開扉と37の冷蔵庫閉扉に公式の開閉拒否との差があり、電子レンジ開扉後の庫内表示にも問題があった。全50件の室外カメラ0件、平均グレー値20/255未満16枚（5試行、全て冷蔵庫関連）。FloorPlan21の黒いSideTableの外観差と2個の食卓が低い代理形状になっている問題を確認した。
- 詳細を[失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_long_horizon_failure_analysis.md)に整理し、[公式照合ログ・診断RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-long-horizon50-iqBFMJZg/failure_analysis/)に証跡を保存した。診断変更はインメモリで実施し、本番実装の変更・モデル自由再評価は未実施。

## 2026-12-19 long_horizonで判明した環境互換性・観測修正

- FloorPlan1のレタス4個の個体間隔を約0.230〜0.422mから0.288〜0.864mに改善し、作業台・接近方向・切断対象選択を修正した。公式の切断片数8と元個体の探索IDを保持する処理を導入し、試行10・49で同じ順序の個体を切断、試行41のApple探索応答も一致した。閉容器内の探索失敗後に収納家具に近い観測を返す処理を追加した。
- 公式500×500の追加プローブで、FloorPlan13のDrawer_3はCabinet_2開扉時、Drawer_4はFridge開扉時に拒否され、単独の探索・開扉ではナイフ保持の有無にかかわらず成功することを確認した。FloorPlan2のレタス取得直後の閉扉は失敗するが、冷蔵庫を再探索してから閉扉すると成功した。以上を条件付き開閉処理に反映し、追加7組48行動が公式応答・途中GCと一致した。
- FloorPlan13の電子レンジをコンロ上の壁付け位置に移し、庫内の位置と照明を改善した。FloorPlan21では黒いNVIDIA SimReady Centralの既存棚をSideTableとして採用し、3個の食卓を既存Grab3Dアセットに変更して支持高さと寸法を補正した。初期収納物監査は対象3軌跡で問題37→28件、増加0件。冷蔵庫関連の暗い16観測は平均グレー値9.11〜19.91/255から21.77〜55.56/255になった。
- 失敗8件の生成行動列で公式との応答差16件を解消し、採点・終了行動数・終了理由も一致した。公式固定300試行の比較全件一致（SR99.67%、GC99.83%）、ユニットテスト74件成功。GPU 2、Isaac Sim 5.1.0、500×500 RGBで失敗8件の生成・固定行動列計16件、追加プローブと最終調整後の再生を確認した。生成済みlong_horizon全50件はSR84%、GC87%を維持。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/long_horizon_compatibility_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/long-horizon-compatibility-repair/)

## 2026-12-19 GPT-6-luna spatial 50試行の自由評価

- long_horizonの互換性修正後の作業ツリーを、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[spatial]` で評価した。公式spatial全50件・32フロア、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、few-shot 10件。公式の全50タスクID・順序が一致し、重複・欠落なし。Isaac Simの起動ログでGPU 2が有効であることを確認した。
- SR=78.00%（39/50）、GC=82.67%、平均行動数10.24、実行例外0件、モデルAPI呼出101回（全件HTTP 200）、実行時間約16分07秒。失敗11件はspatial[1,4,23,31,38,39,42,45,46,47,48]、うち8件がモデル終了、3件が30行動上限。モデル自由評価の1回の結果。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-spatial50-2A1uVvrB/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-spatial50-2A1uVvrB/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-spatial50-2A1uVvrB/planner.jsonl)・[観測RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-spatial50-2A1uVvrB/observations/)

## 2026-12-19 GPT-6-luna spatial失敗11件の互換性分析

- 失敗11件の生成行動列を公式AI2-THORで再生し、全11件の500×500結果を取得した。試行38は待機制限を超えた500×500子プロセスが全15行動の結果保存まで完了したため、そのログを採用し重複300×300再生を停止した。試行38は同一行動列で公式SR/GC=1/1、移植版SR=0、GC=2/3。ほか10件は公式でも失敗した。7件で計29行動の応答差（成否28、メッセージのみ1）、途中GC・SRも含め8件47行動に差があった。公式固定行動列は全11件で公式ログとStubBackendのSR/GC=1を確認した。
- FloorPlan410の試行38ではSoapBar_2探索後に作業台の石鹸を取得して洗い、ゴミ箱の未洗浄石鹸を配置していた。公式は同じゴミ箱由来の石鹸を2回取得して成功した。接近方向のみのインメモリ診断で元の15行動がSR/GC=1になった。試行23は閉じた便座蓋による取得優先度、31は公式にないCabinetの残存、39はBoxの初期開閉状態と外観、42はソファ近くのランプの位置関係と点灯状態の差が原因だった。
- 試行46ではソファ上のLaptop2個が座面と背もたれに埋没していた。SideTable_2・3の配置拒否と放下後の高さにも差があり、新聞配置の診断的な拒否だけで公式全応答と終了行動数が一致した。試行47・48はFloorPlan16のCabinet別名が公式上段から移植版下段へ誤対応し、Plate収納の拒否条件が不足していた。試行48はSpoonとSpoon_2の収納先も逆転していた。2戸棚のPlate配置拒否の診断で47の全応答が一致し、48ではSpoonの別名交換も加えると応答差10→3行動となった。試行45ではテレビ台の外観差を確認した。
- 全50件の室外カメラ0件、平均グレー値20/255未満は試行39の1枚。GPU 2の追加観測と公式実機プローブを含む[失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_spatial_failure_analysis.md)・[公式照合ログと診断RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-spatial50-2A1uVvrB/failure_analysis/)を保存した。診断変更はインメモリに限定し、本番実装の変更・モデルの自由再評価は未実施。

## 2026-12-19 spatialで判明した環境互換性・観測修正

- FloorPlan410のSoapBar_2接近方向を補正し、生成済みの試行38で洗浄前後とも同じ石鹸を取得して公式と同じ成功に到達した。FloorPlan423の便座周辺の取得優先度、余分なCabinet、洗面台と蛇口の個体対応を修正した。追加公式500×500再生で試行24・25の従来の成功判定2件が公式では失敗であることを確認し、修正後の応答・採点を一致させた。FloorPlan16の上段Cabinet・Spoonの別名、Plate配置拒否と保持時の閉扉条件を修正した。
- FloorPlan214のBoxは初期開扉状態を復元し、Kenney Furniture KitのCC0開閉別段ボール箱アセットを採用、リモコンの観測位置と照明を改善した。FloorPlan216のランプ配置・初期点灯状態と支持家具、224の座面高さとLaptop間隔、新聞の配置拒否と放下位置、311の既存テレビ画面・テレビ台、309の筆記具間隔を修正した。初期支持・干渉の監査は10軌跡で67→64件、新規問題0件。
- 失敗11件で公式応答差29行動を解消し、採点・行動数・終了理由が全件一致した。追加2件も含めて公式照合に一致。固定300試行の比較全件一致（SR99.67%、GC99.83%）、ユニットテスト77件成功。GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0で失敗11件の生成・固定行動列22件と追加2件を再生し、24件が期待応答・途中GCと一致した。試行39の暗い観測の平均グレー値17.80→28.54/255。生成済みspatial全50件はSR76%、GC77.67%（公式と異なる成功2件・失敗1件を訂正）。base、common_sense、complex_instruction、long_horizonも従来の修正後SR・GCを維持した。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/spatial_compatibility_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/spatial-compatibility-repair/)

## 2026-12-19 GPT-6-luna visual_appearance 50試行の自由評価

- spatialの互換性修正後の作業ツリーを、`embodiedbench.main env=eb-alf-omniverse model_name=gpt-6-luna exp_name=baseline eval_sets=[visual_appearance]` で評価した。公式visual_appearance全50件・33フロア、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、few-shot 10件。公式の全50タスクID・順序が一致し、重複・欠落なし。Isaac Simの起動ログと稼働プロセスでGPU 2の使用を確認した。
- SR=64.00%（32/50）、GC=74.83%、平均行動数10.74、実行例外0件、モデルAPI呼出134回（全件HTTP 200）、実行時間約26分59秒。失敗18件はvisual_appearance[3,4,5,6,7,8,11,12,16,18,19,25,27,29,31,35,38,41]、うち14件がモデル終了、4件が30行動上限。モデル自由評価の1回の結果。[集計](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-visual-appearance50-iz3gGuvU/summary.json)・[試行ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-visual-appearance50-iz3gGuvU/episodes.jsonl)・[モデル計画](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-visual-appearance50-iz3gGuvU/planner.jsonl)・[観測RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-visual-appearance50-iz3gGuvU/observations/)

## 2026-12-19 GPT-6-luna visual_appearance失敗18件の互換性分析

- 失敗18件の生成行動列を公式AI2-THORで再生した。17件は500×500、38は500×500初期化停滞後300×300で完了。31・41は待機制限を超えた500×500子プロセスが結果保存まで完了したため、そのログを採用して重複300×300再生を停止した。公式でも18件全て失敗したが、5件（25,29,31,35,41）で計24行動の成否差を確認。25は公式GC0.25、移植版0.50、31は公式25行動で無効行動上限に達し移植版30行動と異なる。公式固定行動列では全18件がSR/GC=1、移植版と応答・途中採点も一致した。
- FloorPlan28のKnife収納先、Panの配置拒否、切断後探索を診断で補正すると試行25の成否差9件とGC差が解消し、表記差1件のみとなった。16の閉じた上段Cabinet内Plate（29）、24のPan収納拒否（31）、21のKnife収納先とPotato切断片再探索（41）についてもインメモリ診断で公式の全応答・採点・終了理由に一致した。41の公式生成切断片は6個、移植版7個。405の35は浴槽側と洗面台側のFaucetの選択差があり、公式が通水後に失敗応答を返すことを確認した。蛇口関連付けを変更する診断で対象個体と通水状態を一致させた。204の18では食卓上のVase間隔が公式0.47–0.78mから移植版0.13–0.27mに縮小し、取得個体が2回異なった。
- GPU 2の500×500追加探索と公式RGBを照合し、黄色のVaseが白い円筒形、緑のFloorLampがベージュ系、赤いPillowが白・灰色、角形Potが丸い銅鍋となる差を確認。白・黒の食卓が同じ黒い格子天板となり、FloorPlan28の黒いSideTableは茶色、212のWateringCanや402のSprayBottleは識別性が低い。21の食卓2個は天板上面0.10m、214の木目棚は黒色となっている。全50件で室外カメラ0件、平均グレー値20/255未満は1枚（試行19）。色・形状・家具の外観に起因する問題を[失敗分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_visual_appearance_failure_analysis.md)に整理した。[公式照合ログ・診断RGB](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-visual-appearance50-iz3gGuvU/failure_analysis/)を保存。診断変更はインメモリのみで、本番実装とモデル自由再評価は未変更・未実施。

## 2026-12-19 visual_appearanceで判明した環境互換性・観測修正

- FloorPlan28のKnifeの初期収納とPanのCounterTop・SideTable配置拒否、16の上段Cabinet内Plate、24のPan収納拒否、405の浴槽側Faucetの選択と通水後の失敗応答、21のKnife収納先とPotatoの6切断片・元個体再探索を修正した。FloorPlan204の食卓上Vaseの配置領域を見直し、試行18の5回の取得個体を公式に対応させた。3個収納時の水平個体間隔は約0.13–0.27m→0.41–0.63m（公式0.47–0.78m）。
- 個体別の色・材質・テクスチャ指定に対応し、Kenney CC0の黒・白の連続天板と緑色ランプ、公開CC BY 4.0のGinger Jarおよび四角形調理器具、青灰色の角形Bowl、既存Grab3D Desk、赤色Pillow、既存Knifeの黄色柄を利用した。FloorPlan21の追加食卓の天板高さ0.10→0.80m、214の木製上段棚支持高1.45m、402のゴミ箱の余分な物体と照明、212のWateringCan支持と探索方向を改善した。対象15軌跡の初期支持・干渉監査は156→141件、新規問題0件。アセットの出典は各READMEに記録した。
- 同一IDの外観を別軌跡で交換した際、RTXが前の外観変換を保持する現象を確認した。USDの実寸法は正しかったため、交換する外観参照に一意の子パスを与え、画像蓄積をリセットした。試行3→11の連続再生でも正しい角形Bowlが食卓上に表示されることを確認した。
- 失敗18件の公式応答・採点・終了理由の差24行動を全て解消。公式固定300件全一致（SR99.67%、GC99.83%）、ユニットテスト81件成功。GPU 2、Isaac Sim 5.1.0、500×500 RGB、seed 0で生成・固定行動列計36件と最終調整後の追加30行動列を再生し、期待応答・途中GC・終了理由に全件一致。生成済みvisual_appearance全50件はSR64%、GC74.33%（試行25の過大採点を訂正）、他5カテゴリの従来の修正後SR・GCを維持した。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/visual_appearance_compatibility_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/visual-appearance-compatibility-repair/)

## 2026-12-19 visual_appearanceの残存配置・干渉修正

- 前回残った15軌跡（13フロアプラン）の141物体・17家具干渉候補を再点検した。公式AI2-THORの収納先を照合し、支持高さ・水平間隔・姿勢を調整した。FloorPlan24・28の公式にないLadle計4個を除去。冷蔵庫と食卓、戸棚とカウンター、ソファ周辺の家具間隔、204のランプと棚、207の2卓の収納物と天板奥行き、28のカウンター奥行き、402のゴミ箱内部の支持面を修正した。既存アセットを用い、軌跡別の配置変更を `reference_interaction_refinements.json` に反映した。
- 同一の監査条件で物体候補141→5件、収納物のプロキシ重なり106→0件、家具干渉候補17→0ペア。棚・コーヒーテーブル・ベッドを含む監査でも18→0ペア、新規候補0件。残る5候補は402・405の掛けタオル4個と18のコンロ上の調理器具1個で、RGB画像で支持状態を確認した。
- 公式固定300件全一致（SR99.67%、GC99.83%）。保存済み生成行動列全6カテゴリは修正前のSR・GCを維持した。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象15軌跡の生成・固定計30行動列を再生し、全件の応答・途中GC・終了理由が公式照合ログと一致した。追加探索10件で配置も確認した。ユニットテスト81件成功、`git diff --check` 成功。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/residual_placement_repair.md)・[検証ログとRGB](benchmarks/eb_alfred_omniverse/results/residual-placement-repair/)

## 2026-12-19 固定300試行の残存配置干渉修正

- 以前の公式配置操作監査で残った14件について、最新の配置・行動互換性データで全300試行を再監査した。配置操作後の重なりは20件（8軌跡、7フロアプラン）。FloorPlan16・8・17・2・14のカウンター、224のドレッサー、28のサイドテーブルについて、支持面の拡張と収納物の移動・回転で運搬先の空き領域を確保した。既存USDを利用し、軌跡別の配置を `reference_interaction_refinements.json` に反映した。対象軌跡の初期配置で新規問題候補0件。
- 公式482回の配置操作は成否全件一致。収納物の重なり20→0件、閉じた収納内高さ超過と支持面の隙間0件、横方向はみ出し6件。固定300試行の応答・採点・終了理由は全件一致（SR99.67%、GC99.83%）。保存済み生成行動列6カテゴリ300試行も直前のSR・GC・行動数・終了理由を全件維持した。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象20試行を再生し、公式との応答・途中採点・終了理由が全件一致、対象の配置操作後の重なり0件を確認した。ユニットテスト81件成功、`git diff --check` 成功。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/remaining_placement_overlaps.md)・[RGB一覧](benchmarks/eb_alfred_omniverse/results/remaining-placement-overlaps/repaired-placements.jpg)

## 2026-12-19 固定300試行の残存水平はみ出し修正

- 公式配置監査の残り6件（4軌跡、3フロアプラン）を修正した。FloorPlan17のKnife用Bowlを0.16×0.16m→0.25×0.25m、16のLadle用Plateを0.19×0.19m→0.31×0.31m、28のSpatula用・Knife用角形Bowlをそれぞれ0.27×0.24mと0.23×0.25mへ調整。既存USDを利用し、周辺収納物も再配置した。実際の容器・調理器具メッシュを正規化して接触高さを測定し、支持面を補正した。16の視認性に問題のあるSimReady皿を既存Grab3Dの皿へ変更し、収納先の戸棚も実測棚面−0.39m・0mに補正した。
- 公式配置操作482回の成否全件一致。水平はみ出し6→0件、収納物の重なり・収納内高さ超過・支持面の隙間はすべて0件。対象4軌跡の初期配置の重なり候補ペア16→7件、水平はみ出し10→5件、新規候補0件。
- 公式固定300件の応答・採点・終了理由全件一致（SR99.67%、GC99.83%）。保存済み生成行動列6カテゴリ300件の各試行のSR・GC・行動数・終了理由を維持した。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象6試行を再生し、公式照合全件一致、対象の水平はみ出し0件。近接RGBでも支持状態を確認した。ユニットテスト81件成功、`git diff --check` 成功。GPT-6-lunaの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/remaining_placement_overhangs.md)・[近接RGB](benchmarks/eb_alfred_omniverse/results/remaining-placement-overhangs/repaired-supports.jpg)

## 2026-12-19 GPT-6-luna 最新base成功41試行の互換性分析

- 最新base自由評価の成功41件の保存行動列を比較した。公式固定行動列と同一の19件は既存ログを使用、21件は新規に公式AI2-THORで再生（20件500×500、22のみ300×300）。36は既存の公式300×300再生15行動と照合し、新規500×500部分5行動も一致したため重複300×300再生を停止した。全41タスクID・行動列・初期GC一致。公式上流9be4e980e9cd6bcb38373cd4aab7c32724bdd401、AI2-THOR 2.1.0。
- 公式成功35/41、現在の移植版成功40/41。過大成功6件中36は修正済みで、残る5件は15（切断時の洗浄状態継承）、22（Apple別名・失敗視点・洗浄済み切断片再取得）、30（Bookの取得個体、落下支持面）、35（Dresser上CellPhoneの可視性）、47（DrawerへのNewspaper配置拒否）。20のShelf探索失敗応答と2・5の取得個体差も確認。現在の応答・途中GC・終了理由が全一致したのは35件、6件の24行動に差（成否12、GC16、重複含む）。15・30・35・47の原因切り分け診断で全行動が公式一致、22の未洗浄切断片取得で公式GC75%を再現した。20は探索失敗応答の診断で全行動一致。
- 前回の失敗9件の公式再生結果と併合すると、base全50件の固定した生成行動列は公式SR74%、GC80.50%、現在の移植版SR84%、GC87%。成功判定の差は15・22・30・35・47の5件。対象13件をIsaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で再生し、現在のStubBackendと全件一致した。評価時の保存RGB358枚中13枚が平均グレー値20未満だったが現在は全て20以上。32の木目棚・照明、12の洗面台上FloorLamp外観、7のレタス形状によるフライ返しの遮蔽などの残存観測差も確認した。診断のみで本番実装は変更せず、モデル自由再評価は未実施。[成功分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_base_success_analysis.md)・[全比較・RGB・診断ログ](benchmarks/eb_alfred_omniverse/results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/success_analysis/)

## 2026-12-19 base成功試行で判明した互換性の修正

- base[15]の切断片への洗浄・加熱・冷却状態の継承を共通状態遷移で解除した。22のApple/Tomatoの公式別名と収納先、探索失敗後の食卓視点を修正し、洗浄済み個体の誤取得を解消した。30のBook取得順位・手放した本のBed支持、35の携帯探索失敗後の別個体の遮蔽、47の独立したDrawerへの対応と公式のNewspaper配置拒否を反映した。20のShelf探索失敗応答と配置成功、2のCabinet内ToiletPaper_3、5のSinkBasin内ButterKnifeの取得個体を公式に合わせた。
- 412では既存FloorLampカテゴリの外観を既存の水栓に変更し、石鹸の支持・色を補正した。326は既存の木目区画棚、木製SideTable、灰色Bowl、照明に調整し、Watchの棚支持面を実測高さに合わせた。SideTable探索の平均グレー値27.3→69.8、Watch探索39.9→89.5/255。4・19ではレタスの外観を細長く調整、4の木目天板と224の暗色収納家具を既存モデルで再現した。変更11軌跡の新規初期配置問題候補0件。
- baseの保存済み全50生成行動列は公式の応答・途中GC・終了理由と全件一致（SR74%、GC80.50%）。修正前のSR84%、GC87%に含まれた5件の過大判定を解消した。他カテゴリでも保存済み行動列の成績差を公式再生で照合し、common_sense[19]、complex_instruction[22]、long_horizon[17,33]を追加公式500×500再生した。更新後の保存済み行動列はcommon_sense84%/86.67%、complex_instruction74%/79.67%、long_horizon80%/85%、spatial76%/77.67%、visual_appearance64%/74.33%。変更された14生成行動列と公式照合済みの150件は全件一致した。
- 公式固定300試行全一致（SR99.67%、GC99.83%）。配置操作482回は公式成否一致、水平はみ出し・収納物の重なり・収納内高さ超過・支持面の隙間はいずれも0件。回帰テスト3件追加、ユニットテスト84件成功、git diff --check成功。Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で対象17試行と最終外観調整後2試行を再生し、全19回の応答・途中採点・終了理由がStubBackendに一致。モデルの自由再評価は未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/base_success_compatibility_repair.md)・[検証証跡](benchmarks/eb_alfred_omniverse/results/base-success-compatibility-repair/)

## 2026-12-19 base以外5カテゴリの成功試行の互換性分析

- GPT-6-lunaの元の成功196件（common_sense 43、complex_instruction 40、long_horizon 42、spatial 39、visual_appearance 32）を公式AI2-THOR 2.1.0（上流9be4e980e9cd6bcb38373cd4aab7c32724bdd401）と現在の移植版で照合。85件は同一軌跡・同一行動列の照合済みログ、111件は93種類の新規公式再生（500×500で87種類、300×300で6種類）を使用。全196件の初期GC一致、全行動・採点・終了理由一致158件。38件の158行動に差。公式成功162件、現在188件、過大成功26件（18軌跡、17フロアプラン）。
- 過大成功はcommon_sense 23・47、complex_instruction 26・42・46・49、long_horizon 30・42、spatial 9・13・14・15・20・21・27・28・43・44、visual_appearance 0・9・14・26・33・34・42・45。主要因は取得個体の順位、失敗探索時の視点・遮蔽、収納先と家具カテゴリ、空き支持面への配置拒否、冷蔵庫前の落下物への誤った冷却状態付与。過去の失敗54件との併合で全250保存行動列の公式SR65.20%・GC73.30%、現在SR75.60%・GC80.67%。
- Isaac Sim 5.1.0、GPU 2、500×500、seed 0で過大成功の全18軌跡を含む38試行を再生し、現在のStubBackendに全件一致。元の2159枚中暗い21枚は最新の再生で全て平均グレー値20以上、全196件のカメラ位置が室内平面境界以内。15件のインメモリ原因切り分け診断の14件が全行動一致、1件は成否・GC一致でエラー文言差。今回の本番実装変更とモデル自由再評価は未実施。[分析レポート](benchmarks/eb_alfred_omniverse/docs/gpt6_luna_other_success_analysis.md)・[比較と診断証跡](benchmarks/eb_alfred_omniverse/results/other-success-analysis/)

## 2026-12-20 base以外5カテゴリの成功試行の互換性修正

- 分析で特定した26件の過大成功と成功時の応答・取得個体・収納先の差を修正。31軌跡・28フロアプランに対して、収納適合性、取得候補の優先順位、閉じた収納のペナルティ、遮蔽・失敗探索視点、切断元別の取得処理、冷蔵庫外への落下と冷却、実在する家具のカテゴリ・別名を反映した。FloorPlan428の2つの洗面ボウルを0.83m間隔に配置し、既存の単槽シンクUSDとタオル掛けを利用。FloorPlan4・11・15の既存SimReady冷蔵庫のドア材質と照明を調整した。
- 元の成功196件は公式AI2-THOR 2.1.0（上流9be4e980e9cd6bcb38373cd4aab7c32724bdd401）の成否・応答・途中GC・終了理由と全件一致。公式詳細メタデータ127件の取得個体差14候補、配置先差6候補は0件。全6カテゴリの生成行動列300件と公式固定300行動列の計600件が全件一致。base以外250件のSR75.60%→65.20%、GC80.67%→73.30%。全300生成行動列SR66.67%、GC74.50%。公式固定SR99.67%、GC99.83%。
- 固定482配置操作は全件成否一致、水平はみ出し・収納物重なり・収納内高さ超過・支持面隙間0件。変更軌跡の新規家具干渉0件。FloorPlan428のHandTowelは壁の既存タオル掛けに垂らすため上面支持監査で1件検出。回帰テスト4件追加、計88件成功。git diff --check成功。
- Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で過大成功の全18軌跡を含む代表39試行を再生し全件StubBackend一致。元の暗い21枚は全て20以上、最小58.0。全196件で室内平面境界外のカメラ位置0件。モデル自由再評価未実施。[修正と検証](benchmarks/eb_alfred_omniverse/docs/other_success_compatibility_repair.md)・[比較・RGB証跡](benchmarks/eb_alfred_omniverse/results/other-success-compatibility-repair/)
