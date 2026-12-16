# EB-ALFRED on NVIDIA Isaac Sim

EmbodiedBench の家庭内タスク評価 EB-ALFRED を NVIDIA Isaac Sim 5.1 に移植するプロジェクトです。キッチン、浴室、リビング、寝室の公式22フロアと、スモークテスト用のキッチンに対応します。高位行動とタスク状態を管理し、一人称 RGB、各行動の成否、タスク成功率（SR）、ゴール条件達成率（GC）を出力します。

![Isaac Sim で描画したキッチンの一人称 RGB](kitchen_rgb.png)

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

公式データの準備、NVIDIA アセットの取得、評価の実行方法は [ベンチマークの詳細手順](benchmarks/eb_alfred_omniverse/README.md) を参照してください。

## 検証状況

公式6サブセットから選んだ37試行を、GPU 2 とシード 0 で2回再生しました。全37試行の初期 GC、行動応答、途中採点、終了理由が公式 AI2-THOR と一致しました。この再生セットでの SR は 97.30%、GC は 98.65% です。シーンの配置、視認判定、接触物理には近似があります。[固定セットの再現手順](benchmarks/eb_alfred_omniverse/README.md#固定互換性セット) · [互換性仕様と既知の差異](benchmarks/eb_alfred_omniverse/docs/benchmark_compatibility.md)

## リポジトリの構成

- `benchmarks/eb_alfred_omniverse/` に環境 API、タスク状態、USD シーン、公式データの変換、評価 CLI、テストがあります。
- フェーズごとの目標と完了条件は [実装計画](EB-ALFRED-Omniverse-Implementation-Plan.md) に記載しています。
- 対応シーンの追加履歴と検証結果は [Progress.md](Progress.md) に記録しています。
