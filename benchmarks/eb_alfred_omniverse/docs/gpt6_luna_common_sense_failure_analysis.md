# GPT-6-luna common_sense 50試行の失敗分析（2026-12-18）

## 評価と分析条件

最新の移植版で公式common_sense全50件（36フロア）を評価した。GPT-6-luna、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、10-shot、最大30行動。SR=86.00%（43/50）、GC=88.67%、平均9.38行動、例外0件。失敗7件のうち6件はモデル終了、1件は行動上限に達した。

生成された行動列を公式AI2-THOR（上流コミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`）で再生した。6件は500×500、試行28は500×500でタイムアウトしたため300×300で完了した。移植版のStubBackendでも各行動の個体ID、親容器、取得・洗浄状態、GC、応答を再構成し、実評価ログと一致することを確認した。公式で応答が変化しても生成済みの行動列を続ける診断なので、公式環境でモデルがその場で再計画した場合の性能はこの結果からは分からない。

## 失敗7件の照合

番号はcommon_sense内の0始まりインデックス。公式列には同じモデル生成行動の公式再生結果を記載する。

| 試行 | フロア | 採点目標 | 移植版GC | 公式GC | 主な問題 |
| ---: | --- | --- | ---: | ---: | --- |
| 0 | 4 | 洗浄したLadle → DiningTable | 1/3 | 1/3 | Bowlを選択、Bowlの初期収納先の差 |
| 1 | 15 | Spoon → Plate → DiningTable | 0 | 0 | PlateをBowlと解釈、Bowlの初期収納先の差 |
| 22 | 311 | Pencil → Bowl → Dresser | 0 | 0 | TV standに対応する行動がないと判断し、行動前に終了 |
| 28 | 24 | AppleSliced → Pot → Fridge | 0 | 0 | Pan/Pot混同、切断未実施、満杯のコンロへの配置応答 |
| 30 | 23 | ButterKnife → Cup → DiningTable | 1/3 | 1/3 | Cupの外観差、厨房の島をCounterTopと判断 |
| 45 | 428 | 洗浄したSoapBar → Toilet | 1/3 | 1/3 | SoapBarの取得応答差、シンク本体と水槽の配置処理不整合 |
| 49 | 326 | Watch → Bowl → Shelf | 1/3 | 1/3 | AlarmClockを選択、取得応答差、棚内物体探索時のカメラ室外逸脱 |

今回の生成行動列は7件すべて公式でも失敗し、最終SR・GCが一致した。5件（0、1、28、45、49）には計20行動の成否・応答差があり、22と30は全応答・採点・終了理由が一致した。28のみ公式が20行動目に無効行動10回の上限で終了したため、その後の6行動は公式再生の対象外である。7件とも公式固定行動列の再生では両環境でSR=1、GC=1を確認した。目標カテゴリ・個体数も全7件で不足していない。

## 確認できた移植版の互換性の問題

### 初期収納先の不一致（0、1）

FloorPlan4の公式Bowlは冷蔵庫内1個、DiningTable上1個。移植版はCabinet内1個、冷蔵庫内1個である。初期探索名Bowlに対応する個体も冷蔵庫からCabinetへ変更されていた。このため公式ではCabinetを開けても4行動目の探索・5行動目の取得が失敗するが、移植版は両方成功した。その後も取得・配置応答が異なる（差が出る行動は4、5、7、11、12、14の6回）。

FloorPlan15の公式BowlはCounterTop上1個、冷蔵庫内2個。移植版ではCounterTop上の個体がCabinet内にある。3行動目の `find a Bowl` は公式成功・移植版失敗である。

診断として初期SceneStateのBowlの親・支持位置だけを公式に対応付けた場合、両試行とも全行動の成否・応答・GCが公式と一致した。モデルは両試行とも誤った目標カテゴリを選択していたため、診断後もSR=0である。診断を実装に組み込んでいない。

### シンク本体と実際の洗浄先の不一致（45）

公式では最初のSoapBar探索後に汎用取得がCounterTop上の別の石鹸を選択し、不可視を理由に2・9行動目で失敗した。移植版では探索した `soap_toilet` を取得し、配置も成功した。したがって同じ行動列の公式再生でも最終GC=1/3であり、直接のSR差はない。

一方、移植版の内部状態には独立した洗浄処理の不具合がある。3行動目の `find a Sink` は `refined_004_sink` を探索し、4行動目に石鹸をそのシンク本体に収納した。6行動目に作動させた `faucet` が洗浄処理を適用する先は、実際の水槽 `sink_second` である。石鹸の親がシンク本体であるため洗浄状態が更新されない。すべての行動に成功応答を返したにもかかわらず、最後に未洗浄の石鹸をToiletへ置いた。

このケースは、3行動目の配置先だけをシンク本体から対応水槽へ変更する診断により、元の11行動のままでSR=1、GC=1になった。物体選択を変えずに洗浄処理の因果関係を確認できた。ただし公式の生成行動列自体は取得に失敗しており、診断後の成功を公式と同等の自由評価成績には算入しない。

また公式のシンク本体と水槽の対応101組（130軌跡内の対応を確定できた組）を監査したところ、FloorPlan428の2番目のシンクに1件の誤対応があった。公式では異なる2個のシンク本体が、移植版では両方とも `sink_second` の共有部品である。追加Faucetの洗浄先も未設定だった。個体選択・本体と水槽の対応・配置先・蛇口の洗浄先を合わせて照合する必要がある。

### 到達位置とカメラの可視性（49）

FloorPlan326でBowlを `refined_008_shelf` に置いた後、9行動目にBowlを探索すると、カメラが室内範囲（最小X=-3.375m）を越えたX=-3.710mへ移動する。壁の外側に0.335m出たカメラから壁面だけが描画されていた。棚の探索方向は180度（室内側）だが、棚に収納したBowlとAlarmClockには探索方向が設定されておらず、既定の0度から接近していた。9、10、13、14、15、16行動目の6観測で再現した。

公式ではAlarmClockの取得2回（2、14行動目）が失敗し、続く配置も失敗した。移植版では取得・配置とも成功している。公式の具体的な取得拒否の物理的原因は未確定である。Bowlへの収容は時計の外寸と容器の内寸も別途確認を要する。目標カテゴリはWatchであり、モデルはAlarmClockを選択した。

common_sense全50件のカメラ位置監査では、試行49以外にも成功した試行39（FloorPlan229）で4観測が室外へ出た。合計2試行10観測であり、個別のフロア修正に加え、収納先の接近方向・室内範囲・家具との干渉・実際の可視性を探索時に検証する共通処理が必要である。

### コンロ上の配置容量と冷蔵庫の観測（28）

FloorPlan24には公式コンロ4口がある。公式では保持中のPanをCounterTopに置く操作（4行動目）が拒否され、続けて5行動目のStoveBurner探索は可視位置への移動に失敗し、6行動目でも満杯のバーナーに対する配置拒否が記録された。移植版は既にCounterTopの配置拒否を修正しているが、複数の鍋が乗った0.62×0.63mの一体型StoveBurnerプロキシを1個の支持面として扱う。追加Panの配置を成功させていた。

公式はPanを持ち続けるため9行動目のApple取得、11行動目のPanへの配置、13行動目のPan取得が失敗し、20行動目の再開扉で無効行動上限に達した。移植版はその後、Appleを入れた `pan` と異なる `pan_second` を取得して冷蔵庫へ運んだ。Panへの冷蔵庫配置拒否を再現する既存の補正により複数回拒否された。22行動目のFridge閉操作が配置先を消去し、23行動目の開操作が配置先を設定しないため、24行動目の置く操作が床への放下として成功した。モデルは冷蔵庫への収納成功と解釈した。失敗後の再試行、個体選択、支持面容量と冷蔵庫内部の実際の空き領域を照合する必要がある。

冷蔵庫を開いた観測は平均グレー値11.6～12.1/255（15～21、23～25行動目）と非常に暗かった。カメラは室内にあり、初期衝突プロキシの内部にはなかった。開扉時の光・内部メッシュ・視線遮蔽のどれが主因かは追加のGPU描画診断が必要である。なお目標は切断したAppleとPotで、モデルは切断を行わずPanを選択している。

### 物体外観の差（30）

FloorPlan23の公式Cupは透明な脚付きグラスである。同じ軌跡の保存済み公式Cup探索RGBで確認した。移植版のCupは不透明な黄色の飲料用カップであり、モデルは「cup also does not appear transparent」と判断して一度Glassbottleに切り替えた。公式と移植版でCupにButterKnifeを入れる行動自体は成功し、全30行動の応答・途中GCも一致している。

モデルは厨房の島をCounterTopに対応付けており、公式の採点目標であるDiningTableへ置く行動を実行しなかった。透明なグラスへの外観改善により誤認を軽減できる可能性があるが、厨房の島という指示からDiningTableを選ぶかはモデルの再評価を要する。

### 指示と初期観測の差（22）

TV standと呼ばれた目標は公式メタデータ上Dresserであり、公式・移植版ともTVStand個体は存在しない。移植版にはテレビを置いたDresserとPencil、Bowlが存在する。公式初期RGBでは画面左端にテレビとその下の家具の一部が写る（公式メタデータの可視性は偽）一方、移植版の初期RGBはベッドと窓側を向き、テレビ台の手掛かりが得られない。モデルはTVStand探索行動がないことを理由に行動を開始しなかった。初期観測と家具の対応を改善する余地があるものの、公式でも無行動列の再生は失敗する。直接の原因の切り分けには自由評価が必要である。

## モデルの判断の影響

同じ軌跡の既存base評価では、明示的な物体名の指示でLadle（base[0]）とPlate（base[1]）を使った試行は成功していた。またWatchを明示した同軌跡の別repeat（base[11]）も成功した。common_senseでの失敗には用語の解釈が関係している。試行30は同一軌跡の「table」と明示した別repeatのbase[27]で成功し、「kitchen island」と指定したbase[37]では失敗している。既存base評価から最新の実装とモデルの自由評価を直接比較する際には、実装・repeat・指示の差に注意が必要である。

## 改善の優先順位

1. FloorPlan428のシンク本体、水槽、蛇口の対応を公式IDで復元し、洗浄処理への配置先を統一する。一般名SoapBarの取得個体も公式と照合する。
2. 探索位置を室内の到達可能領域で検証し、収納後の物体には親家具の開口方向を反映する。FloorPlan326とFloorPlan229で室外視点が発生しないことを確認する。
3. FloorPlan4・15のBowl初期収納先を補正する。診断で確認した全応答の一致を回帰検証する。
4. FloorPlan24のコンロの個別支持面・容量、冷蔵庫の照明と移動・配置応答を見直す。FloorPlan23のCupを透明な脚付きグラスに近い既存アセットに対応付ける。
5. FloorPlan311を含む初期視点と目標関連家具の配置を公式RGBと再照合する。修正後に失敗7件とcommon_sense全50件を自由評価する。

## 記録

- [評価結果・モデル応答・全RGB](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/)
- [公式行動再生との比較](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/comparison.json)
- [個体追跡の集約](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/trace-summary.json)
- [固定行動列の再生](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/fixed-action-replay.json)
- [Bowl初期収納先の診断](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/bowl-parent-counterfactual.json)
- [シンクへの配置先変更の診断](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/common_sense-45-basin-counterfactual.json)
- [シンクと水槽の対応監査](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/fixture-pair-audit.json)
- [失敗7件の視点・輝度・代理形状監査](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/camera-audit.json)
- [全50件の室外カメラ監査](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/all50-camera-outside.json)
- [初期RGB比較](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/observations.jpg)・[詳細RGB比較](../results/embodiedbench/gpt-6-luna-common-sense50-4mH2QOxu/failure_analysis/compatibility-rgb.jpg)

評価ログと診断画像はローカルの結果ディレクトリに保存した。

## 実装した修正

指摘した環境側の問題を修正し、全7件の生成行動列について公式の応答・採点と一致することを確認した。[common_senseの環境互換性・観測修正](common_sense_compatibility_repair.md)に詳細を記録した。
