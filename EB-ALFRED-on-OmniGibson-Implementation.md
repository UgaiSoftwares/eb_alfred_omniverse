# OmniGibson上でEB-ALFREDを実装する方法（BEHAVIOR-1K非依存）

作成日: 2026-10-15

## 1. 目的と範囲

本書ではOmniGibsonを汎用シミュレーターとして利用し、EB-ALFRED相当の家庭タスク環境を構築する。**BEHAVIOR-1Kのタスク定義、BDDL、シーン・物体データセット、評価器は使用しない。**

使用するのはOmniGibsonがIsaac Sim上で提供する汎用環境・シーン・オブジェクト・ロボット・センサー・コントローラーの機能である。家庭環境、タスク状態、EB-ALFRED行動API、成功判定、評価ログは独自に定義する。OmniGibsonの特定APIや配布アセットを使う場合は、採用バージョンおよび利用条件を個別に確認する。

目標は、自然言語の指示と一人称視覚観測を受け取ったエージェントが、EB-ALFRED互換の行動を使ってタスクを完了できるかを評価すること。元環境のAI2-THORとOmniGibsonでは描画、物理、移動、接触挙動が異なるため、主張できるのはタスク意味・行動API・採点の互換性であり、シミュレーター挙動の完全再現ではない。

## 2. BEHAVIOR-1Kを使わない範囲

以下を依存対象から除く。

- BDDLとBEHAVIORの活動定義、BDDL述語・サンプリング機構
- BEHAVIOR-1Kのシーン、物体、パーティクル、タスクインスタンスのデータセット
- BEHAVIOR Challengeのロボット構成、評価スクリプト、指標
- BEHAVIOR-1Kのタスク名や評価条件をEB-ALFREDの仕様として流用すること

OmniGibson本体が起動時に必要とするソフトウェアや、ライセンス確認済みの汎用ロボットモデルを利用することは可能。ただし、BEHAVIOR-1K専用アセットに依存しないクリーンな環境を用意する。特にサンプルの`BehaviorTask`やBEHAVIORデータセット前提の`DatasetObject`構成は使用しない。

## 3. 推奨アーキテクチャ

```text
EB-ALFREDデータ（指示・タスク・分割）
                  │
                  ▼
       独自TaskSpec + 状態機械
       ├─ task_id / split / subset
       ├─ instruction / ordered subgoals
       ├─ initial scene state
       └─ terminal goal conditions
                  │
       ┌──────────┴─────────┐
       ▼                    ▼
独自USD家庭シーン      EB互換Evaluator
独自/許諾済みアセット   SR / GC / logs
       │                    ▲
       └── OmniGibson Adapter ── Agent API
             reset / observe / step
```

責務を分離し、次の3種類の状態を混在させない。

1. **シミュレーション状態**: USD/PhysXの姿勢、関節、接触、物理量。
2. **エージェント観測**: タスクルールで許可されたRGBと指示・応答。
3. **評価状態**: 対象物の論理状態、サブゴール達成、成功判定。エージェントには公開しない。

## 4. タスク・シーン・アセットの独自定義

### 4.1 独自TaskSpec

元のEB-ALFREDタスクを読み込み、シミュレーター非依存の内部形式に正規化する。元のタスクID、指示、サブセット、目標条件を保持し、OmniGibson用のシーン・オブジェクトIDとの対応を別途記録する。

```yaml
benchmark: EB-ALFRED-OmniGibson
source:
  benchmark: EB-ALFRED
  repository_commit: <pinned-commit>
  dataset_version: <pinned-version>
task_id: <source-task-id>
split: <source-split>
subset: <source-subset>
instruction: <original instruction>
scene_id: <custom-scene-id>
objects:
  - object_id: mug_1
    asset_id: custom_mug_v1
    initial_state: {location: counter_1, clean: false}
subgoals: []
terminal_conditions: []
expert_action_count: null
mapping_version: <version>
```

スキーマに、条件ごとの判定関数、実行時更新イベント、許容誤差、論理オブジェクトIDとUSD prim pathの対応を記録する。

