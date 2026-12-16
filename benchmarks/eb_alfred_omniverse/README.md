# EB-ALFRED on Isaac Sim

## ローカル実行

リポジトリのルートで実行する。シミュレーターなしの再生とユニットテストには Python 3.10 以上を使用する。

```bash
python3 -m unittest discover -s benchmarks/eb_alfred_omniverse/tests -t .
python3 -m benchmarks.eb_alfred_omniverse.scripts.evaluate --output /tmp/eb-alfred-stub
```

Isaac Sim 5.1 の Python ランチャーを使う。既定の GPU は GPU 2。変更する場合は、Kit のログに表示される Vulkan デバイス番号を指定する。

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --backend isaac --gpu 2 --save-rgb --output /tmp/eb-alfred-isaac
```

## 公式データの変換・実行

[互換性仕様](docs/benchmark_compatibility.md)に記載したコミットとデータリビジョンをローカルに取得する。`EB_UPSTREAM` に公式コードのルート、`EB_DATASET` にデータセットのルートを設定する。以下は `base` の先頭タスクを変換する例。複数の `--split` を指定した場合、`--index` は各サブセットに適用される。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --splits-file "$EB_UPSTREAM/embodiedbench/envs/eb_alfred/data/splits/splits.json" \
  --data-root "$EB_DATASET" --split base --index 0 \
  --convert-only --output /tmp/eb-alfred-task.json
```

評価時は同じデータ引数を使い、`--convert-only` を外して `--output` にディレクトリを指定する。`--actions` には行動文字列または整数の JSON 配列か、エピソード ID をキーにした配列の辞書を渡せる。既定の再生列は [おたま洗浄](configs/ladle_replay.json) 用。任意のエージェントは `--agent package.module:factory` で指定する。ファクトリは試行ごとに呼ばれ、`agent(observation, language_skill_set)` を返す。エージェントが `None` を返すと試行を終了する。モデル温度などは `--agent-settings '{"temperature":0}'` でログに残す。

`episodes.jsonl` は初期 GC、行動ごとの応答・採点、終了理由、例外を含む。`summary.json` には全体・サブセット別の SR、GC、平均行動数を記録する。RGB は `--save-rgb` で最後の観測を保存する。入力行動の失敗はエピソード内で集計され、リセットやシミュレーターの例外は CLI の終了コードにも反映される。

## 固定互換性セット

`--compatibility-suite` は [固定マニフェスト](configs/compatibility_suite.json) の順序で、公式6サブセットの37試行を記録済みの行動列で実行する。上記のデータとアセットを準備し、各実行に別の出力ディレクトリを指定する。

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --compatibility-suite --backend isaac --gpu 2 --resolution 768 \
  --splits-file "$EB_UPSTREAM/embodiedbench/envs/eb_alfred/data/splits/splits.json" \
  --data-root "$EB_DATASET" --simready-root "$SIMREADY_ROOT" \
  --simready-central-root "$CENTRAL_ROOT" --residential-root "$RESIDENTIAL_ROOT" \
  --output /tmp/eb-alfred-suite

(
  cd "$EB_UPSTREAM" &&
  PYTHONPATH="$EB_UPSTREAM" xvfb-run -a -s "-screen 0 1280x1024x24" \
    python "$OMNI_ROOT/benchmarks/eb_alfred_omniverse/scripts/replay_reference.py" \
    --compatibility-suite --resolution 300 --output /tmp/eb-alfred-reference
)

python3 -m benchmarks.eb_alfred_omniverse.scripts.compare_replays \
  --episodes /tmp/eb-alfred-suite/episodes.jsonl \
  --reference-dir /tmp/eb-alfred-reference --require-match \
  --output /tmp/eb-alfred-comparison.json
