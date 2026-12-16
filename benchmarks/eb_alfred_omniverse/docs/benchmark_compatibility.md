# EB-ALFRED 互換性仕様

## 固定した参照元

- EmbodiedBench はコミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`。README は旧版からの `find` のナビゲーション修正と SprayBottle 指示文の修正を記載している。[公式 README](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/README.md#eb-alfred)
- データは `json_2.1.0`、Hugging Face のリビジョン `af55cc721725ed058830fd7a8aee66c1f69efbaa`。データカードは Apache-2.0 と ALFRED 由来であることを明記している。試行 JSON と split はローカル入力として変換し、元データや元シーンのアセットを同梱しない。[データカード](https://huggingface.co/datasets/EmbodiedBench/EB-ALFRED/blob/af55cc721725ed058830fd7a8aee66c1f69efbaa/README.md)
- Isaac Sim は 5.1.0、実機検証は `5.1.0-rc.19+release.26219.9c81211b.gl` のスタンドアロン版。Isaac Lab は未使用。[Isaac Sim 5.1 カメラ API](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.sensors.camera/docs/index.html)
- カテゴリ名と順序は公式の行動語彙に対応する。継承元 ALFRED の MIT ライセンスを参照する。独自 USD シェルと対象の簡易形状を使用する。[行動カテゴリ](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/utils.py)・[ALFRED ライセンス](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/LICENSE)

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
| タスクデータ | 元の scene 条件を変換結果に保持する。実行には キッチン6フロア、浴室3フロア、リビング8フロア、寝室5フロアの手作業マッピングを使用する。他のフロアや対象カテゴリ不足はリセットエラーとして記録される。 |
| 扱うスコア | 初期配置、視覚観測と物理の差を含む移植版の結果として報告する。公式全サブセットと同等のスコアとは扱えない。 |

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

参照環境で確認した初期収納関係に合わせ、タオルはホルダーに、スプレーボトルはカウンター上に配置した。浴槽内の配置高さは内底に合わせて指定する。便器、タオル、スプレーボトルは SimReady Central の NVIDIA 公開モデルを参照し、浴槽はプロジェクト内の簡易 USD を使用する。これらのシーンも元の AI2-THOR アセットや接触挙動の再現には至っていない。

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