### 4.2 シーンと物体

- USDで台所・居間・浴室等の必要なシーンを独自構築する。最初は代表的な1室と少数のタスク対象物に絞る。
- 対象オブジェクトは独自作成するか、利用条件を確認した第三者のUSDアセットを使う。
- 各オブジェクトに一意な`object_id`、クラス、物理特性、把持可能箇所、開閉等の機能を記述する。
- 家具や容器には配置面・内部領域などのタスク用アンカーを用意する。
- 物理衝突用形状と描画用形状を分け、把持・配置が安定するよう質量・摩擦・関節を調整する。
- OmniGibsonの独自`Scene`またはカスタムScene実装からUSDシーンをロードする。BEHAVIORの既成シーンやタスクサンプリング機能は使わない。

### 4.3 物体状態とイベント

洗浄、加熱、冷却、照明下での調査、スライス等のベンチマーク状態を独自の型付き状態機械として実装する。OmniGibsonの汎用ObjectState拡張を利用する場合も、BEHAVIOR-1KのBDDL意味論には依存させない。

例: `clean=false`の物体が、`water_source_on=true`かつシンク内で規定時間操作された時だけ`clean=true`になる。単に水に触れたことを洗浄完了とみなすかどうかはベンチマーク仕様に従って固定する。

状態更新は行動実行器が発火する明示的イベントで行い、状態値をエージェントへ直接見せない。物理接触を成功条件とするタスクでは、接触センサー等のイベントが条件成立に寄与したことをログに残す。

## 5. 行動APIとOmniGibson実行アダプター

### 5.1 エージェントAPI

```python
obs, info = env.reset(task_id=..., seed=...)
obs = env.observe()
obs, feedback, terminated, truncated, info = env.step(action)
env.close()
```

環境はOmniGibsonの汎用EnvironmentとカスタムTaskを使って構成する。EB-ALFRED行動形式はそのままロボットのアクションベクトルとは限らないため、必ず独自の`ActionAdapter`を介する。

### 5.2 行動スキーマ

- 行動名、引数、失敗応答、行動上限は、対象にするEmbodiedBench公式コミットから抽出して固定する。
- ALFRED原版の形式や論文要約から推測しない。
- 操作対象は、エージェントが指定する識別子・視覚位置等を公式互換の方法で解決する。
- 隠れた物体位置を使って対象指定や行動成功を補助する場合、その挙動は評価条件として明記する。

アダプターは行動入力を検証し、タスク前提条件を確認し、OmniGibsonの移動・コントローラー・物体操作へ変換する。操作完了後は物理状態と独自タスク状態機械を同期し、公式互換の成功／失敗応答を返す。

### 5.3 二つの実行プロファイル

- **高位API互換**: エージェントがEB-ALFREDの高位操作を出し、アダプターが移動・相互作用を実行する。操作の意味・失敗条件・視覚フィードバックを合わせることを優先する。
- **物理ロボット実行**: すべての移動・到達・把持をロボットコントローラーで行う。衝突、把持失敗、実行時間を追加計測し、高位API互換のスコアと別に報告する。

`find`等がナビゲーションを含む場合、内部経路計画がオブジェクトの真値位置を参照するか、画像に基づく探索を要するかを固定する。双方を比較する場合は別設定・別結果とする。

## 6. 自然言語指示と観測

自然言語理解・計画はシミュレーター機能とは分離する。ベンチマークはタスク指示をエージェントへ渡し、エージェント自身が行動を決める。LLM/VLMを使う場合は、モデル、プロンプト、温度、API等の設定を結果と共に記録する。

標準観測はRGB画像と許可された指示・テキスト応答とする。深度、セグメンテーション、オブジェクト座標、内部状態、採点述語は標準評価では非公開にする。追加観測の実験は別プロファイルにする。カメラ位置、解像度、視野角、画角、照明設定を固定し、カメラ設定の変更を結果に記録する。

## 7. EB-ALFRED評価器