```

参照側の `python` は公式環境の依存関係を導入した環境で起動し、`OMNI_ROOT` はこのリポジトリのルートに設定する。参照側は試行ごとに AI2-THOR を起動する。`--jobs 4` を指定すると4試行を並列に実行する。`--require-match` を指定すると、参照の不足や行動応答・途中採点・終了理由の不一致が終了コードに反映される。

## 対応シーンと参照比較

FloorPlan4・7・15・16・17・19 のキッチン、FloorPlan408・419・422 の浴室、FloorPlan201・204・207・213・218・223・224・229 のリビング、FloorPlan302・304・313・326・329 の寝室に対応する。以下の行動ファイルを `--actions` で指定する。

| 分割とインデックス | フロア | 再生ファイル |
| --- | --- | --- |
| `base[0]` | FloorPlan4 | `configs/ladle_replay.json` |
| `base[1]` | FloorPlan15 | `configs/spoon_plate_replay.json` |
| `base[2]` | FloorPlan408 | `configs/toilet_paper_replay.json` |
| `base[3]` | FloorPlan419 | `configs/hand_towel_replay.json` |
| `base[4]` | FloorPlan422 | `configs/spray_bottle_replay.json` |
| `base[5]` | FloorPlan7 | `configs/butter_knife_cup_replay.json` |
| `base[6]` | FloorPlan218 | `configs/remote_light_replay.json` |
| `base[7]` | FloorPlan4 | `configs/spatula_replay.json` |
| `base[8]` | FloorPlan223 | `configs/pillow_light_replay.json` |
| `base[9]` | FloorPlan304 | `configs/cd_bottom_drawer_replay.json` |
| `base[10]` | FloorPlan16 | `configs/lettuce_clean_replay.json` |
| `base[11]` | FloorPlan326 | `configs/watch_bowl_shelf_replay.json` |
| `base[13]` | FloorPlan201 | `configs/bowl_coffee_table_replay.json` |
| `base[14]` | FloorPlan224 | `configs/newspaper_sofa_replay.json` |
| `base[15]` | FloorPlan19 | `configs/lettuce_slice_clean_replay.json` |
| `base[16]` | FloorPlan204 | `configs/keys_light_replay.json` |
| `base[17]` | FloorPlan302 | `configs/books_desk_replay.json` |
| `base[18]` | FloorPlan329 | `configs/mug_nightstand_replay.json` |
| `base[20]` | FloorPlan207 | `configs/keys_shelf_replay.json` |
| `base[23]` / `[29]` | FloorPlan213 | `configs/remote_light_replay.json` |
| `base[24]` | FloorPlan229 | `configs/book_sofa_replay.json` |
| `base[31]` | FloorPlan313 | `configs/books_desk_replay.json` |
| `common_sense[5]` / `complex_instruction[6]` | FloorPlan218 | `configs/remote_light_replay.json` |
| `spatial[7]` / `[17]` | FloorPlan422・16 | `configs/spray_bottle_replay.json` / `configs/lettuce_clean_replay.json` |
| `visual_appearance[22]` / `[40]` / `[47]` / `[48]` | FloorPlan223・7・15・224 | `configs/pillow_light_replay.json` / `configs/butter_knife_cup_replay.json` / `configs/spoon_plate_replay.json` / `configs/newspaper_sofa_replay.json` |
| `long_horizon[3]` / `[22]` | FloorPlan19 | `configs/bread_slice_heat_fridge_replay.json` |
| `long_horizon[5]` | FloorPlan15 | `configs/lettuce_slice_cool_replay.json` |
| `long_horizon[9]` | FloorPlan17 | `configs/apple_slice_heat_replay.json` |
| `long_horizon[30]` | FloorPlan4 | `configs/tomato_replay.json` |
| `long_horizon[44]` | FloorPlan15 | `configs/tomato_slice_heat_replay.json` |

公式環境で作成した参照 JSON と移植版ログをまとめて比較できる。`--reference` は複数指定できる。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.compare_replays \
  --episodes /tmp/eb-alfred-isaac/episodes.jsonl \
  --reference /tmp/eb-reference-ladle.json --output /tmp/eb-comparison.json
```

## 対応シーンの追加

