# EB-ALFRED on NVIDIA Isaac Sim

EmbodiedBench の家庭内タスク評価 EB-ALFRED を NVIDIA Isaac Sim 5.1 に移植するプロジェクトです。キッチン、浴室、リビング、寝室の公式73フロアと、スモークテスト用のキッチンに対応します。高位行動とタスク状態を管理し、一人称 RGB、各行動の成否、タスク成功率（SR）、ゴール条件達成率（GC）を出力します。

![Isaac Sim で描画した FloorPlan28 のキッチン（768×768 RGB）](kitchen_rgb.png)

## クイックスタート

リポジトリのルートで実行します。スモーク再生とユニットテストには Python 3.10 以上を使います。

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.evaluate --output /tmp/eb-alfred-stub
python3 -m unittest discover -s benchmarks/eb_alfred_omniverse/tests -t .
```

RGB を生成するには、`ISAAC_SIM_ROOT` に Isaac Sim 5.1 のインストール先を設定し、次のコマンドを実行します。GPU 2 が既定で、画像は `/tmp/eb-alfred-isaac/last_rgb.png` に保存されます。

```bash
env -u CUDA_VISIBLE_DEVICES PYTHONPATH="$PWD" "$ISAAC_SIM_ROOT/python.sh" \
  -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --backend isaac --gpu 2 --save-rgb --output /tmp/eb-alfred-isaac
```

評価では、行動ごとの応答を `episodes.jsonl` に、全体とサブセット別の集計を `summary.json` に保存します。既存の NVIDIA USD アセットを使う場合は、取得したアセットの保存先を評価 CLI に渡します。[ベンチマークの詳細手順とアセットの入手方法](benchmarks/eb_alfred_omniverse/README.md)

## 公式タスクの再生

公式の split ファイルと軌跡データを準備し、それぞれ `EB_SPLITS_FILE` と `EB_DATASET` に指定します。次のコマンドは、固定した行動列で全300試行をスタブ環境上で再生します。Isaac Sim での再生と AI2-THOR との比較には詳細手順を参照してください。[データの取得元と再現手順](benchmarks/eb_alfred_omniverse/README.md#固定互換性セット)

```bash
python3 -m benchmarks.eb_alfred_omniverse.scripts.evaluate \
  --compatibility-suite --splits-file "$EB_SPLITS_FILE" \
  --data-root "$EB_DATASET" --output /tmp/eb-alfred-suite-stub
```

## EmbodiedBench からの GPT 評価

登録済みの EmbodiedBench 環境から、次のコマンドで移植版の公式300試行を GPT-5.6-luna で評価できます。API の認証情報は実行環境に設定してください。このマシンでは `/home/ugai/OMNI/.env` を読み込んで利用できます。

```bash
python -m embodiedbench.main env=eb-alf-omniverse model_name=gpt-5.6-luna exp_name=baseline
```

[登録・実行方法](benchmarks/eb_alfred_omniverse/README.md#embodiedbench-からの-gpt-評価)

## 検証状況

公式6サブセットの全300試行を、GPU 2 とシード 0 で再生しました。全300試行の初期 GC、行動応答、途中採点、終了理由が公式 AI2-THOR と一致しました。この再生セットでの SR は 99.67%、GC は 99.83% です。シーンの配置、視認判定、接触物理には近似があります。[固定セットの再現手順](benchmarks/eb_alfred_omniverse/README.md#固定互換性セット) · [互換性仕様と既知の差異](benchmarks/eb_alfred_omniverse/docs/benchmark_compatibility.md)

GitHub Actions はプッシュとプルリクエストで、Python 3.10 と 3.11 のユニットテストを実行します。[CI ワークフロー](.github/workflows/unit-tests.yml)

固定セットの73フロアの描画には、NVIDIA のアセットパックと同梱の CC0 モデルを使用します。[アセットの取得手順と出典](benchmarks/eb_alfred_omniverse/README.md#全フロアの既存アセット)

## リポジトリの構成

- `benchmarks/eb_alfred_omniverse/` に環境 API、タスク状態、USD シーン、公式データの変換、評価 CLI、テストがあります。
- フェーズごとの目標と完了条件は [実装計画](EB-ALFRED-Omniverse-Implementation-Plan.md) に記載しています。
- 対応シーンの追加履歴と検証結果は [Progress.md](Progress.md) に記録しています。
