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

`--compatibility-suite` は [固定マニフェスト](configs/compatibility_suite.json) の順序で、公式6サブセットの全300試行（各50試行）を記録済みの行動列で実行する。上記のデータとアセットを準備し、各実行に別の出力ディレクトリを指定する。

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

FloorPlan1・2・3・4・6・7・8・11・12・13・14・15・16・17・18・19・20・21・23・24・25・26・27・28・30 のキッチン、FloorPlan401・402・403・405・407・408・409・410・412・413・414・415・417・418・419・422・423・426・427・428・429 の浴室、FloorPlan201・202・203・204・206・207・212・213・214・216・218・223・224・229 のリビング、FloorPlan302・303・304・309・310・311・313・316・323・324・326・327・329 の寝室に対応する。以下の行動ファイルを `--actions` で指定する。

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
| `base[12]` | FloorPlan412 | `configs/soap_toilet_replay.json` |
| `base[13]` | FloorPlan201 | `configs/bowl_coffee_table_replay.json` |
| `base[14]` | FloorPlan224 | `configs/newspaper_sofa_replay.json` |
| `base[15]` | FloorPlan19 | `configs/lettuce_slice_clean_replay.json` |
| `base[16]` / `[33]` | FloorPlan204 | `configs/keys_light_replay.json` |
| `base[17]` / `[30]` | FloorPlan302 | `configs/books_desk_replay.json` |
| `base[18]` | FloorPlan329 | `configs/mug_nightstand_replay.json` |
| `base[19]` | FloorPlan401 | `configs/soap_cart_replay.json` |
| `base[20]` | FloorPlan207 | `configs/keys_shelf_replay.json` |
| `base[21]` | FloorPlan19 | `configs/plate_clean_counter_replay.json` |
| `base[22]` | FloorPlan27 | `configs/apple_slice_clean_table_replay.json` |
| `base[23]` / `[29]` | FloorPlan213 | `configs/remote_light_replay.json` |
| `base[24]` | FloorPlan229 | `configs/book_sofa_replay.json` |
| `base[25]` | FloorPlan311 | `configs/pencil_bowl_dresser_replay.json` |
| `base[26]` | FloorPlan20 | `configs/tomato_slice_clean_microwave_replay.json` |
| `base[27]` / `[37]` | FloorPlan23 | `configs/butter_knife_cup_table_replay.json` |
| `base[28]` | FloorPlan19 | `configs/lettuce_clean_fridge_replay.json` |
| `base[31]` | FloorPlan313 | `configs/books_desk_replay.json` |
| `base[32]` | FloorPlan326 | `configs/watch_bowl_side_table_replay.json` |
| `base[39]` | FloorPlan311 | `configs/credit_cards_dresser_replay.json` |
| `base[34]` | FloorPlan24 | `configs/apple_slice_pot_fridge_replay.json` |
| `base[35]` | FloorPlan324 | `configs/phone_bed_replay.json` |
| `base[36]` | FloorPlan405 | `configs/cloth_clean_cabinet_replay.json` |
| `base[38]` | FloorPlan17 | `configs/spatula_pan_counter_replay.json` |
| `base[42]` / `[49]` | FloorPlan8 | `configs/ladle_clean_counter_replay.json` |
| `base[43]` | FloorPlan6 | `configs/spoon_cup_sink_replay.json` |
| `base[44]` | FloorPlan212 | `configs/watering_can_light_replay.json` |
| `base[46]` | FloorPlan3 | `configs/knife_side_table_replay.json` |
| `base[47]` | FloorPlan224 | `configs/newspapers_drawer_replay.json` |
| `base[48]` | FloorPlan202 | `configs/keys_sofa_replay.json` |
| `base[40]` | FloorPlan408 | `configs/hand_towel_replay.json` |
| `base[41]` / `[45]` | FloorPlan427 | `configs/sponge_clean_bathtub_replay.json` |
| `common_sense[48]` / `spatial[12]` | FloorPlan327 | `configs/keys_desk_lamp_replay.json` |
| `common_sense[43]` | FloorPlan311 | `configs/pen_mug_dresser_replay.json` |
| `common_sense[40]` | FloorPlan224 | `configs/box_dresser_replay.json` |
| `common_sense[5]` / `complex_instruction[6]` | FloorPlan218 | `configs/remote_light_replay.json` |
| `spatial[0]` / `visual_appearance[29]` | FloorPlan27・16 | `configs/ladle_sink_table_replay.json` |
| `spatial[11]` | FloorPlan27 | `configs/knife_mug_table_replay.json` |
| `visual_appearance[33]` | FloorPlan16 | `configs/butter_knife_clean_table_replay.json` |
| `spatial[1]` | FloorPlan429 | `configs/spray_bottles_toilet_replay.json` |
| `spatial[13]` | FloorPlan407 | `configs/spray_bottles_cabinet_replay.json` |
| `spatial[20]` | FloorPlan402 | `configs/soap_clean_cabinet_replay.json` |
| `spatial[41]` | FloorPlan403 | `configs/sponge_clean_counter_replay.json` |
| `spatial[35]` / `[36]` | FloorPlan414 | `configs/soap_bottle_cabinet_replay.json` |
| `spatial[23]` / `[24]` / `[25]` | FloorPlan423 | `configs/toilet_paper_drawer_replay.json` |
| `spatial[29]` / `visual_appearance[27]` / `[28]` | FloorPlan18 | `configs/knives_drawer_replay.json` |
| `spatial[30]` | FloorPlan429 | `configs/candle_toilet_replay.json` |
| `spatial[4]` | FloorPlan309 | `configs/pen_mug_desk_replay.json` |
| `spatial[3]` | FloorPlan409 | `configs/soap_drawer_replay.json` |
| `spatial[5]` / `[43]` | FloorPlan413 | `configs/spray_bottle_cabinet_413_replay.json` / `configs/spray_bottle_vanity_cabinet_replay.json` |
| `spatial[8]` | FloorPlan417 | `configs/soap_sink_cabinet_toilet_replay.json` |
| `spatial[27]` | FloorPlan428 | `configs/soap_clean_second_sink_toilet_replay.json` |
| `spatial[38]` | FloorPlan410 | `configs/soap_clean_toilet_replay.json` |
| `spatial[9]` | FloorPlan8 | `configs/apple_slice_pan_counter_replay.json` |
| `spatial[22]` | FloorPlan23 | `configs/fork_cup_table_replay.json` |
| `spatial[26]` | FloorPlan405 | `configs/cloth_bathtub_replay.json` |
| `spatial[32]` | FloorPlan329 | `configs/book_bedroom_side_table_replay.json` |
| `spatial[40]` | FloorPlan419 | `configs/spray_bottles_garbage_replay.json` |
| `spatial[47]` | FloorPlan16 | `configs/ladle_plate_cabinet_replay.json` |
| `spatial[49]` | FloorPlan415 | `configs/spray_bottle_toilet_replay.json` |
| `spatial[45]` | FloorPlan311 | `configs/mug_dresser_replay.json` |
| `spatial[7]` / `[17]` | FloorPlan422・16 | `configs/spray_bottle_replay.json` / `configs/lettuce_clean_replay.json` |
| `visual_appearance[16]` | FloorPlan204 | `configs/vases_desk_replay.json` |
| `visual_appearance[6]` / `[7]` / `[8]` | FloorPlan303 | `configs/vase_desk_lamp_replay.json` |
| `visual_appearance[20]` / `[21]` | FloorPlan18 | `configs/fork_mug_table_replay.json` |
| `visual_appearance[30]` | FloorPlan310 | `configs/pencil_desk_replay.json` |
| `visual_appearance[49]` | FloorPlan418 | `configs/soap_bars_garbage_replay.json` |
| `visual_appearance[2]` | FloorPlan415 | `configs/soap_bottles_drawer_replay.json` |
| `visual_appearance[43]` | FloorPlan303 | `configs/cloth_desk_lamp_replay.json` |
| `visual_appearance[4]` | FloorPlan402 | `configs/spray_bottles_toilet_402_replay.json` |
| `visual_appearance[34]` | FloorPlan14 | `configs/pans_counter_replay.json` |
| `visual_appearance[10]` | FloorPlan316 | `configs/bowl_desk_lamp_replay.json` |
| `visual_appearance[5]` / `[37]` | FloorPlan207・206 | `configs/credit_card_floor_light_replay.json` |
| `visual_appearance[32]` | FloorPlan302 | `configs/pillow_desk_lamp_replay.json` |
| `visual_appearance[36]` | FloorPlan329 | `configs/mug_bedroom_side_table_replay.json` |
| `visual_appearance[22]` / `[40]` / `[47]` / `[48]` | FloorPlan223・7・15・224 | `configs/pillow_light_replay.json` / `configs/butter_knife_cup_replay.json` / `configs/spoon_plate_replay.json` / `configs/newspaper_sofa_replay.json` |
| `long_horizon[0]` | FloorPlan11 | `configs/apple_slice_heat_garbage_replay.json` |
| `long_horizon[2]` | FloorPlan12 | `configs/tomato_slice_heat_counter_replay.json` |
| `long_horizon[1]` / `[4]` / `[29]` | FloorPlan30 | `configs/apple_slice_heat_sink_replay.json` |
| `long_horizon[13]` / `[20]` / `[32]` / `[35]` / `[39]` | FloorPlan18 | `configs/apple_slice_heat_fridge_18_replay.json` |
| `long_horizon[23]` | FloorPlan18 | `configs/apple_slice_cool_table_replay.json` |
| `long_horizon[25]` / `[38]` | FloorPlan18 | `configs/potato_slice_cool_microwave_replay.json` |
| `long_horizon[11]` | FloorPlan26 | `configs/apple_slice_heat_fridge_replay.json` |
| `long_horizon[12]` / `[41]` | FloorPlan21 | `configs/apple_slice_cool_side_table_replay.json` |
| `long_horizon[42]` / `[45]` | FloorPlan2 | `configs/tomato_slice_heat_counter_2_replay.json` |
| `long_horizon[6]` | FloorPlan26 | `configs/bread_slice_heat_table_replay.json` |
| `long_horizon[26]` | FloorPlan2 | `configs/lettuce_slice_cool_replay.json` |
| `long_horizon[7]` | FloorPlan11 | `configs/bread_slice_cool_microwave_replay.json` |
| `long_horizon[16]` | FloorPlan12 | `configs/tomato_slice_cool_microwave_replay.json` |
| `long_horizon[14]` | FloorPlan25 | `configs/apple_slice_cool_garbage_replay.json` |
| `long_horizon[3]` / `[22]` / `[27]` | FloorPlan19 | `configs/bread_slice_heat_fridge_replay.json` |
| `long_horizon[5]` | FloorPlan15 | `configs/lettuce_slice_cool_replay.json` |
| `long_horizon[9]` / `[17]` | FloorPlan17 | `configs/apple_slice_heat_replay.json` |
| `long_horizon[21]` | FloorPlan14 | `configs/apple_slice_heat_counter_replay.json` |
| `long_horizon[30]` | FloorPlan4 | `configs/tomato_replay.json` |
| `long_horizon[33]` | FloorPlan15 | `configs/potato_slice_heat_garbage_replay.json` |
| `long_horizon[40]` | FloorPlan16 | `configs/tomato_slice_heat_garbage_replay.json` |
| `long_horizon[44]` | FloorPlan15 | `configs/tomato_slice_heat_replay.json` |