### 7.1 指標

EB-ALFREDの公式コードからSR/GCの正確な定義、条件の分母、順序依存性、タイムアウト、失敗上限を確認して移植する。

- **SR**: タスクのすべての必須ゴールを達成した割合。
- **GC**: EB-ALFRED公式実装が定めるゴール条件の部分達成率。
- 必要に応じて行動数、無効行動率、サブゴールごとの成功率を補助指標として記録する。

タスクが要求するサブゴール達成順は、独自TaskSpecに明示する。GCの順序の扱いを推測せず、公式評価コードに合わせる。

### 7.2 判定器

各タスクの最終条件と中間条件を、純粋なPython判定関数として実装し、USD/OmniGibson状態を評価状態へ読み替える。シーン配置だけでなく、clean/heated/open等の論理状態も判定する。条件定義と判定実装をバージョン管理する。

### 7.3 ログ

```json
{
  "benchmark": "EB-ALFRED-OmniGibson",
  "task_id": "...",
  "source_commit": "...",
  "dataset_version": "...",
  "omnigibson_version": "...",
  "isaac_sim_version": "...",
  "custom_scene_version": "...",
  "seed": 0,
  "observation_profile": "rgb_only",
  "action_profile": "high_level_compatible",
  "actions": [],
  "feedback": [],
  "subgoal_status": [],
  "terminal_reason": "...",
  "eb_sr": 0,
  "eb_gc": 0.0
}
```

内部評価状態と外部観測を同じログフィールドに混在させない。監査のため内部状態遷移ログを別ファイルとして保存する。

## 8. 実装フェーズ

### Phase A — 仕様と依存の固定

- EmbodiedBench公式コミット、EB-ALFREDデータ版、行動・採点仕様を固定する。
- OmniGibsonとIsaac Simの互換バージョンを決める。
- BEHAVIOR-1KのBDDL・タスク・データ・シーン・物体アセットをロードしない構成を確認する。
- 利用するOmniGibson本体・ロボットモデル・外部USDアセットのライセンスを確認する。

**完了条件:** 各依存の版、利用目的、利用条件、参照するAPIを文書化している。

### Phase B — 代表タスクとシーン仕様

- 配置、洗浄、加熱／冷却など状態変化が異なる少数の代表タスクを選ぶ。
- TaskSpecとオブジェクトID、初期条件、サブゴール、成功条件を定義する。
- 独自USDシーン・アセット仕様とカメラ配置を決める。

**完了条件:** タスク条件をシミュレーターと独立して読み込み、条件未対応を明示できる。

### Phase C — シーンと独自タスク実装

- 独自USDシーンをロードするカスタムOmniGibson Scene/Taskを作る。
- 状態機械、リセット、オブジェクト操作、必要なカメラを実装する。
- BEHAVIOR由来のタスク・BDDL・データセットへ依存していないことを依存関係と実行設定で確認する。

**完了条件:** 乱数seed固定で初期シーン、状態、カメラ観測を再現できる。

### Phase D — 行動APIと評価器

- EB-ALFRED互換ActionAdapter、観測API、失敗フィードバックを実装する。
- EB SR/GCとエピソードログを実装する。
- 評価用の真値状態をエージェント観測と分離する。

**完了条件:** 有効・無効行動を含む代表シーケンスで、状態更新と採点が追跡できる。

### Phase E — 元環境との比較

- 同じ初期条件に相当する設定で、同じ論理行動列を元環境とOmniGibsonで実行する。
- 条件達成、失敗応答、終了理由、SR/GCを比較する。
- 描画、物体配置、物理、移動、操作成功の差を記録する。

**完了条件:** 結果の差異と互換性範囲が明示され、スコア比較で誤解を生まない説明がある。

### Phase F — 拡張

- シーン、物体、タスク、能力別サブセットを順に追加する。
- 必要なら物理実行プロファイルを別トラックとして追加する。
- 評価の実行速度、再現性、失敗率を計測する。

