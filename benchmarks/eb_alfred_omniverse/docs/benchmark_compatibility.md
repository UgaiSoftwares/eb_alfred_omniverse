# EB-ALFRED 互換性仕様

## 検証範囲と結果

公式6サブセットの各50試行、計300試行を、キッチン25・浴室21・リビング14・寝室13の計73フロアで検証した。固定した行動列を AI2-THOR と Isaac Sim 5.1.0 で再生し、初期 GC、各行動の成否・応答・途中採点、終了理由が全300試行で一致した。この結果は固定行動列の互換性を示す。視覚エージェントの自由実行では、外観やナビゲーションの違いが成績に影響し得る。[固定セットのマニフェスト](../configs/compatibility_suite.json)

| サブセット | 試行数 | SR | GC |
| --- | ---: | ---: | ---: |
| `base` | 50 | 100% | 100% |
| `common_sense` | 50 | 100% | 100% |
| `complex_instruction` | 50 | 100% | 100% |
| `long_horizon` | 50 | 98% | 99% |
| `spatial` | 50 | 100% | 100% |
| `visual_appearance` | 50 | 100% | 100% |
| **全体** | **300** | **99.67%** | **99.83%** |

外部アセットパックを指定せず、GPU 2、256×256、seed 0 でも全300試行を再検証した。初期配置の全オブジェクトに描画モデルが割り当てられた。使用モデルは各試行の `visual_assets` に記録される。[アセットの取得手順と出典](../README.md#全フロアの既存アセット)

## 固定した参照元

- EmbodiedBench はコミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`。README は旧版からの `find` のナビゲーション修正と SprayBottle 指示文の修正を記載している。[公式 README](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/README.md#eb-alfred)
- データは `json_2.1.0`、Hugging Face のリビジョン `af55cc721725ed058830fd7a8aee66c1f69efbaa`。データカードは Apache-2.0 と ALFRED 由来であることを明記している。試行 JSON と split はローカル入力として変換し、元データや元シーンのアセットを同梱しない。[データカード](https://huggingface.co/datasets/EmbodiedBench/EB-ALFRED/blob/af55cc721725ed058830fd7a8aee66c1f69efbaa/README.md)
- Isaac Sim は 5.1.0、実機検証は `5.1.0-rc.19+release.26219.9c81211b.gl` のスタンドアロン版。Isaac Lab は未使用。[Isaac Sim 5.1 カメラ API](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.sensors.camera/docs/index.html)
- カテゴリ名と順序は公式の行動語彙に対応する。継承元 ALFRED の MIT ライセンスを参照する。室内シェルに既存アセットを組み合わせ、衝突と採点には論理形状を使用する。[行動カテゴリ](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/utils.py)・[ALFRED ライセンス](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/LICENSE)

## 行動・観測・終了条件

- **行動**　公開語彙の整数インデックスか英語文字列を受け取る。語彙は `find a X`、`pick up the X`、配置・落下、開閉、オン・オフ、スライスの順に並ぶ。複数個体には `X_2` などの選択肢が付く。`find` は移動と視点変更を兼ね、配置先の選択にも使う。[公式環境](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/EBAlfEnv.py) · [公式行動実行](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/thor_connector.py)
- **観測**　`head_rgb`、`instruction`、`env_feedback` を返す。既定の一人称 RGB は 500×500、水平視野角は90度。スタブの RGB は `None`。
- **終了**　ゴールの全条件成立、30ステップ、または無効行動10回で終了する。成功時の応答は `Last action executed successfully.`、失敗時は `Last action is invalid.` に理由を続ける。seed はログに記録する。シーンの初期配置は固定されている。

### RGB の取得タイミング

シーンや物体の構成が変わった直後は、ストリーミング停止後に有効なフレームが3回続いてから RGB を返す。室内シェルの切り替えではレンダラーの累積状態をリセットする。視点や姿勢だけが変わる操作では最初の有効フレームを返す。描画待ちが30秒を超えた場合はシミュレーターの例外として記録する。[Omniverse Kit の描画・ストリーミング API](https://docs.omniverse.nvidia.com/kit/docs/omni.usd/latest/omni.usd/omni.usd.UsdContext.html)

## 採点

**GC** は各試行で成立した条件数を全条件数で割った値。**SR** は全条件が成立した試行で1、それ以外は0。全体と各サブセットは試行単位の算術平均で集計する。[公式ゴール述語](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/envs/eb_alfred/env/tasks.py) · [集計コード](https://github.com/EmbodiedBench/EmbodiedBench/blob/9be4e980e9cd6bcb38373cd4aab7c32724bdd401/embodiedbench/evaluator/summarize_result.py)

- 二物体タスクでは、同じ容器に入った対象の最大個数を数える。可搬容器では対象物と容器の親子関係も判定する。
- 加熱・冷却・洗浄では、配置、加工、同じ個体での両条件成立を個別に数える。スライス指定では切片の個数条件を加える。
- 照明タスクでは対象物の保持と、点灯中のランプの可視性を判定する。

## 既知の差異

| 項目 | 現在の動作と影響 |
| --- | --- |
| 描画 | 室内シェルと照明に、同梱モデルや指定された NVIDIA パックのアセットを組み合わせる。元のシーンとは形状、配置、配色に差がある。 |
| ナビゲーション | `find` は対象の前へ移動して視点を向ける。可視性は距離・方位・閉じた扉で判定する。到達可能グリッドの探索、描画上の遮蔽、移動時の衝突判定は未実装。 |
| 接触・収納 | 把持・配置・落下は論理状態から USD ポーズに反映する。電子レンジ、冷蔵庫、戸棚、金庫の対応モデルでは扉をヒンジで回転させる。PhysX の接触や一般的な収納容量は互換採点に反映せず、参照で確認した配置制約は試行別に設定する。 |
| 行動仕様 | 加工履歴は論理状態で管理する。切片は個体として扱い、形状と散らばり方を近似する。複数個体の選択や失敗理由にも一部近似がある。報酬は GC の増減で、公式の dense reward や専門家サブゴールによる独自の終了判定とは差がある。 |
| 対応データ | 元のシーン条件を変換結果に保持する。対応外フロアや必要カテゴリの不足はリセットエラーとして記録する。 |

### 配置・収納の照合

- 配置・落下482操作の成否が参照と一致した。唯一の参照側の拒否は、`long_horizon[30]`（FloorPlan4）でトマト切片を冷蔵庫に置く操作。AI2-THOR の低レベル応答は `No valid positions to place object found` だった。この試行の制約をシーン設定に反映し、両環境で最終 SR / GC が 0 / 0.5 となる。拒否を引き起こした具体的な形状・接触条件は未特定。
- 軸平行の論理形状では、水平のはみ出し46件と同一容器内の重なり84件を検出した。収納位置や形状を見直す際の目安として使う。冷蔵庫のジャガイモ切片とコーヒーメーカーのマグでは、描画メッシュと論理配置の高さに差が残る。
- シンクと便器の配置点は支持面に合わせて調整した。便器はタンク付きモデルを使い、ふたの上に配置する。代表4配置で、物体底面から描画メッシュまでの中心線上の差は0.7〜4.5 mmだった。FloorPlan414 では戸棚の下段にラバーカップを立てて収納する。[配置監査の再現手順](../README.md#配置収納の照合)

物理ロボット派生環境は、固定台座の Franka Panda による把持・運搬・配置を別トラックで採点する。[物理ロボット評価の実行手順](../README.md#phase-6-の物理ロボット評価)

## 検証結果の再現

[固定互換性セットの実行手順](../README.md#固定互換性セット)に従い、両環境で同じマニフェストと行動列を使う。`compare_replays --require-match` は、初期 GC、行動ごとの成否・応答・SR・GC、終了理由を照合する。参照環境で配置後の姿勢や収納先を取得するには `replay_reference.py --placement-metadata` を使う。

### 単一試行の例

両環境で同じ `configs/*_replay.json` を使う。公式環境の依存関係とデータ配置を README に従って準備し、公式チェックアウトから参照再生スクリプトを起動する。例は `base[0]`。

```bash
cd "$EB_UPSTREAM"
PYTHONPATH="$EB_UPSTREAM" xvfb-run --auto-servernum -s "-screen 0 1280x1024x24" \
  python "$OMNI_ROOT/benchmarks/eb_alfred_omniverse/scripts/replay_reference.py" \
  --split base --index 0 \
  --actions "$OMNI_ROOT/benchmarks/eb_alfred_omniverse/configs/ladle_replay.json" \
  --output /tmp/eb-reference-ladle.json
```

移植版は [README の Isaac Sim 起動手順](../README.md) のコマンドに同じ分割、インデックス、行動ファイルを渡し、`episodes.jsonl` の `initial_gc`、各行動の `last_action_success`、`env_feedback`、`sr`、`gc` と終了理由を比較する。へらは `base[7]` と `spatula_replay.json`、トマトは `long_horizon[30]` と `tomato_replay.json` を使う。

## 検証履歴

試行の追加順、初期調査の計測値、フロア別の検証記録は[互換性検証履歴](benchmark_compatibility_history.md)を参照。

<a id="2026-12-16-の初回比較結果"></a>
- [2026-12-16 の初回比較結果](benchmark_compatibility_history.md#2026-12-16-の初回比較結果)

<a id="2026-12-16-の追加比較"></a>
- [2026-12-16 の追加比較](benchmark_compatibility_history.md#2026-12-16-の追加比較)