追加した別指示の試行と、再利用する行動ファイルおよび repeat index は[固定マニフェスト](configs/compatibility_suite.json)を参照する。

| 追加試行 | フロア | 再生ファイル |
| --- | --- | --- |
| `long_horizon[8]` / `[10]` / `[15]` / `[28]` / `[34]` / `[49]` | FloorPlan1 | `configs/lettuce_slices_fridge_replay.json` |
| `common_sense[47]` | FloorPlan13 | `configs/spatulas_drawer_replay.json` |
| `spatial[31]` | FloorPlan423 | `configs/soap_clean_drawer_replay.json` |
| `spatial[39]` / `visual_appearance[19]` | FloorPlan214 | `configs/remote_box_armchair_replay.json` / `configs/remote_box_shelf_replay.json` |
| `visual_appearance[3]` / `[11]` | FloorPlan28 | `configs/spatula_bowl_side_table_replay.json` / `configs/knife_bowl_side_table_replay.json` |
| `visual_appearance[14]` | FloorPlan1 | `configs/sponge_pot_sink_replay.json` |
| `visual_appearance[25]` / `[26]` | FloorPlan28 | `configs/tomato_pan_table_replay.json` / `configs/potato_pot_table_28_replay.json` |
| `visual_appearance[41]` | FloorPlan21 | `configs/potato_pot_table_replay.json` |
| `visual_appearance[42]` | FloorPlan323 | `configs/cards_safe_replay.json` |
| `long_horizon[31]` | FloorPlan13 | `configs/potato_cool_sink_replay.json` |
| `spatial[2]` | FloorPlan26 | `configs/mug_clean_coffee_machine_replay.json` |
| `spatial[19]` | FloorPlan303 | `configs/baseball_bat_lamp_replay.json` |
| `spatial[34]` | FloorPlan203 | `configs/remotes_ottoman_replay.json` |
| `spatial[37]` | FloorPlan414 | `configs/plunger_cabinet_replay.json` |
| `spatial[42]` | FloorPlan216 | `configs/statue_lamp_replay.json` |
| `visual_appearance[9]` | FloorPlan426 | `configs/tissue_boxes_toilet_replay.json` |
| `visual_appearance[39]` | FloorPlan324 | `configs/racket_lamp_replay.json` |

