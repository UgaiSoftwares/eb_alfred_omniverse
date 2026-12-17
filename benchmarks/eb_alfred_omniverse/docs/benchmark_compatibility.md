# EB-ALFRED 互換性仕様

## 固定した参照元

- EmbodiedBench はコミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`。README は旧版からの `find` のナビゲーション修正と SprayBottle 指示文の修正を記載している。[公式 README](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/README.md#eb-alfred)
- データは `json_2.1.0`、Hugging Face のリビジョン `af55cc721725ed058830fd7a8aee66c1f69efbaa`。データカードは Apache-2.0 と ALFRED 由来であることを明記している。試行 JSON と split はローカル入力として変換し、元データや元シーンのアセットを同梱しない。[データカード](https://huggingface.co/datasets/EmbodiedBench/EB-ALFRED/blob/af55cc721725ed058830fd7a8aee66c1f69efbaa/README.md)
- Isaac Sim は 5.1.0、実機検証は `5.1.0-rc.19+release.26219.9c81211b.gl` のスタンドアロン版。Isaac Lab は未使用。[Isaac Sim 5.1 カメラ API](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.sensors.camera/docs/index.html)
- カテゴリ名と順序は公式の行動語彙に対応する。継承元 ALFRED の MIT ライセンスを参照する。室内シェルに既存アセットを組み合わせ、衝突と採点には論理形状を使用する。[行動カテゴリ](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/utils.py)・[ALFRED ライセンス](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/LICENSE)

## 行動・観測・終了条件

入力は公開語彙の整数インデックスか英語文字列。語彙の順序は `find a X`、`pick up the X`、put down と drop、開閉、オン・オフ、スライス。対象シーンに複数個体があれば `X_2` 等の行動を追加する。放す前に `find` で置き先を選び、`open` を間に挟める。個別の移動・視点変更は公開語彙に含まれず、`find` が両方を担当する。[公式環境](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/EBAlfEnv.py)・[公式行動実行](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/thor_connector.py)

観測には `head_rgb`、指示、テキスト応答だけを含む。既定画像は 500×500、一人称の水平視野角は 90 度。スタブの RGB は `None`。成功時の定型応答は `Last action executed successfully.`。失敗時は `Last action is invalid.` に理由を続ける。成功、30 ステップ、10 失敗のいずれかでエピソードを終了する。初期 seed はログに記録する。現在のシーンは固定され、seed に依存するランダム配置を行わない。[公式の観測・終了条件](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/EBAlfEnv.py)

## 採点

GC は各試行の成立条件数 ÷ 全条件数。SR は全条件成立なら 1、その他は 0。サブセット内と全体の集計はそれぞれ試行単位の算術平均。二物体タスクは同じ容器に入れた最大個数を数える。加熱・冷却・洗浄は、配置、加工、同じ個体が両方達成したかを個別に数える。可搬容器の課題でも積み重なりを個別に判定する。公式に従い、照明タスクは対象の保持と点灯中のランプの可視性を判定する。スライス指定時は切った対象の個数条件を加える。[公式ゴール述語](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/env/tasks.py)・[集計コード](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/evaluator/summarize_result.py)

## 既知の差異

| 項目 | 現在の動作とスコアへの影響 |
| --- | --- |
| 描画 | 独自の USD シーンと照明を使う。SimReady パックの指定時は対応するオブジェクトに NVIDIA の描画モデルを使う。AI2-THOR に学習した視覚エージェントの結果は変わり得る。 |
| ナビゲーション | `find` は対象の前に移動して視点を向ける。可視性は距離・方位・扉の論理判定。到達可能グリッド経路、レンダラーによる遮蔽、衝突による移動失敗は未サポート。 |
| 接触物理 | 把持・配置・落下は USD ポーズで同期する。SimReady の電子レンジ・冷蔵庫の扉はアセットのヒンジ位置で回転する。PhysX 接触結果と一般的な収納容量は得点に反映していない。個別試行で確認した配置制約はシーン設定で指定できる。 |
| 行動仕様 | 加工履歴は論理状態で管理する。切断後の切片は各個体として扱う。切片の形状・散らばり方は近似。失敗理由と複数個体の選択は一部近似。報酬は GC の増減を返すため、公式の dense reward や専門家サブゴールに基づく独自終了とは差がある。 |
| タスクデータ | 元の scene 条件を変換結果に保持する。実行にはキッチン25フロア、浴室21フロア、リビング14フロア、寝室13フロアの手作業マッピングを使用する。他のフロアや対象カテゴリ不足はリセットエラーとして記録される。 |
| 扱うスコア | 初期配置、視覚観測と物理の差を含む移植版の結果として報告する。公式全サブセットと同等のスコアとは扱えない。 |

シーンや物体の構成が変わった直後の RGB は、ストリーミングが停止してから有効なフレームが3回続いた時点で返す。室内シェルの切り替え時にはレンダラーの累積状態をリセットする。描画待ちは30秒を目安に打ち切り、未完了ならシミュレーターの例外として記録する。視点や物体の姿勢だけが変わる通常の行動では、最初の有効なフレームを使う。[Omniverse Kit の描画・ストリーミング API](https://docs.omniverse.nvidia.com/kit/docs/omni.usd/latest/omni.usd/omni.usd.UsdContext.html)

## 公式環境との比較の再現

両環境で同じ `configs/*_replay.json` を使う。公式環境の依存関係とデータ配置を README に従って準備し、公式チェックアウトから参照再生スクリプトを起動する。例は `base[0]`。

```bash
cd "$EB_UPSTREAM"
PYTHONPATH="$EB_UPSTREAM" xvfb-run --auto-servernum -s "-screen 0 1280x1024x24" \
  python "$OMNI_ROOT/benchmarks/eb_alfred_omniverse/scripts/replay_reference.py" \
  --split base --index 0 \
  --actions "$OMNI_ROOT/benchmarks/eb_alfred_omniverse/configs/ladle_replay.json" \
  --output /tmp/eb-reference-ladle.json
```

移植版は `README.md` の Isaac Sim 起動コマンドに同じ分割、インデックス、行動ファイルを渡し、`episodes.jsonl` の `initial_gc`、各行動の `last_action_success`、`env_feedback`、`sr`、`gc` と終了理由を比較する。へらは `base[7]` と `spatula_replay.json`、トマトは `long_horizon[30]` と `tomato_replay.json` を使う。

### 2026-12-16 の初回比較結果

| 公式サブセット | 再生 | AI2-THOR SR / GC | Isaac Sim SR / GC | 終了理由 |
| --- | --- | --- | --- | --- |
| `base[0]` | おたま洗浄、10 行動 | 1 / 1 | 1 / 1 | 両方とも成功 |
| `base[7]` | へら洗浄、10 行動 | 1 / 1 | 1 / 1 | 両方とも成功 |
| `long_horizon[30]` | トマト切断・冷却、17 行動 | 0 / 0.5 | 1 / 1 | AI2-THOR は再生列を消費、Isaac Sim は成功 |

洗浄 2 試行で初期 GC、全行動の成否・応答・SR・GC が一致した。トマト試行では 10 行動目まで一致し、11 行動目で AI2-THOR が冷蔵庫への配置を拒否した。Isaac Sim の論理配置は成功し、冷却条件を達成した。この差の解消には参照シーンの配置可否と収納物の照合が必要。

Isaac Sim の同一条件での反復で 3 試行の全行動・採点・終了理由が一致した。GPU は RTX 6000 Ada、起動を除く試行時間は約 0.43–0.72 秒。再リセット後の RGB は同じ視点で取得できた。500×500 の uint8 RGB を比較すると画素値の平均絶対差は約 1.98 / 255 だった。

### 2026-12-16 の追加比較

| 公式サブセット | フロア | 再生 | AI2-THOR SR / GC | Isaac Sim SR / GC |
| --- | --- | --- | --- | --- |
| `base[0]` | FloorPlan4 | おたま洗浄 | 1 / 1 | 1 / 1 |
| `base[1]` | FloorPlan15 | スプーンを載せた皿を食卓へ移動 | 1 / 1 | 1 / 1 |
| `base[5]` | FloorPlan7 | バターナイフを入れたカップを流しへ移動 | 1 / 1 | 1 / 1 |
| `base[7]` | FloorPlan4 | へら洗浄 | 1 / 1 | 1 / 1 |
| `long_horizon[30]` | FloorPlan4 | トマト切断・冷却 | 0 / 0.5 | 0 / 0.5 |
| `base[2]` | FloorPlan408 | トイレットペーパー 2 個を配置 | 1 / 1 | 1 / 1 |

トマトの試行で AI2-THOR が返した低レベルエラーは `No valid positions to place object found`。試行固有の設定で、切ったトマトを当該冷蔵庫へ配置できない条件を再現した。原因となった形状や接触条件は特定していない。全試行共通の冷蔵庫制約は設けていない。

参照側と比較した 6 試行で、初期 GC、全行動の成否・応答・SR・GC、終了理由が一致した。Isaac Sim では 6 試行を同一プロセス内で 2 回実行し、採点と行動応答が一致した。キッチン → 浴室 → キッチンの順に切り替えて、各リセット直後に対応する USD と 500×500 RGB を取得した。[USD ステージ API](https://docs.omniverse.nvidia.com/dev-guide/latest/programmer_ref/usd/stage/get-current-stage.html)

FloorPlan408 の初回再生では、戸棚内のロールが見えず、AI2-THOR は GC 0.5 で終わった。参照環境の初期配置に合わせてホルダー・戸棚・ごみ箱とロール 4 個を配置し、戸棚を開ける行動を再生列に加えた。初期 GC は両方 0.5、再生後は両方 SR / GC が 1 / 1 だった。浴室の参照画像は 300×300、Isaac Sim の画像は 500×500 で取得した。

### 浴室シーンの拡張

| 公式サブセット | フロア | 再生 | AI2-THOR SR / GC | Isaac Sim SR / GC |
| --- | --- | --- | --- | --- |
| `base[3]` | FloorPlan419 | タオルを浴槽へ配置 | 1 / 1 | 1 / 1 |
| `base[4]` | FloorPlan422 | スプレーボトルを便器へ配置 | 1 / 1 | 1 / 1 |

参照環境で確認した初期収納関係に合わせ、タオルはホルダーに、スプレーボトルはカウンター上に配置した。浴槽内の配置高さは内底に合わせて指定する。便器、タオル、スプレーボトルは SimReady Central の NVIDIA 公開モデルを参照し、浴槽は Grab3D の CC0 モデルを使用する。これらのシーンも元の AI2-THOR アセットや接触挙動の再現には至っていない。

参照 USD の物理スキーマは実行時ステージで除去する。衝突形状と把持の状態はベンチマーク側で管理する。これにより、見た目の USD に含まれる剛体がベンチマークの剛体と重複する警告を解消した。[OpenUSD の API スキーマ除去](https://openusd.org/release/api/class_usd_prim.html)

### リビングシーンの拡張

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `base[6]`、`common_sense[5]`、`complex_instruction[6]` | FloorPlan218 | リモコンを持ち、フロアランプを点灯 |
| `base[8]` | FloorPlan223 | クッションを持ち、フロアランプを点灯 |
| `base[16]` | FloorPlan204 | 鍵を持ち、フロアランプを点灯 |
| `base[13]` | FloorPlan201 | ボウルをコーヒーテーブルへ移動 |
| `base[14]` | FloorPlan224 | 新聞をソファへ移動 |

照明タスクは論理状態で対象の保持と点灯したランプの可視性を判定する。Isaac Sim の USD ライトを点灯状態に同期し、同じ視点での RGB に明るさの差が出ることを別途確認した。ランプや小物の自作 USD は外観用。AI2-THOR と比較する試行では、元の親容器とリモコンの複数個体をシーン設定に反映した。

### 寝室シーンの拡張

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `base[9]` | FloorPlan304 | 下段の引き出しに CD 2 枚を収納 |
| `base[11]` | FloorPlan326 | 腕時計を入れたボウルを棚へ移動 |
| `base[17]` | FloorPlan302 | 本 2 冊を同じ机へ移動 |
| `base[18]` | FloorPlan329 | マグをナイトスタンドへ移動 |

FloorPlan304 の下段は公式環境の高さから `Drawer_3` と確認した。1枚目を置いたあとで引き出しを閉じてから、2枚目を取りに行く。再生列は同じ下段を開け直して配置する。公式のゴール述語は、同じ引き出しにある対象の数を採点するため、下段の指定は再生列で維持する。移植版では引き出しの前後移動を内部状態と USD 座標に反映し、内容物を一緒に移動する。視界内で同じカテゴリの対象を把持するときは距離を使って選択する。

GPU 2 の再生では、新規4試行は両環境とも SR / GC が 1 / 1。既存試行を含む19試行で行動ごとの成否、応答、採点、終了理由が一致した。検証は記録した行動列による再生で行った。

### キッチンの加工試行

| 公式サブセット | フロア | 再生 |
| --- | --- | --- |
| `base[10]` | FloorPlan16 | レタスを洗ってカウンターに置く |
| `base[15]` | FloorPlan19 | レタスの切片を洗ってカウンターに置く |
| `long_horizon[3]`、`[22]` | FloorPlan19 | パンの切片を温めて冷蔵庫へ置く |
| `long_horizon[5]` | FloorPlan15 | レタスの切片を冷やして流しへ置く |
| `long_horizon[9]` | FloorPlan17 | リンゴの切片を温めて食卓へ置く |
| `long_horizon[44]` | FloorPlan15 | トマトの切片を温めて流しへ置く |

参照環境の短い再生で、包丁を保持していなくても高位の `slice` が成功し、切片が元の容器に複数残ることを確認した。元の容器に未加工の切片があっても配置条件の点は入る。加工済みの切片を指定先に置くまで、加工と配置の両方を同じ切片で成立させる条件は未達成のままになる。スライス後の形状と当たり判定は簡略化している。元ステージの PhysX による切断、温度変化、水流は採点に用いない。

### Spatial と Visual Appearance の追加試行

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `spatial[7]` | FloorPlan422 | スプレーボトルを便器の水タンク上へ配置 |
| `spatial[17]` | FloorPlan16 | レタスを洗浄して流し右側のカウンターへ配置 |
| `visual_appearance[22]` | FloorPlan223 | クッションを持ってフロアランプを点灯 |
| `visual_appearance[40]` | FloorPlan7 | バターナイフを入れたカップを流しへ移動 |
| `visual_appearance[47]` | FloorPlan15 | スプーンを載せた皿を食卓へ移動 |
| `visual_appearance[48]` | FloorPlan224 | 新聞をソファへ移動 |

公式データ内のタスク ID と反復番号を行動列に対応付けて検証する。位置と外観に言及する指示文は公式データのまま使う。再生では、記録済みの行動に対する環境の応答と採点を比較する。[固定セットの実行手順](../README.md#固定互換性セット)

### リビングと寝室の追加試行

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `base[20]` | FloorPlan207 | 鍵2組を同じ棚板へ配置 |
| `base[23]` / `[29]` | FloorPlan213 | リモコンを持ってフロアランプを点灯 |
| `base[24]` | FloorPlan229 | サイドテーブルの本をソファへ配置 |
| `base[31]` | FloorPlan313 | ベッドの本2冊を同じ机へ配置 |

FloorPlan207 の公式再生で `find a Shelf_2` を使うと、2つ目の棚を指定できる。シーンでは鍵3組と、再生で参照する棚2つを配置した。FloorPlan213 のリモコン3台はアームチェア、引き出し、収納家具の上に配置し、引き出し内は閉じている間は視認できない。家具と小物の外観は既存の NVIDIA USD を優先し、収納家具の外観にはキャビネットの USD を流用する。

### 固形石けんの配置試行

- `base[12]`（FloorPlan412）は別々の洗面ボウルから石けんを1個ずつ取り、同じ便器へ置く。1個目の配置で GC が 0.5、2個目で 1 になる。
- `base[19]`（FloorPlan401）は棚の石けんをワゴンへ移す。石けんとワゴンの外観には SimReady Central の USD を使う。

### 洗浄と可搬容器の追加試行

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `base[21]` | FloorPlan19 | 皿を洗ってカウンターに戻す |
| `base[26]` | FloorPlan20 | トマトの切片を洗い、電子レンジに入れる |
| `base[28]` | FloorPlan19 | 洗ったレタスを冷蔵庫に入れる |
| `base[32]` | FloorPlan326 | 腕時計を入れたボウルをサイドテーブルに移す |

同じフロアでも試行によって初期物体が異なる。レタスの洗浄試行では、冷蔵庫内の余分なレタスを試行固有設定で除外し、配置条件が初期状態で成立しないようにする。トマト試行では、洗浄後に流しを探す行動を入れると流しの切片を把持できる。腕時計試行では複数のボウルがあり、腕時計を置いたボウルをサイドテーブルへ運ぶ。

### 可搬容器と複数物体の追加試行

| 公式サブセット | フロア | 再生内容 |
| --- | --- | --- |
| `base[25]` | FloorPlan311 | 鉛筆を入れたボウルを収納家具へ移す |
| `base[27]`、`[37]` | FloorPlan23 | バターナイフを入れたカップを食卓へ移す |
| `base[30]` | FloorPlan302 | 本2冊を机へ移す別の指示文 |
| `base[33]` | FloorPlan204 | 鍵を持ってランプを点灯する別の指示文 |
| `base[39]` | FloorPlan311 | カード2枚を同じ収納家具へ配置 |

FloorPlan311 では試行ごとに小物とボウルの初期配置を調整する。鉛筆と家具には既存の NVIDIA USD、カードには Mint の CC0 モデルを使う。ボウル内の鉛筆は底に近い高さで保持し、運搬時にボウルと一緒に移動する。

### キッチンの洗浄試行の追加

- `base[42]` と `base[49]`（FloorPlan8）は、公式ログで親容器が設定されていないおたまを洗ってカウンターへ置く。初期 GC は 0。
- `base[22]`（FloorPlan27）は、食卓のリンゴを切って一切片を洗い、同じ食卓へ戻す。公式再生ではリンゴを直接探すと視認に失敗する場合があり、食卓から作業を始める行動列を採用した。食卓に残る切片で配置条件は成立する。洗った切片が食卓に戻ると全条件が成立する。

### 浴室の洗浄とタオルの追加試行

- `base[36]`（FloorPlan405）は、浴槽の布巾を洗面台で洗い、戸棚に入れる。戸棚内の別の布巾により初期 GC は 1/3。
- `base[41]` と `base[45]`（FloorPlan427）は浴槽の縁にあるスポンジを洗って浴槽の内側へ移す。浴槽内に最初からある別のスポンジは未洗浄のまま残る。洗面台に対応する水栓をオンにすることで、洗面ボウル内に置いたスポンジを洗浄する。
- `base[40]`（FloorPlan408）はハンドタオルをホルダーから浴槽へ運ぶ。既存のタオルと浴槽の USD を再利用する。

### 携帯電話、カップ、鍵の配置

- `base[35]`（FloorPlan324）は `find a CellPhone_2` で収納家具の上にある携帯電話を選び、ベッドへ移す。引き出しにあるもう1台は初期配置を保持する。外観には Grab3D の CC0 スマートフォン USDZ を使用する。[アセットの出典](../isaac_sim/props/grab3d_smartphone/README.md)
- `base[43]`（FloorPlan6）はスプーンがカップに入った状態から始まる。公式環境では初期状態のカップは採点対象のシンクボウルに入っておらず、移植版ではシンク脇のカウンターに置く。再生列はスプーンをいったん取り出してからカップに戻し、カップごとシンクへ運ぶ。
- `base[48]`（FloorPlan202）は鍵2組をソファに移す。2度目は `find a KeyChain_4` でテレビ台側を選ぶと、ソファに置いた鍵を拾い直さずに進められる。

### 調理器具の配置試行

- `base[34]`（FloorPlan24）は `Apple_3` でカウンターのリンゴを選び、切片を入れた鍋を冷蔵庫へ移す。電子レンジ内と食卓のリンゴは初期配置に残る。2つの鍋の置き面には既存の卓上コンロ USD を使う。
- `base[38]`（FloorPlan17）はへらを片手鍋に入れ、片手鍋ごとカウンターへ移す。片手鍋と銅鍋は SimReady Central の USD を参照し、内容物が置かれる高さを各容器の内側に設定する。
- `base[46]`（FloorPlan3）は、カウンターの包丁を電子レンジ用のサイドテーブルに置く。


### FloorPlan212・224 の追加試行

- `base[44]` では、棚の下段からじょうろを取り、フロアランプを点灯する。保持時の GC は 0.5、ランプを点灯すると 1.0 になる。
- `base[47]` では、ソファと収納家具にある新聞を1部ずつ `Drawer_2` に入れる。1部目を入れた後で引き出しを閉め、`Newspaper_2` を選ぶ。途中 GC は 0.5、2部目を入れると 1.0 になる。
- 既存8軌跡の別サブセット試行には、固定マニフェストで同じ再生ファイルを指定し、公式 split の repeat index を保持する。

### 寝室・浴室の試行追加

- `spatial[26]`（FloorPlan405）では、`Cabinet_2` に入った1枚の布巾を浴槽へ運ぶ。初期 GC は 0。洗浄タスク用の FloorPlan405 には従来どおり浴槽内にも布巾がある。
- `spatial[32]` と `visual_appearance[36]`（FloorPlan329）は、ベッドの本または食卓のマグをサイドテーブルへ運ぶ。各軌跡の対象カテゴリには、参照環境と同じ3個体を配置する。
- `spatial[45]`（FloorPlan311）は、食卓のマグを収納家具に運ぶ。`visual_appearance[32]`（FloorPlan302）は、ベッド上のクッションを手に持ち、卓上ランプを点灯する。

### FloorPlan16・27 の調理器具試行

- `spatial[0]`（FloorPlan27）と `visual_appearance[29]`（FloorPlan16）は、食卓のおたまを洗って同じ食卓に戻す。食卓にあった個体を持ち上げると GC は 1/3 から 0 に下がる。
- `visual_appearance[33]`（FloorPlan16）は、カウンターの `ButterKnife_4` を洗って食卓へ運ぶ。未洗浄の別個体が食卓にあるため、初期 GC は 1/3。
- `spatial[11]`（FloorPlan27）は、カウンターの包丁をマグに入れ、同じマグを食卓に運ぶ。包丁をマグに入れた時点の GC は 1/3 で、包丁入りのマグを食卓に置くと 1.0 になる。

### 容器の運搬・加熱・照明の試行追加

- `spatial[9]`（FloorPlan8）は、`Apple_3` を切り、切片入りのフライパンを `CounterTop_4` に移す。フライパンがコンロにある間はカウンターに置いた条件を満たさず、途中 GC は 0.5。
- `spatial[22]`（FloorPlan23）は、流しの `Fork_4` と冷蔵庫内のカップを使用する。フォーク入りのカップを食卓へ運ぶ。フォークには NVIDIA SimReady の `dishware_cutlery_fork_a01` を使用する。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- `long_horizon[40]`（FloorPlan16）は、トマトを切って電子レンジで加熱し、切片をゴミ箱に入れる。
- `visual_appearance[5]`（FloorPlan207）は、カードを保持してフロアランプを点灯する。公式環境のカード4個体を棚・コーヒーテーブル・テレビ台に配置した。


### 箱・スプレーボトル・おたまの運搬試行

- `common_sense[40]`（FloorPlan224）は、ソファの `Box_2` を収納家具へ運ぶ。箱には NVIDIA SimReady の `box_cardboard_a01` を使用する。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)
- `spatial[40]`（FloorPlan419）はサイドテーブルのスプレーボトル2本を同じゴミ箱へ運ぶ。途中 GC は 0.5。`spatial[49]`（FloorPlan415）は棚の1本をトイレへ運ぶ。
- `spatial[47]`（FloorPlan16）は食卓の `Ladle_2` を皿に載せ、皿ごと吊り戸棚の `Cabinet_20` に収納する。その番号は軌跡のシーン設定で保持する。


### 浴室の収納・洗浄試行

- `spatial[3]`（FloorPlan409）は、洗面台の石けんを `Drawer_3` に収納する。`spatial[5]` と `[43]`（FloorPlan413）は、別の初期配置からスプレーボトルを戸棚に移す。`[43]` の再生列では公式環境で把持できる `SprayBottle_2` を選び、`Cabinet_4` に収納する。
- `spatial[8]`（FloorPlan417）は、洗面台と `Cabinet_2` から石けんを1個ずつ運び、同じトイレに置く。1個目で GC は 0.5。
- `spatial[27]`（FloorPlan428）はカウンターの石けんを `SinkBasin_2` で洗う。別個体がすでにトイレ上にあるため、GC は 1/3 から始まり、洗浄で 2/3、配置で 1.0 となる。`spatial[38]`（FloorPlan410）はゴミ箱の石けんを回収して洗浄する。初期 GC は 0。


### FloorPlan14・402・403・407・429 の追加試行

- `spatial[1]`（FloorPlan429）は別々の棚からスプレーボトルを運び、同じトイレに置く。`spatial[13]`（FloorPlan407）はカウンターとトイレのボトルを同じ戸棚に収納する。1本目の後で戸棚を閉め、2本目を回収してから開け直す。
- `spatial[20]`（FloorPlan402）はゴミ箱の石けんを洗って戸棚に収納する。`spatial[41]`（FloorPlan403）は浴槽のスポンジを洗ってカウンターに置く。
- `long_horizon[21]`（FloorPlan14）の再生列はゴミ箱のリンゴを切り、電子レンジで加熱して切片をカウンターに置く。初期 GC は 0、切断後は 0.25、加熱後は 0.5、配置後は 1.0。


### FloorPlan11・12・25・316 の追加試行

- `long_horizon[0]`（FloorPlan11）はゴミ箱の `Apple_3` を切り、切片を電子レンジで加熱して同じゴミ箱へ戻す。`long_horizon[2]`（FloorPlan12）はカウンターのトマトを切って加熱し、切片をカウンターに置く。いずれも切断後に元の容器に別の切片が残るため、途中 GC は切断後 0.5、加熱後 0.75 となる。
- `long_horizon[14]`（FloorPlan25）は流しのリンゴを切り、切片を冷蔵庫で冷やしてゴミ箱へ運ぶ。途中 GC は切断後 0.25、冷却後 0.5。
- `visual_appearance[10]`（FloorPlan316）は机のボウルを保持し、卓上ランプを点灯する。保持時の GC は 0.5、点灯後は 1.0。


### FloorPlan11・12・14・402 の追加軌跡

- `long_horizon[7]`（FloorPlan11）と `long_horizon[16]`（FloorPlan12）は、それぞれパンとトマトを切り、切片を冷蔵庫で冷やしてから電子レンジへ移す。GC は切断後 0.25、冷却後 0.5、移動後 1.0。
- `visual_appearance[34]`（FloorPlan14）はコンロのフライパンを1個ずつ同じカウンターへ運ぶ。`visual_appearance[4]`（FloorPlan402）はゴミ箱と `Cabinet_3` からスプレーボトルを同じトイレへ運ぶ。いずれも1個目を置くと GC は 0.5 になる。


### FloorPlan15・204・311・429 の追加軌跡

- `common_sense[43]`（FloorPlan311）は食卓のペンをサイドテーブルのマグに入れ、マグごと収納家具へ移す。`spatial[30]`（FloorPlan429）は棚のろうそくをトイレへ運ぶ。
- `visual_appearance[16]`（FloorPlan204）はテレビ台と棚から花瓶を1個ずつ同じ机へ運ぶ。途中 GC は 0.5。
- `long_horizon[33]`（FloorPlan15）はカウンター上のジャガイモを切り、電子レンジで加熱し、切片をゴミ箱へ入れる。途中 GC は切断後 0.25、加熱後 0.5。
- ペン、ろうそく、花瓶、ジャガイモには、それぞれ `stationery_pen_regular_a01`、`decor_candle_a01`、`decor_vase_a01`、`food_produce_potato_a01` を使用する。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)


### FloorPlan2・26・303・309・415 の追加軌跡

- `long_horizon[6]`（FloorPlan26）は食卓のパンを切り、電子レンジで加熱した切片を食卓に戻す。切断後の GC は 0.5、加熱後は 0.75。`long_horizon[26]`（FloorPlan2）はレタスを切り、冷蔵庫で冷やした切片を流しへ運ぶ。途中 GC は切断後 0.25、冷却後 0.5。
- `spatial[4]`（FloorPlan309）は机のペンをサイドテーブルのマグに入れ、マグごと机へ運ぶ。`visual_appearance[43]`（FloorPlan303）は床の布巾を保持して机のランプを点灯する。
- `visual_appearance[2]`（FloorPlan415）は収納家具上のソープボトル2本を同じ引き出しに入れる。1本目を入れたら引き出しを閉め、2本目を回収してから開け直す。ソープボトルには NVIDIA SimReady の `cleaning_soapDispenser_a01` を使用する。[NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets)


### FloorPlan18・21・310・327・414・418 の追加と既存フロアの別軌跡

- FloorPlan18 はキッチンの流しにある `Fork_2` をマグに入れて食卓へ運ぶ。FloorPlan414 はカウンターのソープボトルを戸棚へ、FloorPlan418 は石けん2個を同じゴミ箱へ運ぶ。
- FloorPlan310 は鉛筆を机へ移す。FloorPlan327 の鍵と FloorPlan303 の花瓶は、保持した状態で卓上ランプを点灯する。
- FloorPlan26 は加熱したリンゴの切片を冷蔵庫へ、FloorPlan21 は冷却したリンゴの切片をサイドテーブルへ運ぶ。FloorPlan2 の別軌跡はカウンター上の `Tomato_2` を切って加熱し、切片をカウンターへ戻す。


### FloorPlan18・30・206・423 の追加軌跡

- FloorPlan18 に加熱したリンゴを冷蔵庫へ運ぶ試行、冷やしたリンゴを食卓へ戻す試行、冷やしたジャガイモを電子レンジへ運ぶ試行を追加した。FloorPlan30 では加熱したリンゴの切片を流しへ運ぶ。
- FloorPlan18 の包丁2本と FloorPlan423 のトイレットペーパー2個は、それぞれ同じ引き出しに収納する。1個目の収納後は GC が 0.5 になる。FloorPlan423 ではカウンターとトイレから回収し、参照環境の `Drawer_5` を指定する。
- FloorPlan206 はテレビ台のカードを持ってフロアランプを点灯する。保持時の GC は 0.5、点灯後は 1.0。


### FloorPlan1・13・28・214・323 の追加

- FloorPlan1 では、同じレタスの切片2個を冷蔵庫へ運ぶ。1個目の収納で GC は 0.75、2個目で 1.0。別軌跡では、`Pot_2` に入れたスポンジを鍋ごと流しへ運ぶ。
- FloorPlan13 のへら2本には `Drawer_6` を使う。FloorPlan28 では、へら・ナイフをボウルに入れてサイドテーブルへ、トマト・ジャガイモの切片を調理器具に入れて `DiningTable_2` へ運ぶ。
- FloorPlan214 ではリモコン入りの箱をアームチェアまたは棚へ運ぶ。FloorPlan323 ではカード2枚を同じ金庫に入れる。金庫には Grab3D、カードには Mint の CC0 モデルを使う。
- 既存フロアの別試行として、FloorPlan21 のジャガイモ入りの鍋、FloorPlan423 の洗った石けんの収納、FloorPlan20 のトマト洗浄、FloorPlan16 のトマト加熱を追加した。


### 公式固定セット全300試行

公式6サブセットを各50試行、計73フロアで再生する。FloorPlan13 では電子レンジ内のジャガイモを切り、冷やして流しへ移す。FloorPlan26 ではコーヒーメーカーに入ったマグによる初期 GC 1/3 を再現し、同じマグを洗って戻すと完了する。FloorPlan203 ではリモコン2個を同じオットマンへ、FloorPlan426 ではティッシュ箱2個を同じ便器へ置く。FloorPlan216 の胸像、FloorPlan303 のバット、FloorPlan324 のラケットは、把持して卓上ランプを点灯する。FloorPlan414 ではラバーカップを戸棚に収納する。

### 接触・収納適合性の追加照合

公式6サブセット全300試行のうち、配置・落下482操作で成否が一致した。公式環境が拒否した1操作は FloorPlan4 で冷蔵庫へトマト切片を置く手順だった。軸平行プロキシでは水平のはみ出しが46件、同じ容器内の物体との重なりが84件あった。これらは衝突解決の結果ではなく、狭い容器や積み重なりを追加確認するための指標として扱う。

7試行では公式環境から配置後の姿勢と収納先を取得し、描画側では代表点の上下方向にメッシュの支持面と上部クリアランスを計測した。シンクと便器は配置点を支持面の近くに調整し、FloorPlan414 は戸棚の下段を使ってラバーカップの立て置きに対応した。冷蔵庫でのジャガイモ切片とコーヒーメーカーでのマグには、論理配置と描画メッシュの間に差が残る。既存の互換スコアは公式の高位行動の結果に照合し、物理ロボットによる把持・接触・落下は別トラックで評価する。

### 同梱アセットでの全フロア再検証

外部パックを指定しない状態でも、公式固定セットの73フロア全300試行で初期配置の全オブジェクトに描画モデルを割り当てた。便器はタンク付きモデルを使用し、配置点をふたの上に移した。この構成で公式 AI2-THOR との行動応答・途中採点・終了理由の一致を確認した。タンク上の代表4配置では物体底面と描画メッシュの中心線での差は0.7～4.5 mmだった。
