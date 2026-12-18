# GPT-6-luna base 50試行の失敗分析（2026-12-18）

## 評価結果

最新の出入口・収納先修正版を、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、10-shot、最大30行動で評価した。前回と同一の公式base 50件を使用した。

| 指標 | 前回 | 今回 | 差 |
| --- | ---: | ---: | ---: |
| 成功数 | 44/50 | 41/50 | −3 |
| SR | 88.00% | 82.00% | −6.00ポイント |
| GC | 90.67% | 86.33% | −4.33ポイント |
| 平均行動数 | 8.40 | 9.30 | +0.90 |

今回は失敗9件（モデル終了8件、行動上限1件）、実行例外0件。新規失敗はbase[4, 41, 45, 46]、継続失敗は[25, 34, 37, 44, 48]。base[19]はShelfへの誤配置後にCartへ移して成功に転じた。番号はbase内の0始まりインデックスである。

失敗9件のモデル生成行動列を公式AI2-THORで再生し、移植版の状態遷移、個体ID、採点、RGBと比較した。公式ソースはコミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`。公式環境のbase[34, 44]は500×500でタイムアウトしたため300×300で再生した。全9件で再生を完了した。

## 個別の失敗原因

公式列のGCは今回のモデル生成行動を公式環境へそのまま適用した結果。括弧内は今回の実行行動数である。

| base | フロア | 目標 | 今回GC | 公式GC | 主な原因 |
| ---: | --- | --- | ---: | ---: | --- |
| 4 | 422 | SprayBottle → Toilet | 0 (0) | 0 | モデルが洗剤の安全性を懸念し、行動前に終了 |
| 25 | 311 | Pencil → Bowl → Dresser | 1/3 (8) | 1/3 | TV standをSideTableと解釈 |
| 34 | 24 | AppleSliced → Pot → Fridge | 0 (17) | 0 | 切断未実施、Pan/Pot混同、別のPanを収納 |
| 37 | 23 | ButterKnife → Cup → DiningTable | 1/3 (12) | 1/3 | 食卓をCounterTopと解釈、追加家具の別名を選択 |
| 41 | 427 | 洗浄したDishSponge → Bathtub | 2/3 (18) | **1 (18)** | 洗浄した個体と異なるスポンジを取得 |
| 44 | 212 | WateringCanと照明 | 0 (1) | 0 | teapotを存在しないKettleと解釈して終了 |
| 45 | 427 | 洗浄したDishSponge → Bathtub | 1/3 (30) | **1 (18)** | 41と同じ個体選択差、その後の再試行も失敗 |
| 46 | 3 | Knife → SideTable | 0 (13) | 0 | Microwave付近の暗い観測、CoffeeMachineと追加CounterTopの誤認 |
| 48 | 202 | KeyChain 2個 → Sofa | 1/2 (8) | 1/2 | 同じ鍵を2回取得 |

### 移植版固有の採点差（41、45）

両試行の最初の18行動は同じで、公式では18行動目に成功する。公式は最初に浴槽から取り出した `DishSponge|-03.28|+00.61|+01.65` をシンクで洗浄し、浴槽に戻した。移植版は4行動目に `sponge` を浴槽に置いた後、9行動目で別の `sponge_in_basin` を取得、13行動目で洗浄した。16行動目の取得は未洗浄の `sponge` となり、18行動目に浴槽へ置いた。洗浄済み個体はシンクに残った。

移植版・公式ともスポンジは3個存在する。移植版では9行動目の取得候補が両方可視と判定され、眼位置からの距離は `sponge` が1.448m、`sponge_in_basin` が1.435mである。公式の取得候補選択は実際の可視性・メタデータの距離等に依存し、移植版の近似可視性・位置・距離計算との差が個体選択に影響する。身体位置からの距離に変更するだけでも順位は逆転しない。公式の選択仕様に沿って位置、向き、遮蔽、候補順位を照合する必要がある。

### 追加支持家具による行動空間の差（37、46）

FloorPlan23の公式CounterTopは1個、移植版は2個。FloorPlan3では公式1個、移植版3個である。追加された支持家具に `CounterTop_2` という探索別名が割り当てられ、両モデルが実際に選択した。公式の同じ探索行動と続く配置は失敗する。移植版では成功応答が返るが、正解の収納先は37ではDiningTable、46ではSideTableである。

base 50件の初期公式メタデータと移植版の番号付き探索別名を比較すると、37件で公式にない別名が合計106個存在し、公式にある27個が欠けていた。主な追加別名はCounterTop 18、ToiletPaper 16、Cabinet 13、Laptop 7、CreditCard 6。初期別名集合の比較であり、全行動の実行可能性とは別途検証を要する。

46では7行動目のMicrowave探索後の画像が非常に暗かった（平均グレー値10.4/255）。追加カウンター上のCoffeeMachineをモデルがMicrowave周辺と判断した。実際のMicrowaveはSideTable上にあり、前回はSideTableを直接探索して成功した。カメラ位置は室内かつ代理形状非重複であり、暗さの原因が遮蔽・照明・材質・視点のどれかは未確定である。

### 公式でも失敗した行動計画

- 4では安全性を理由にモデルが `defer` を返した。シミュレーション内のタスクで、前回のモデル行動および公式固定行動は成功する。
- 25ではPencilをBowlに入れたが、テレビ台をSideTableと解釈した。公式の目標カテゴリはDresserで、TVStandは両環境に存在しない。
- 34では指示の「pan with apple」からPanを選択し、採点が要求するAppleSlicedとPotを満たさなかった。移植版ではAppleを入れたPanと冷蔵庫に収納したPanも異なる。公式では4行動目のCounterTopへの配置が拒否され、その後の操作にも成否差が生じた。
- 44ではteapotをKettleと解釈し、探索失敗後に終了した。両環境にKettleはなく、目標のWateringCanとFloorLampは存在した。
- 48では両環境とも同一の鍵を2回取得した。番号付き探索と一般名による取得の対象が異なり得る。公式でも再現するため、直前に探索した個体を必ず取得する規則の追加は公式仕様との差を生む。

## 再生による切り分け

今回の失敗9件はすべて公式固定行動列で両環境のSR・GCが1になることを確認した。一方、今回生成された行動列の公式再生では2件成功、7件失敗となり、7件の最終SR・GCは移植版と一致した。公式で応答が変化しても同じ行動列を続ける診断のため、公式でのモデル自由評価の成功率は推定できない。

前回のモデル生成50行動列を現在の移植版StubBackendで再生した。全50件のSR・GCは前回と個別に一致し、SR 88.00%、GC 90.67%を再現した。新規失敗4件も成功した。今回の成績低下には生成された行動計画の変化が関係する。観測画像の変化とモデル応答の実行間変動を個別に定量化するには、追加の自由評価が必要である。

診断として生成行動の1箇所を置換した場合、次の6件はStubBackendでSR・GCともに1になった。正解情報を用いた診断であり、モデルの自由評価結果には含めない。

| base | 変更行動番号 | 置換後 |
| --- | ---: | --- |
| 25 | 7 | `find a Dresser` |
| 37 | 11 | `find a DiningTable` |
| 41、45 | 15 | `find a Sink` |
| 46 | 3 | `find a SideTable` |
| 48 | 5 | `find a KeyChain_4` |

## 改善の優先順位

1. FloorPlan427のスポンジの位置・可視性と個体選択を公式の取得IDと各ステップで比較し、41・45の生成行動列を回帰検証する。
2. 公式物体との対応付けを基に支持用追加家具の探索別名を見直す。base全50件の別名集合と、公式300固定試行での応答を再検証する。
3. FloorPlan3のMicrowave探索視点を再現して暗い観測の原因を特定する。FloorPlan24のPan/Potの視覚的識別性・支持位置・複数個体の取得も確認する。
4. 公式の配置拒否と移植版の成功が異なるFloorPlan24の生成行動を使って、既存の固定配置監査で対象外だった接触・空き領域判定を照合する。
5. 修正後に失敗9件とbase全50件を複数回自由評価し、SR・GC、行動選択、公式との応答差を比較する。

## 記録

- [今回の評価ログ・RGB](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/)
- [公式再生の照合](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/comparison.json)
- [個体追跡と固定行動](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/trace-summary.json)
- [前回の50行動列の再生](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/previous-actions-on-current-port.json)
- [1行動置換の診断](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/minimal-action-corrections.json)
- [初期探索別名の差](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/action-alias-differences.json)
- RGB比較（[全9件](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/observations.jpg)、[スポンジ](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/sponge.jpg)、[包丁とカウンター](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/knife-counter.jpg)、[フライパン](../results/embodiedbench/gpt-6-luna-base50-latest-jV4v4pqV/failure_analysis/pan-identity.jpg)）
- [前回の失敗分析](gpt6_luna_base_failure_analysis.md)

評価ログ・診断画像はローカルのGit管理対象外の結果ディレクトリに保存した。