`isaac_sim/` の `kitchen.usda`、`bathroom.usda`、`living_room.usda`、`bedroom.usda` が室内シェルを定義する。同名の JSON が対応フロア、対象の ID、カテゴリ、配置、サイズ、操作能力を定義する。外観には取得済みの USD アセットを優先し、Isaac Sim で物体ごとに USD prim と衝突形状を生成する。可搬物には 0.2 kg の質量属性を付与する。新規シーンでは公式タスクの初期配置と加工状態を対照実行で調べ、初期状態を更新し、再生列と検証結果を互換性仕様に記録する。

## NVIDIA SimReady アセットで描画する

NVIDIA の **SimReady Furniture & Misc Assets Pack** を展開し、展開先のルートを `--simready-root` または環境変数 `EB_ALFRED_SIMREADY_ROOT` で指定する。ルートの直下に `Assets/simready_content/common_assets/props/` と `Assets/simready_content/materials/` を含める。共有材料を含めて展開し、フォルダ構成を維持する。検証には既存の `SimReady_Furniture_Misc_01_NVD_10010.zip` の展開物を使った。[Isaac Sim 5.1 アセットの概要](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/assets/usd_assets_overview.html)・[NVIDIA ダウンロードページ](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html#simready-furniture-misc-assets-pack)

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --backend isaac --gpu 2 --simready-root /path/to/extracted-pack \
  --save-rgb --output /tmp/eb-alfred-simready
```

食卓・戸棚・ボウル・皿・へら・スプーンに対応する USD を、その依存ファイルとともに元の相対パスで利用する。アセットは実行時にローカルの展開先から参照する。描画モデルが見つからない物体には簡易形状を使う。採点や衝突判定にはベンチマークの状態と衝突形状を使う。試行ログの `visual_assets` に実際に使用した USD の相対パスが記録される。パック付属のライセンス文書も参照する。[NVIDIA Omniverse 利用条件](https://docs.omniverse.nvidia.com/platform/latest/common/NVIDIA_Omniverse_License_Agreement.html)

旧版パックの `SimPBR.mdl` が `baking_annotations` を解決できず、モデルが赤く表示される場合は、ローカルの展開先に Isaac Sim 5.1 付属のモジュールを追加する。以下の `SIMREADY_ROOT` は展開先のルート。

```bash
cp -n "$ISAAC_SIM_ROOT/kit/mdl/core/Base/baking_annotations.mdl" \
  "$SIMREADY_ROOT/Assets/simready_content/materials/"
```

## SimReady Central のアセットを追加する

[SimReady Central](https://huggingface.co/spaces/nvidia/simready-central) に掲載されている NVIDIA の公開データセットから、おたま、シンク、水栓、電子レンジ、冷蔵庫、タオル、便器、スプレーボトル、コーヒーテーブル、ソファ、本、マグ、棚、リンゴ、パン、トマト、包丁、バターナイフ、カップ、キーホルダー、ゴミ箱、紙ロール、トイレットペーパーホルダーを取得できる。取得スクリプトはデータセットのリビジョンを固定し、NVIDIA の23モデルの USD、描画用依存ファイル、各モデルのライセンスを取得する。この組み合わせのダウンロードは約 2.3 GiB。NVIDIA のモデルは CC BY 4.0。卓上ランプには同じ取得コマンドで ProjectSim by Kaedim の CC BY 4.0 モデルも取得する。以下の例では Furniture & Misc パックも同時に指定している。[NVIDIA データセットとライセンス](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844)

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.download_central_assets \
  --output "$CENTRAL_ROOT"

env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --backend isaac --gpu 2 --simready-central-root "$CENTRAL_ROOT" \
  --simready-root "$SIMREADY_ROOT" --save-rgb --output /tmp/eb-alfred-central
```

`--simready-central-root` の既定値は環境変数 `EB_ALFRED_SIMREADY_CENTRAL_ROOT`。Central のルートだけでも実行できる。参照時にモデルをシーンの寸法へ合わせ、PhysX・Newton・MuJoCo のアセット固有バリアントは無効にする。ログの `visual_assets` には実際に使用したモデル、データセット名、リビジョンが残る。

| 用途 | NVIDIA のアセット ID |
| --- | --- |
| おたま | `utensil_ladle_stainlessSteel_c01` |
| シンク | `fixture_sink_basin_b01` |
| 水栓 | `fixture_faucet_stainless_a01` |
| 電子レンジ | `appliance_microwave_a01` |
| 冷蔵庫 | `appliance_refrigerator_a01` |
| タオル | `cleaning_towel_hanged_f01` |
| 便器 | `sanitary_toilet_wallMounted_a01` |
| スプレーボトル | `cleaning_windowSpray_a01` |
| コーヒーテーブル | `furniture_coffeeTable_a01` |
| ソファ | `sofa_visitor_a01` |
| 本 | `decor_book_b02` |
| マグ | `dishware_mug_coffee_a01` |
| 棚 | `storage_shelf_basic_a01` |
| リンゴ | `food_produce_apple_b01` |
| パン | `food_prepared_bread_multigrain_a01` |
| トマト | `food_produce_tomato_a01` |
| 包丁 | `kitchenware_knife_a01` |
| バターナイフ | `dishware_cutlery_knife_a01` |
| カップ | `kitchenware_cup_a01` |
| キーホルダー | `misc_keyBunch_modern_a01` |
| ゴミ箱 | `trashCan_office_beige_a03` |
| トイレットペーパー（紙ロールを縮尺調整） | `consumable_paperTowel_roll_a01` |
| トイレットペーパーホルダー | `fixture_toiletPaperHolder_double_a01` |

卓上ランプの出典は [ProjectSim by Kaedim の Desk Lamp](https://huggingface.co/datasets/projectsim/simready-articulated-objects-sample/tree/09db7dcf6b0df573ce46b301245324fbdc326314/assets/desk_lamp)。

## NVIDIA Residential パックを追加する

`Residential_NVD@10012.zip` を展開し、`Assets/ArchVis/Residential/` を含むルートを評価 CLI の `--residential-root "$RESIDENTIAL_ROOT"` または環境変数 `EB_ALFRED_RESIDENTIAL_ROOT` に指定する。必要なモデルとテクスチャだけを展開する場合は、以下の例のように ZIP 内の相対パスを保持する。利用条件はパック同梱のライセンスを参照する。[NVIDIA のダウンロードページ](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html#residential-assets-pack)

```bash
unzip 'Residential_NVD@10012.zip' \
  'Assets/ArchVis/Residential/Furniture/Beds/Daybed.usd' \
  'Assets/ArchVis/Residential/Furniture/Beds/Textures/*' \
  'Assets/ArchVis/Residential/Furniture/Sofas/Lemay/LemayBackPillow.usd' \
  'Assets/ArchVis/Residential/Furniture/Sofas/Lemay/Textures/LemayBackPillow_*' \
  'Assets/ArchVis/Residential/Lighting/Floor Lamps/FloorLamp.usd' \
  'Assets/ArchVis/Residential/Lighting/Floor Lamps/Textures/FloorLamp_*' \
  'PACKAGE-LICENSES/Residential_NVD-license.txt' -d "$RESIDENTIAL_ROOT"
```

ベッド、クッション、フロアランプはこのパックを優先する。該当する USD が展開先にない場合は同梱の外観を使用する。評価ログの `visual_assets` にパック名と参照パスが記録される。

## 床・壁のテクスチャ

キッチンは木床と塗装プラスター壁、浴室は床タイルと白い壁タイルを使用する。テクスチャはリポジトリ内にあり、Isaac Sim で追加の取得手順は不要。[出典とライセンス](isaac_sim/textures/README.md)

FloorPlan419 の浴槽にはプロジェクトで作成した `isaac_sim/props/bathtub.usda` を使用する。浴槽への配置では内底の高さを使う。

リビングのリモコンと新聞には同梱の USD を使用する。照明のオン・オフは USD のライト強度に同期する。

寝室の机は SimReady Furniture & Misc の `desk_01` を参照する。引き出し、CD、腕時計は同梱の USD を使用する。FloorPlan304 では下段の `Drawer_3` を開けると引き出しと内容物が手前に移動する。

切った食材は切片ごとに把持・配置・加工する。レタスには独自 USD を使う。SimReady の電子レンジと冷蔵庫では、論理開閉状態を扉のヒンジ回転へ反映する。