**完了条件:** 固定設定で分割評価を再実行でき、全結果にコード・データ・シーン・ソフトウェアの版が含まれる。

## 9. ディレクトリ案

```text
benchmarks/eb_alfred_omnigibson/
  configs/
    simulator.yaml
    evaluation.yaml
  schemas/
    task_spec.schema.json
  data_adapters/
    embodiedbench_loader.py
  assets/
    scenes/                 # 独自作成または利用許諾済みUSD
    objects/                # 独自作成または利用許諾済みUSD
  tasks/
    task_specs/
    state_machine.py
    state_types.py
  env/
    eb_alfred_env.py
    action_adapter.py
    observation.py
  evaluator/
    eb_metrics.py
    logging.py
  scripts/
    run_episode.py
    evaluate_split.py
  docs/
    compatibility.md
    task_mapping.csv
    asset_provenance.md
    known_differences.md
```

## 10. 主要リスクと対応

| リスク | 対応 |
|---|---|
| OmniGibson標準例がBEHAVIORデータセットを暗黙に読み込む | カスタムScene/Taskを使い、起動時に参照データパスとロード資産をログ・監査する |
| 家庭シーン・物体USDの作成負担 | 最初は少数の代表タスクに限定し、必要な機能物体だけ作る |
| 外部アセット利用権・再配布条件 | 出所と利用条件をアセット単位で記録し、公開前に確認する |
| EB行動の意味と物理操作の差 | 高位API互換と物理制御を分け、差異を記録する |
| 内部状態のエージェントへの漏えい | 観測を許可リスト方式にし、評価状態と観測生成コードを分離する |
| 物理のばらつき | seed、物理設定、リセット条件を固定し、反復結果も保存する |
| EBのGCを誤って再実装する | 公式評価コードと単体の期待ケースを基準に仕様を固定する |

## 11. 根拠資料

- EmbodiedBench公式リポジトリ（EB-ALFRED環境・データ更新・実行仕様）: https://github.com/EmbodiedBench/EmbodiedBench
- EmbodiedBench論文: https://arxiv.org/abs/2502.09560
- ALFRED論文: https://openaccess.thecvf.com/content_CVPR_2020/papers/Shridhar_ALFRED_A_Benchmark_for_Interpreting_Grounded_Instructions_for_Everyday_Tasks_CVPR_2020_paper.pdf
- OmniGibson概要: https://behavior.stanford.edu/omnigibson/overview
- OmniGibsonタスク基底/API: https://github.com/StanfordVL/BEHAVIOR-1K/blob/main/docs/omnigibson/tasks.md
- OmniGibson quickstart: https://github.com/StanfordVL/BEHAVIOR-1K/blob/main/docs/getting_started/quickstart.md
- Isaac Sim API資料: https://docs.isaacsim.omniverse.nvidia.com/latest/py/index.html

## 12. 事実と設計提案

**資料に基づく事実**

- OmniGibsonはIsaac Sim上の環境フレームワークで、Scene、Task、Robotを組み合わせたGym互換のインターフェースを持つ。
- OmniGibsonのタスククラスはリセット、観測、終了条件、報酬等を実装する拡張点を持つ。
- BEHAVIOR-1KはBDDL、専用タスク定義、シーン・物体データを含む独立したベンチマーク資産群である。

**本設計の提案**

- BEHAVIOR-1Kデータセット、BDDL、既成タスクを使わず、独自TaskSpec・状態機械・USDシーンを構築する。
- OmniGibsonは環境実行の基盤としてのみ利用し、EB-ALFRED互換APIと採点器を独立実装する。
- EB-ALFRED互換評価と物理ロボット評価を分ける。

**実装開始時の確認事項**

- OmniGibsonの選定リリースでカスタムScene/Taskのみを起動できる具体的APIと、BEHAVIORデータパスを必要とする初期化箇所。
- 選定するロボット・OmniGibson共通アセット・外部USDのライセンスおよび再配布条件。
- EB-ALFREDの固定コミットでの行動形式、タスク条件、SR/GCの厳密な定義。