公式環境で作成した参照 JSON と移植版ログをまとめて比較できる。`--reference` は複数指定できる。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.compare_replays \
  --episodes /tmp/eb-alfred-isaac/episodes.jsonl \
  --reference /tmp/eb-reference-ladle.json --output /tmp/eb-comparison.json
```

## 対応シーンの追加

`isaac_sim/` の `kitchen.usda`、`bathroom.usda`、`living_room.usda`、`bedroom.usda` が室内シェルを定義する。同名の JSON が対応フロア、対象の ID、カテゴリ、配置、サイズ、操作能力を定義する。外観には取得済みの USD アセットを優先し、Isaac Sim で物体ごとに USD prim と衝突形状を生成する。可搬物には 0.2 kg の質量属性を付与する。新規シーンでは公式タスクの初期配置と加工状態を対照実行で調べ、初期状態を更新し、再生列と検証結果を互換性仕様に記録する。

公式130軌跡の初期メタデータから補完した物体は `isaac_sim/reference_additions.json` に、公式到達可能範囲を基にした全73フロアの室内寸法は `isaac_sim/reference_room_bounds.json` に保持する。補完物体には既存の公開モデルを再利用し、収納時の空き位置探索と Cup/Mug の内底の配置を適用する。取得・再生成方法、検証結果、公式環境との残存差は [食材以外の品質改善計画・実施結果](docs/asset_quality_improvement_plan.md#実施結果2026-12-18) に記録した。

追加の `isaac_sim/reference_refinements.json` には、公式の不足個体、独立した収納部、窓開口、公式に対応する初期カメラ姿勢を保存する。描画は既存モデルを再利用し、収納の部品ごとの表示形状も共有する。[追加実装と再生成方法](docs/asset_quality_improvement_plan.md)

`isaac_sim/reference_completion.json` には、公式 Unity シーンから測定した出入口、追加の物体補完、家具と収納物の配置更新を保存する。[物体不足・出入口・重なりの追加改善](docs/asset_quality_improvement_plan.md#物体不足出入口収納物の追加改善)

`isaac_sim/reference_finished.json` は残存不足個体の全補完、測定壁区間からの間仕切り開口、外周壁位置と家具の調整を保持する。[全補完と出入口の干渉解消](docs/asset_quality_improvement_plan.md#残存不足の全補完と出入口の干渉解消)

`isaac_sim/reference_entrance_refinement.json` と `isaac_sim/reference_storage_refinement.json` は出入口の位置誤差を1.5m以内に調整し、残存していた54個の公式収納先カテゴリを復元する。[出入口・収納先の追加修正](docs/asset_quality_improvement_plan.md#出入口の位置誤差上限と収納先の追加修正)

`isaac_sim/reference_entrance_alignment.json` は、公式位置からの誤差0.8m超の出入口73箇所を追加調整する。全174箇所の位置誤差は0.8m以下である。[出入口の追加整合](docs/asset_quality_improvement_plan.md#出入口の位置誤差を08m以下に調整)

## NVIDIA SimReady アセットで描画する

NVIDIA の **SimReady Furniture & Misc Assets Pack** を展開し、展開先のルートを `--simready-root` または環境変数 `EB_ALFRED_SIMREADY_ROOT` で指定する。ルートの直下に `Assets/simready_content/common_assets/props/` と `Assets/simready_content/materials/` を含める。共有材料を含めて展開し、フォルダ構成を維持する。検証には既存の `SimReady_Furniture_Misc_01_NVD_10010.zip` の展開物を使った。[Isaac Sim 5.1 アセットの概要](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/assets/usd_assets_overview.html)・[NVIDIA ダウンロードページ](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html#simready-furniture-misc-assets-pack)

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --backend isaac --gpu 2 --simready-root /path/to/extracted-pack \
  --save-rgb --output /tmp/eb-alfred-simready
```

