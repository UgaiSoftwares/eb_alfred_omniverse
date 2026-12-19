# GPT-6-luna complex_instruction 50試行の失敗分析（2026-12-18）

## 評価条件と照合方法

コミット `190f426` の移植版で公式complex_instruction全50件（37フロア）を評価した。GPT-6-luna、Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0、few-shot 10件、最大30行動。SR=80.00%（40/50）、GC=84.67%、平均10.50行動、例外0件。

失敗10件のモデル生成行動列をピン留めした公式AI2-THOR（コミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`）で再生し、移植版のStubBackendでも個体・親容器・取得状態・GCを追跡した。StubBackendの各行動の成否・応答・GCは実評価ログと全件一致した。8件は500×500で完了し、試行34・36は500×500のタイムアウト後300×300で完了した。300×300未満は公式コントローラの解像度制限により実行できなかった。生成済みの行動列を再生するため、環境の応答が変わった場合のモデルの再計画能力は自由評価で確認する必要がある。公式固定行動列については、全10件で公式の照合済み結果と今回のStubBackend再生がSR=1、GC=1で一致した。目標カテゴリの不足はない。

## 失敗試行の照合

試行番号は公式complex_instruction内の0始まりインデックス。

| 試行 | フロア | 採点目標 | 移植版GC | 公式GC | 主な観察結果 |
| ---: | --- | --- | ---: | ---: | --- |
| 4 | 422 | SprayBottle → Toilet | 0 | 0 | SoapBottleを選択、取得と配置の応答差 |
| 7 | 4 | 洗浄したSpatula → DiningTable | 1/3 | 1/3 | 指示と採点目標の語義の差、黒い観測2枚 |
| 9 | 304 | CD 2個 → Drawer | 1/2 | 1/2 | CD_2探索後にCD_3を取得、後続探索に失敗 |
| 19 | 401 | SoapBar → Cart | 0 | 0 | 金属ラックの解釈、TowelHolderへの配置可否の差 |
| 25 | 311 | Pencil → Bowl → Dresser | 1/3 | 1/3 | TV standの名称と家具外観の差 |
| 32 | 326 | Watch → Bowl → SideTable | 1/3 | 1/3 | Bowl_2探索後にBowlを取得、余分なDesk、暗い観測 |
| 34 | 24 | AppleSliced → Pot → Fridge | 0 | 0 | PanとPotの解釈、放下後の収納先の差 |
| 36 | 405 | 洗浄したCloth → Cabinet | 1/3 | 1/3 | 閉じたCabinet、公式と同じSink探索失敗 |
| 37 | 23 | ButterKnife → Cup → DiningTable | 0 | 0 | 厨房の島の外観、容器内の状態の誤認 |
| 48 | 202 | KeyChain 2個 → Sofa | 1/2 | 1/2 | 両環境で同じ鍵を2回取得、ソファ上の鍵の見え方 |

全10件が公式でも失敗し、最終SR・GC、初期GC、行動数、終了理由は全件一致した。5件（4、7、9、19、32）の計9行動で成否・応答または途中GCに差があった。試行7の1行動はCoffeeTableが存在しないことを示すメッセージの大文字小文字のみの差であり、行動・状態に影響する差は残り4件の8行動である。試行34では応答・採点が一致しても収納状態に差があった。観測画像にはこれら以外にも差がある。

## 互換性に起因する行動処理と状態の差

### 複数個体の取得と探索（9、32）

FloorPlan304では公式の2つの机上CDの中心距離が約0.528mである。移植版では0.247mであり、CD_2を探索したカメラからCD_2まで0.8154m、CD_3まで0.8125mとなる。公式は2行動目にCD_2（公式距離0.47m）を取得したが、移植版はCD_3を取得した。そのため閉じたDrawer_3に収納されている個体が異なり、7・10行動目のCD_3探索は公式成功・移植版失敗となった。15行動目も公式は机上のCD_3、移植版は棚のCDを取得した。モデルは失敗応答を受けて別の引き出しを開ける計画を繰り返した。16行動目は両環境とも配置先を保持しておらず、床への放下となった。

FloorPlan326では公式DiningTable上の2つのBowlの中心距離が約1.136m、移植版では0.197mである。Bowl_2探索時、移植版カメラからBowlまで0.808m、Bowl_2まで0.838mとなる。公式ではBowl_2を拾っているが、移植版は8行動目にWatchをBowl_2へ収納した後も、10・14・18・23行動目に空のBowlを取得し続けた。モデル自身も画像からこの個体選択の差を繰り返し疑っていた。27行動目では公式は収納済みWatchを再取得したためGC=0となるが、移植版は机上の別のWatchを取得し、GC=1/3のままだった。さらに21行動目のDesk探索は公式では存在しない物体として失敗し、移植版では成功した。

初期の接近方向だけを変えるインメモリ診断により、両試行で最初の取得個体を公式と一致させられた。試行9の接近方向を−90度にした場合、7・10行動目の探索差が解消し、15行動目も公式に対応するCD_3を選択した。別の開閉応答差は残った。試行32のBowl_2を−90度にした場合、繰り返されたBowlの取得が全てBowl_2となり、公式との途中GC差が解消した。残った行動応答差はDesk探索のみである。両試行とも元の行動列の最終SR・GCは変わらなかった。位置・接近角・可視性と取得距離を公式に合わせ、固定行動列への影響も検証する必要がある。FloorPlan326のWatch_2〜4についても、公式初期親容器の対応が移植版と異なる。

### 取得・配置可能な容器の制約（4、19）

FloorPlan422の試行4では両環境ともトイレ上のSoapBottle探索に成功した。公式は2行動目の取得に対し「GarbageCan内にあり不可視」と応答し、実際の手持ちは空だった。移植版はトイレ上のSoapBottleを取得し、4行動目の再配置も成功する。追加の公式メタデータ・RGB付き再生でも同じ応答を確認した。探索直後の公式メタデータではトイレ上の個体は可視、GarbageCan内の別個体は不可視であったため、取得選択の詳細な条件は追加調査が必要である。目標はSprayBottleであり、同じ行動列は公式でも失敗する。

FloorPlan401の試行19ではモデルが4個のShelfを順に試し、最後にTowelHolder_2へ石鹸を置いた。公式では20行動目にSoapBarがTowelHolderの有効な収納物種別でないことを理由に配置を拒否した。移植版は成功し、石鹸がタオル掛けの端に載った画像を返したため、モデルは終了した。支持面の形状に加えて、公式の収納可能カテゴリの制約を再現する必要がある。Cartは両環境に存在し、GPU診断でも移植版で探索できることを確認した。公式の初期RGBには金属製のワイヤーラックの一部が見えるが、移植版の初期RGBはシンク周辺を向いている。移植版のCartは黒い工具用ワゴンで、指示にある金属ラックを認識できる外観への改善余地がある。

### 冷蔵庫を再開扉した後の放下（34）

FloorPlan24の試行34は、全27行動の成否・応答・GCが公式と一致した。しかし25行動目の物体状態には差があった。公式ではPanの配置先としてFridgeが記録され、高さ1.181mの内部位置に移動していた。移植版は22行動目で冷蔵庫を探索後、23行動目のcloseで配置先が解除され、24行動目のopenでは配置先が設定されない。25行動目のputは床への放下となり、Panの親はNone、高さ0.039mになった。Pan内のAppleも床付近へ移動した。公式と同じ成功応答でも収納状態・RGBが異なることが確認できた。公式でも両操作の間に探索先は解除されるため、開いた冷蔵庫の前で放下した物体の物理的な到達先を再現する必要がある。採点目標は切断済みAppleとPotであり、どちらの環境もこの行動列ではGC=0である。

### シンクの可視性に関する既存修正（36）

FloorPlan405ではClothが収納されたCabinetとは別のCabinetを開けたため、Clothの探索は3回失敗した。Cloth_2の探索・取得後も8行動目のSink探索は公式、移植版の双方で不可視を理由に失敗し、10行動目のFaucetへの配置も両環境で拒否された。全10行動の応答・採点が一致した。既存の[シンク可視性修正](sink_visibility_repair.md)で再現した公式シンク本体の不可視性が今回の行動列でも維持されており、今回の失敗で可視性処理の移植差は再検出されなかった。

## 観測画像とフロアプランの差

### 家具内部のカメラと暗い観測

全50件のカメラ位置を監査し、室外観測は0件だった。一方で平均グレー値20/255未満の観測は8枚（試行7、12、28、32）あった。

- FloorPlan4の試行7ではSpatula探索・取得後の2枚が全画素黒（平均0/255）である。カメラ位置 `(-0.823, 1.580, 1.45)` は冷蔵庫の衝突プロキシ範囲内にある。現在の到達位置検証は優先位置が室内なら家具との衝突検査を省略する。GPU 2の500×500描画診断では別方向の接近により平均グレー値が約113/255に改善したが、壁による部分的な遮蔽は残る。公式では同じ探索時に木製テーブルとSpatulaが見える。
- 成功した試行12でもSoapBar探索・取得時にShowerCabinのプロキシ範囲内にカメラが入り、平均4.34・4.59/255となった。試行28の冷蔵庫開扉時も9.31/255である。
- FloorPlan326の試行32のWatch探索・取得とDesk探索は平均6.34、6.36、4.38/255である。カメラは家具プロキシの外にあり、接近方向を変えたWatchの追加描画でも平均1.58〜10.63/255と暗い。公式では木製棚と腕時計が明瞭に確認できる。棚内の照明・遮蔽・材質を照合する必要がある。

### 家具の外観と指示の意味（7、19、25、32、37）

FloorPlan4では公式DiningTableは1個、移植版では2個で、主体となるテーブルの外観も異なる。公式指示は「dining tableを使う代わりに木製テーブルへ」であるが、採点はDiningTableへの配置を要求する。モデルは指示どおりDiningTableを避けてCounterTopを繰り返し選択した。この語義の問題は環境側の画像修正だけでは解決を保証できない。

FloorPlan311の試行25では公式・移植版ともBowlの初期親はSideTableであり、テレビはDresser上にある。モデルは当初BowlがTV stand上にあると誤認し、Pencil収納後にはTVStandという行動がないため終了した。公式初期画像ではテレビの載った白い家具が左端に見え、移植版はピンク色のチェストとテレビ周辺を向く。移植版でDresserを探索した追加画像でもテレビの上部が画面外に切れ、周辺家具が重なる。公式にないDeskも残る。Dresserをテレビ台と認識可能な家具形状・視点に近づける余地がある。生成行動列の全応答とGCは一致した。

FloorPlan326では公式DiningTableが長い木製の作業机状の家具であり、移植版では小さいメッシュ状のテーブルである。2個のBowl間隔の縮小と取得差を招いている。目標はSideTableであり、モデルはDiningTableへ運ぼうとした。家具の高さ・幅・外観・配置の照合を優先する。

FloorPlan23の試行37は全30行動の応答・GCが一致した。以前のCup外観改善で脚付き透明グラスを使用している。RGBと個体追跡ではButterKnife自体がCup内に立ち、Cupを移動しても移植版では収納が維持された。しかし別のButterKnifeも見えるため、モデルは内容物が別々に置かれていると判断して同じ操作を繰り返した。公式DiningTableは収納付きの緑色の作業台状であり、移植版は椅子を伴う食卓である。指示の「kitchen island」をCounterTopと解釈したことに家具の外観差が影響する可能性がある。

### 複数の鍵の区別（48）

公式と移植版で同一の行動結果を確認した。両環境とも5行動目のKeyChain_2が初回取得した鍵を指し、同じ鍵を2回ソファに置いたためGC=1/2である。公式では4行動目のソファRGBで鍵を確認でき、移植版では鍵がノートPC等に近接して見分けにくい。モデルは成功応答のみを基に2個置いたと判断した。追加の鍵とソファの視覚的配置を照合する余地はあるが、生成行動列の失敗自体は両環境で再現する。

## 改善の優先順位

1. CD・Bowlの探索姿勢、個体間隔、汎用取得の選択を公式RGB・距離と照合する。余分なDesk、Watchの探索別名も修正候補とする。
2. 室内でも家具内部へのカメラ侵入を回避し、目標物の実際の可視性を検証する。FloorPlan4・326および暗い観測が残る他の試行を再描画する。
3. TowelHolderの収納カテゴリ制約、SoapBottle取得時の選択条件、冷蔵庫再開扉後の放下位置と収納判定を公式の状態遷移に近づける。
4. FloorPlan401の金属ラック、311のテレビ台、326の長い作業机、23の収納付き厨房の島を既存アセットから選び直す。CDの反射材質、ソファ上の鍵、容器内の器具の識別性も照合する。
5. 修正後は失敗10件の生成行動列、公式固定300件、GPT-6-lunaの自由評価を再実行して互換性の改善効果を測定する。

## 記録

- [全評価ログ・RGB](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/)
- [公式再生の比較](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/comparison.json)
- [目標・個体追跡の集計](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/trace-summary.json)
- [固定行動列の再生](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/fixed-action-replay.json)・[初期個体数監査](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/inventory-audit.json)
- [接近方向と取得個体の診断](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/pickup-view-counterfactual.json)・[生成行動列の診断](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/pickup-sequence-counterfactual.json)
- [初期RGB比較](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/initial-rgb.jpg)・[行動中RGB比較](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/step-rgb-comparison.jpg)
- [全50件カメラ監査](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/camera-audit.json)・[暗い観測の幾何照合](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/dark-camera-geometry.json)・[GPU描画診断](../results/embodiedbench/gpt-6-luna-complex-instruction50-XuXEer3S/failure_analysis/view-probes.json)

診断用の状態変更は一時的なインメモリ変更であり、評価実装の修正は別途行う。

## 実装した修正

指摘した環境の行動処理・観測・アセット配置を修正し、公式生成行動再生との応答差を全件解消した。[complex_instructionの環境互換性・観測修正](complex_instruction_compatibility_repair.md)に修正内容と検証結果を記録した。