食卓・収納家具・ボウル・皿・へら・スプーンに対応する USD を、その依存ファイルとともに元の相対パスで利用する。アセットは実行時にローカルの展開先から参照する。描画モデルが見つからない物体には簡易形状を使う。採点や衝突判定にはベンチマークの状態と衝突形状を使う。試行ログの `visual_assets` に実際に使用した USD の相対パスが記録される。パック付属のライセンス文書も参照する。[NVIDIA Omniverse 利用条件](https://docs.omniverse.nvidia.com/platform/latest/common/NVIDIA_Omniverse_License_Agreement.html)

旧版パックの `SimPBR.mdl` が `baking_annotations` を解決できず、モデルが赤く表示される場合は、ローカルの展開先に Isaac Sim 5.1 付属のモジュールを追加する。以下の `SIMREADY_ROOT` は展開先のルート。

```bash
cp -n "$ISAAC_SIM_ROOT/kit/mdl/core/Base/baking_annotations.mdl" \
  "$SIMREADY_ROOT/Assets/simready_content/materials/"
```

## SimReady Central のアセットを追加する

[SimReady Central](https://huggingface.co/spaces/nvidia/simready-central) に掲載されている NVIDIA の公開データセットから、おたま、シンク、水栓、電子レンジ、冷蔵庫、タオル、スプレーボトル、コーヒーテーブル、ソファ、本、マグ、棚、リンゴ、パン、トマト、包丁、バターナイフ、カップ、キーホルダー、ゴミ箱、トイレットペーパーホルダー、固形石けん、ワゴン、食器用スポンジ、鉛筆、布巾、片手鍋、銅鍋、卓上コンロ、厨房用アイランドを取得できる。取得スクリプトはデータセットのリビジョンを固定し、NVIDIA のモデルの USD、描画用依存ファイル、各モデルのライセンスを取得する。この組み合わせのダウンロードは約 3.2 GiB。NVIDIA のモデルは CC BY 4.0。卓上ランプには同じ取得コマンドで ProjectSim by Kaedim の CC BY 4.0 モデルも取得する。以下の例では Furniture & Misc パックも同時に指定している。[NVIDIA データセットとライセンス](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844)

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
| 食器用スポンジ | `cleaning_sponge_b01` |
| 布巾 | `cleaning_cloth_crumpled_a01` |
| 鉛筆 | `stationery_pencil_watercolor_yellow_a01` |
| 片手鍋 | `cookware_saucePan_aged_a01` |
| 銅鍋 | `cookware_pot_copper_c01` |
| 卓上コンロ | `appliance_gasStove_table_a01` |
| 固形石けん | `cleaning_barSoap_a01` |
| ワゴン | `equipment_mechanic_work_tray_cart_i01` |
| ゴミ箱 | `trashCan_office_beige_a03` |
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
  'Assets/ArchVis/Residential/Furniture/Chairs/Bevo_Ottoman.usd' \
  'Assets/ArchVis/Residential/Furniture/Chairs/Textures/BevoOttoman_*' \
  'Assets/ArchVis/Residential/Decor/Statues/MarbleBust01.usd' \
  'Assets/ArchVis/Residential/Decor/Statues/textures/MarbleBust_*' \
  'PACKAGE-LICENSES/Residential_NVD-license.txt' -d "$RESIDENTIAL_ROOT"
```

ベッド、クッション、フロアランプ、オットマン、胸像はこのパックを優先する。該当する USD が展開先にない場合は同梱の外観または簡易形状を使用する。評価ログの `visual_assets` にパック名と参照パスが記録される。

## 床・壁のテクスチャ

キッチンは木床と塗装プラスター壁、浴室は床タイルと白い壁タイルを使用する。テクスチャはリポジトリ内にあり、Isaac Sim で追加の取得手順は不要。[出典とライセンス](isaac_sim/textures/README.md)

浴槽には Grab3D のモデルを使用し、浴槽への配置では内底の高さを使う。

リビングのリモコン、新聞、テレビ台には Grab3D のモデルを使用する。FloorPlan212 は既存の棚と照明に、Grab3D の [CC0 じょうろ USDZ](isaac_sim/props/grab3d_watering_can/README.md) を組み合わせる。照明のオン・オフは USD のライト強度に同期する。

寝室の机は SimReady Furniture & Misc の `desk_01` を参照する。引き出し、CD、腕時計には Grab3D のモデルを使用する。FloorPlan304 では下段の `Drawer_3` を開けると引き出しと内容物が手前に移動する。

切った食材は切片ごとに把持・配置・加工する。レタスは Grab3D の元モデルから分離した葉を使用する。リンゴ、パン、トマト、ジャガイモは NVIDIA SimReady の元メッシュを切断し、元の外皮テクスチャと断面の写真テクスチャを使用する。電子レンジ、冷蔵庫、金庫では、論理開閉状態を扉のヒンジ回転へ反映する。

バット、テニスラケット、ラバーカップ、ティッシュ箱、コーヒーメーカーには同梱した Grab3D の CC0 USDZ を使用する。出典とファイルの SHA-256 は `isaac_sim/props/grab3d_*/README.md` に記載する。


## 全フロアの既存アセット

公式固定セットの73フロアでは、SimReady Furniture & Misc、SimReady Central、NVIDIA Residential と同梱の CC0 モデルを使う。描画モデルの実際の参照先は各試行ログの `visual_assets` で確認できる。

| 対象 | 既存モデルの使い方 |
| --- | --- |
| カウンター | Grab3D のキッチンカウンターから、床置き用の収納付きモデルと既存の収納に載せる天板を取り出す。 |
| 金庫、CD、引き出し | Grab3D の金庫の扉を開閉する。CD はディスクを、引き出しは可動部分を取り出して使用する。 |
| クレジットカード、タオル掛け | Mint のカードと Kator Legaz のタオル掛けを USD に変換して同梱する。 [カードの出典](isaac_sim/props/mint_credit_card/README.md) · [タオル掛けの出典](isaac_sim/props/katorlegaz_towel_rack/README.md) |

切断後の外観には、既存モデルの元メッシュから生成した [食材切片](isaac_sim/props/derived_food_slices/README.md) を使う。

配布パックを省略した場合は Grab3D やスミソニアンの公開モデルを含む同梱アセットを使う。便器はタンク付きの同梱モデルを使い、タンクのふたに配置する。壁・床の輪郭は室内シェルで保持し、表面には既存の Poly Haven テクスチャを使う。[同梱アセットの出典](isaac_sim/props/fallback/README.md)

## 配置・収納の照合

シンク下に支持家具がない場合は、Grab3D の収納付きシンクまたは洗面台を流しの高さに合わせる。戸棚は Grab3D の扉付きモデルを参照し、開閉時に扉だけを動かす。FloorPlan414 のラバーカップは中段のない戸棚に立てて置く。トイレットペーパーには既存のパックから取り出した1巻を使う。ベッド、フロアランプ、クッション、鍵の同梱代替モデルにも既存アセットを使う。

`audit_placements` は公式ログと移植版ログから配置・落下操作の成否を照合する。配置後の軸平行プロキシについて、支持面との隙間、水平のはみ出し、収納容器の上下方向の余裕、同じ容器に入った別の物体との重なりを記録する。曲面や空洞を持つ物体の接触には描画メッシュの確認も必要になる。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.audit_placements \
  --splits-file "$EB_UPSTREAM/embodiedbench/envs/eb_alfred/data/splits/splits.json" \
  --data-root "$EB_DATASET" --episodes /tmp/eb-alfred-suite/episodes.jsonl \
  --reference-dir /tmp/eb-alfred-reference --output /tmp/eb-alfred-placement-audit.json
```

AI2-THOR の配置後の物体姿勢と収納先も必要な場合は、参照再生に `--placement-metadata` を指定する。境界情報は参照環境がイベントに含めた項目を記録する。

## Phase 6 の物理ロボット評価

固定台座の Franka Panda と平行グリッパを使い、作業台上の石けんを目標区画へ移す。既存の NVIDIA Franka USD と RMPflow を使用する。石けんの把持形状は摩擦付きの動的な直方体で近似する。`find` は作業台上の対象を選び、`pick up` と `put down` はアプローチ、降下、把持、持ち上げ、運搬、解放、退避の関節動作を実行する。固定台座からの移動や家電の操作は物理トラックの対象外。

把持は両指の接触と保持したままの持ち上げで判定する。配置は目標区画に収まり静止したかを PhysX の状態から判定する。固定障害物を RMPflow に登録し、置き先が塞がれている場合は降下を拒否する。作業台や障害物との意図しない接触を検出した場合は軌道実行を止める。

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate_robot \
  --robot-usd /path/to/FrankaPanda/franka.usd --gpu 2 --repeat 2 --save-rgb \
  --output /tmp/eb-alfred-robot
```

Isaac Sim のアセットルートが利用できる環境では `--robot-usd` を省略できる。ローカルアセットでは Franka USD の相対依存パスを維持する。`robot-episodes.jsonl` に行動・接触・失敗コード・ステップ数・位置誤差、`robot-summary.json` に物理ロボットの成功率と失敗件数を記録する。障害物で塞がれた負例は期待した拒否の有無を確認し、通常ケースの成功率から除く。[Franka USD と制御 API](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html) · [RMPflow の障害物回避](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/manipulators/manipulators_rmpflow.html)

## EmbodiedBench からの GPT 評価

`embodiedbench.main` に `env=eb-alf-omniverse` を登録すると、EmbodiedBench の VLMPlanner から移植版を評価できる。公式固定セットのタスク指示・行動語彙・一人称 RGB・行動結果を使い、Isaac Sim を別の Python プロセスで GPU 2 に起動する。公式上流のプロンプトと few-shot 例を使用する。既存の AI2-THOR 用 `env=eb-alf` も利用できる。

### 登録

EmbodiedBench-AIST のローカルチェックアウトに対し、リポジトリのルートで一度実行する。公式の固定リビジョンから splits、軌跡データ、`embodiedbench/evaluator/config` を準備する。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.install_embodiedbench \
  --checkout "$EB_CHECKOUT" --splits-file "$EB_SPLITS_FILE" \
  --data-root "$EB_DATASET" --isaac-python "$ISAAC_SIM_ROOT/python.sh" \
  --prompt-root "$EB_UPSTREAM/embodiedbench/evaluator/config" \
  --simready-root "$SIMREADY_ROOT" --simready-central-root "$CENTRAL_ROOT" \
  --residential-root "$RESIDENTIAL_ROOT"
```

最後の3つのアセット指定は任意。インストーラーは EmbodiedBench の環境レジストリと専用 evaluator/config を追加する。同一設定での再実行が可能。環境変数 `OPENAI_API_KEY` を EmbodiedBench の実行環境に設定し、必要に応じて `OPENAI_BASE_URL` で API の接続先を指定する。

### 実行

```bash
cd "$EB_CHECKOUT"
source .venv/bin/activate
python -m embodiedbench.main env=eb-alf-omniverse model_name=gpt-5.6-luna exp_name=baseline
```

既定は公式6サブセットの300試行、500×500 RGB、GPU 2、seed 0。1試行を確認する場合は同じコマンドに `eval_sets='[base]' '+selected_indexes=[0]'` を追加する。Hydra では `+gpu=2`、`+seed=0`、`+output=/path/to/empty-directory` などで専用設定を指定できる。住人を含む AIST 独自タスク、物体検出枠、複数視点は対象外。

既定出力は本リポジトリの `benchmarks/eb_alfred_omniverse/results/embodiedbench/run-*/`。各試行の SR/GC と行動履歴を `episodes.jsonl`、集計を `summary.json`、モデル出力とトークン使用量を `planner.jsonl`、観測を `observations/`、Isaac Sim ログを `isaac.log` に保存する。
