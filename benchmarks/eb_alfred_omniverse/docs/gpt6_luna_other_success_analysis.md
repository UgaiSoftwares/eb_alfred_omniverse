# GPT-6-luna 5カテゴリの成功試行に関する互換性分析

2026-12-19。baseで判明した互換性問題の修正後に、common_sense、complex_instruction、long_horizon、spatial、visual_appearanceの元の成功試行196件を比較した。各カテゴリの元の50件評価で保存された行動列を公式AI2-THOR 2.1.0と現在の移植版で再生し、応答、途中GC、終了理由、物体個体とRGBを照合した。試行番号は元の評価と同じ0始まり。移植版はseed 0で初期化し、公式環境は同じ軌跡データで初期化した。

## 結果

| カテゴリ | 元の成功件数 | 公式成功 | 現在の成功 | 全行動・採点一致 | 過大成功 |
|---|---:|---:|---:|---:|---:|
| common_sense | 43 | 40 | 42 | 41 | 2 |
| complex_instruction | 40 | 33 | 37 | 36 | 4 |
| long_horizon | 42 | 38 | 40 | 33 | 2 |
| spatial | 39 | 27 | 37 | 27 | 10 |
| visual_appearance | 32 | 24 | 32 | 21 | 8 |
| **合計** | **196** | **162** | **188** | **158** | **26** |

全196件で初期GC一致。現在の移植版には公式より過大に成功する26件（18軌跡、17フロアプラン）が残る。元の成功試行のうち公式成功率は82.65%、平均GC87.29%、現在は95.92%、96.68%。元の評価時には公式で失敗する34件が成功扱いであり、先行修正で8件の過大判定が解消されている。現在の38件に158行動の応答・途中採点差がある（成否94行動、エラー・応答文99行動、GC103行動、重複あり）。公式が先に成功終了した行動列が1件（visual_appearance 20）あり、後続4行動は上記158に含めない。

過去に検証した元の失敗54件の公式結果と合わせると、5カテゴリ全250件について次の成績になる。

| カテゴリ | 元のSR / GC | 現在のSR / GC | 公式SR / GC |
|---|---:|---:|---:|
| common_sense | 86.00% / 88.67% | 84.00% / 86.67% | 80.00% / 83.67% |
| complex_instruction | 80.00% / 84.67% | 74.00% / 79.67% | 66.00% / 72.67% |
| long_horizon | 84.00% / 87.00% | 80.00% / 85.00% | 76.00% / 82.50% |
| spatial | 78.00% / 82.67% | 76.00% / 77.67% | 56.00% / 64.33% |
| visual_appearance | 64.00% / 74.83% | 64.00% / 74.33% | 48.00% / 63.33% |
| **合計** | **78.40% / 83.57%** | **75.60% / 80.67%** | **65.20% / 73.30%** |

成績は保存済みの同一行動列を用いる比較結果。モデルの自由行動による新たな成績は測定していない。

## 互換性問題の原因

### 採点に影響する差

| カテゴリ・試行（0始まり） | フロアプラン | 公式GC → 現在GC | 原因 |
|---|---|---:|---|
| common_sense 23 | 20 | 50% → 100% | 水栓を止めた直後の洗浄済みTomatoSlicedの可視性 |
| common_sense 47 | 13 | 0% → 100% | DrawerへのSpatulaの収納適合性 |
| complex_instruction 26 | 20 | 50% → 100% | 切断元への再探索と失敗後のカメラ、取得候補 |
| complex_instruction 42・49 | 8 | 0% → 100% | Spoonの収納先とLadleの可視性 |
| complex_instruction 46 | 3 | 0% → 100% | SideTable上のKnifeの配置拒否 |
| long_horizon 30 | 4 | 50% → 100% | 配置拒否後の冷蔵庫前への落下物を庫内と判定 |
| long_horizon 42 | 2 | 25% → 100% | 未切断TomatoとTomatoSlicedの取得個体選択 |
| spatial 9 | 8 | 50% → 100% | 小型CounterTopへのPan配置拒否 |
| spatial 13・14・15 | 407 | 50% → 100% | 閉じたToiletに支持されたSprayBottleの取得順位 |
| spatial 20・21 | 402 | 33.33% → 100% | SoapBarの取得個体、失敗時視点とシンクの個体対応 |
| spatial 27・28 | 428 | 33.33% → 100% | CounterTop上SoapBarの遮蔽・配置差 |
| spatial 43・44、visual_appearance 45 | 413 | 0% → 100% | Toilet上SprayBottleの取得順位 |
| visual_appearance 0 | 429 | 0% → 100% | Toilet上の空き支持面不足による配置拒否 |
| visual_appearance 9 | 426 | 50% → 100% | 存在しないCabinetとTissueBox取得個体 |
| visual_appearance 14 | 1 | 66.67% → 100% | Fridge内の2つのPotの取得個体の違い |
| visual_appearance 26 | 28 | 50% → 100% | 食卓上に具材入りPotを置く際の空き支持面不足 |
| visual_appearance 33 | 16 | 33.33% → 100% | Drawer開扉後のButterKnife遮蔽 |
| visual_appearance 34 | 14 | 0% → 100% | 調理台上のPanの配置拒否 |
| visual_appearance 42 | 323 | 50% → 100% | CreditCardの最初の取得個体と同一個体の再取得 |

- **FloorPlan20（common_sense 23・complex_instruction 26）**。公式では水栓を止めた時点でシンク内のTomatoSliced_6が距離0.69mでも不可視。23の16行動目は取得失敗、26の14行動目の探索は食卓の切断元付近へ移動して失敗し、次の取得も不可視の食卓上切断片を選び失敗する。現在はシンク内の洗浄済み切断片を取得できる。23では切断片への水栓視点からの遮蔽設定のみで全19行動の応答・採点が一致した。26では探索別名と失敗時視点も照合が必要。
- **FloorPlan13（common_sense 47）**。公式の一般名Drawerに対して5行動目のSpatula配置は `No valid Receptacle found` で拒否され、最初のSpatulaを保持したまま。移植版は配置と次の取得が成立する。対象DrawerのSpatula配置拒否を設定する診断で全9行動が一致した。
- **FloorPlan8（complex_instruction 42・49）**。公式のSpoonは閉じたDrawer内にあり、探索は失敗して不可視のLadle取得も失敗する。現在はSpoonがCounterTop上にあり、周囲のLadleも可視になって洗浄・配置が成立する。Spoonの収納先とLadleの遮蔽を変更した診断で公式と同じ成否・GCを再現したが、Ladle取得失敗時のエラー文言が2行動で異なる。
- **FloorPlan3（complex_instruction 46）**。公式SideTableはMicrowave、PepperShaker、Tomato、Mugで占有され、14行動目のKnife配置を `No valid positions to place object found` で拒否。現在は配置に成功する。対象SideTableでKnifeの配置拒否と公式表記のエラーを設定する診断で全14行動一致した。支持面の空き領域と実物の形状を照合する必要がある。
- **FloorPlan4（long_horizon 30）**。14行動目のFridgeへの配置失敗は両環境で一致するが、18行動目の配置先未指定時に公式は冷蔵庫外へ切断片を落とす。現在は開いたFridgeへの補完処理で庫内の物体とみなし、19行動目の閉扉で冷却状態を付与する。庫内への自動補完を除いた診断で全25行動が一致した。
- **FloorPlan2（long_horizon 42）**。最初のTomatoはSink内、Tomato_2はCounterTop上、Tomato_3は閉じたFridge内。7行動目の切断元探索失敗後、公式は8行動目に未切断Tomato_2を取得し加熱する。現在は切断済みの元個体を取得し加熱、目標を満たす。13行動目の加熱状態で初めてGC差が発生する。探索失敗後の視点と取得順位を照合する必要がある。
- **FloorPlan8（spatial 9）**。4行動目で公式は小型の調理台上へのPan配置を拒否し、保持した状態でKnife取得にも失敗する。現在はPanを置けるため、以降の行動で目標を満たす。対象調理台のPan配置拒否を設定する診断で全18行動の応答・採点が一致した。
- **FloorPlan407・413（spatial 13–15・44）**。公式のToiletはopenableで閉じた状態。Toilet上に見えるSprayBottleがあっても、一般名取得は閉じた親収納を持たないCabinet内（407）またはDresser上（413）の候補を優先して不可視エラーになる。現在はToilet上の個体を取得する。407と413では `pickup_parent_penalty=True` を設定する診断で代表行動列の全9行動と全6行動が一致した。
- **FloorPlan402（spatial 20・21）**。公式は一般名SoapBarをShelf上に見つけられず、失敗後にBathtub上のSoapBar_3を取得する。SinkBasin_2で洗浄後、一般名の再探索は再びShelf付近へ移動して失敗し、洗浄済みの石鹸は不可視。現在はShelf上のSoapBarを最初に取得し、別名の探索が洗浄後も同じ個体へ到達する。
- **FloorPlan428（spatial 27・28）**。公式のCounterTop上SoapBarは距離0.82mでも不可視。公式RGBは2つの洗面ボウルを備えた長い洗面台だが、現在のRGBは小型台と大型の暗い物体が見える。現在の取得は成功し、その後の洗浄と配置にも成功する。代表行動列でSoapBarの遮蔽を設定し全21行動が一致した。
- **FloorPlan429（visual_appearance 0）**。公式では2個のSoapBottleをToiletへ置いた後、20・24行動目のSprayBottle配置が失敗し保持物を床へ落とす。現在の支持面の配置処理は両方を収容できる。Toiletの配置数を2に制限する診断で全24行動の応答・採点が一致した。ボトルの実寸、タンク上の支持面と衝突形状を照合し、個体ごとの適合性を決定する必要がある。
- **FloorPlan426（visual_appearance 9）**。公式にはDrawerが8個あるがCabinetが存在しない。現在はCabinetを探索・開扉できる。また公式の初回取得はTissueBox_3で、Toilet上に置いた後の一般名取得は別の不可視のCounterTop上個体を選び失敗する。現在は最初にTissueBoxを運び、2個目取得に成功する。家具カテゴリ、収納先と取得順位に差がある。
- **FloorPlan1（visual_appearance 14）**。公式の一般名Pot探索直後は冷蔵庫下段のPot_2を取得し、シンクへ運ぶ。その後、初めに探索した上段Potへの探索・配置を実行するため、スポンジを載せた鍋がシンクにあるという条件を満たさない。現在は初回取得時に上段Potを運ぶ。初回取得個体の変更で全10行動が一致した。
- **FloorPlan28（visual_appearance 26）とFloorPlan14（visual_appearance 34）**。公式は複数の食器・食材が置かれた食卓へのPot配置（17行動目）、調理器具と食品が密集した調理台へのPan配置（4・8行動目）を拒否し保持を継続する。現在は配置に成功する。対象支持面のPot・Pan配置拒否を設定する診断でそれぞれ全17・8行動一致した。公式で別の支持面に置く操作が成立するため、個々の支持面の内寸、空き領域とアセット形状の修正が必要。
- **FloorPlan16（visual_appearance 33）**。公式ではDrawerを開いた後もButterKnifeが距離1.14mで不可視、4・11行動目の探索が失敗する。取得も失敗し、洗浄は行われない。5行動目の取得失敗後は公式の親収納がなくなるが、依然不可視。現在は開いたDrawer内のButterKnifeと他の候補を可視と判定して取得・洗浄・配置が成立する。開口形状、衝突、探索失敗時の視点と可視性を照合する必要がある。
- **FloorPlan323（visual_appearance 42）**。公式では最初にDesk上のCreditCard_2を取得しSafeへ置く。6行動目のCreditCard_2探索はSafeに移動し、7行動目に同じ個体を取り出してGCが50%から0%へ戻る。現在は最初にCreditCardを取得しているため2枚の収納に成功する。初回取得候補を公式に合わせた診断で全9行動が一致した。

### 成功率に影響しない差

- **long_horizon 2・24・48（FloorPlan12）**。公式の一般名Knifeは閉じたDrawer_3にあり、最初の探索と取得は失敗。現在はCounterTop上のKnifeを探索・取得できる。公式の高レベル切断操作はKnifeを持たない状態でも成功するため最終GCは一致する。その後のKnifeを置く操作に応答差が出る。
- **long_horizon 3・22・27（FloorPlan19）**。公式の一般名Knifeは引き出し内で、別個体も失敗時視点から不可視。現在はカウンター上のKnifeを探索・取得し、その後の配置も成功する。いずれも最終GCは100%。
- **long_horizon 44（FloorPlan15）**。切断後の7行動目の一般名Tomato探索は公式で失敗するが、見えている別の切断片の取得は成功する。現在は探索から成功する。探索応答を診断で変更して全20行動一致。
- **long_horizon 1（FloorPlan30）**。ButterKnifeの取得個体の公式IDと移植版の別名対応に差がある。最終採点は一致する。

- **spatial 8（FloorPlan417）**。6行動目のSinkBasin_2探索は公式で成功し、現在は不可視エラー。後続のSoapBarの探索・取得と最終採点は一致する。
- **spatial 22（FloorPlan23）**。公式のSpoonはDiningTable上にあり、探索直後に複数のForkが可視（0.35–0.60m）。現在のSpoonはCounterTop上で、DiningTable上のForkが見えず2行動目の取得が失敗する。後続のSink探索で取得に成功するため採点が一致する。
- **long_horizon 34（FloorPlan1）**。公式は2個ともLettuce_4の切断片を取得するが、現在は15行動目に別のLettuceの切断片を取得する。
- **spatial 12（FloorPlan327）**。一般名KeyChainの取得で公式はKeyChain、現在はKeyChain_2に対応する上段棚の個体を選ぶ。
- **visual_appearance 20（FloorPlan18）**。公式はForkを入れたMug_2を9行動目に取得して11行動目に成功する。現在はMugを取得し、空のマグを置いた後にMug_2を再取得するため15行動かかる。
- **spatial 41（FloorPlan403）**。4行動目のDishSpongeの収納先は公式のSinkBasinと移植版のSinkBasinの別名対応が異なる候補。複数シンクの個体対応を再確認する必要がある。
- **visual_appearance 21（FloorPlan18）**。5行動目のFork取得失敗時、公式はDiningTable上の候補、現在はSink内の候補をエラーで提示する。最終採点・行動数は一致。
- **visual_appearance 36（FloorPlan329）**。公式シーンにDeskが存在せず1行動目の探索に失敗する。移植版にはDeskが追加されており探索成功。Mugの取得個体もMug_3からMugへ変わっている。

## RGB観測

元の2159枚の観測中、平均グレー値20/255未満は21枚、7試行。現在のIsaac Sim 5.1.0、GPU 2、500×500で該当7試行を再生すると21枚全てが20以上となった。common_sense 6の完全な黒画像3枚は113.4、114.9、172.4へ改善。全196件の現在の状態トレースでカメラ眼位置が室内平面境界外となる事例は0件。

RGB対比では、FloorPlan15・11・4の冷蔵庫前の画像で依然として冷蔵庫の黒い反射材が画面の大半を占め、最小平均グレー値は21.8、32.8、29.9。扉の外観、照明と探索距離に改善余地がある。FloorPlan412の公式は長い白い洗面台と周囲の衛生用品が見えるが、現在は小型の緑色洗面台で、石鹸が盆の奥に小さく見える。FloorPlan19の冷蔵庫の棚・扉内の配置と色、FloorPlan4のレタスの幅・向き、FloorPlan428の洗面台形状と周辺物体の外観・配置も差がある。

## 検証条件・証跡

- 公式上流コミット `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`、AI2-THOR 2.1.0。85件の試行は同一軌跡・行動列の照合済みログを利用した（固定行動列62件、過去の生成行動列23件）。異なるrepeat_idxは同じ軌跡の初期条件・目標を共有し、固定セットの重複行動列で公式応答の同一性を確認済み。残る111件は93種類の行動列を公式再生した（500×500で87種類、時間のかかった6種類は300×300で完了。500×500の先行再生の取得済み行動応答・GCと一致を確認）。全196件のタスクID、行動列、初期GCを照合した。
- 公式の個体追跡メタデータが利用できる127件では、14回の取得個体差候補（12試行）と6回の配置先差候補（5試行）を抽出した。初期収納先の候補は別名対応・祖先収納・支持面の違いも含むため、個体の対応を確認したものを本文で扱った。残り69件は公式行動応答・採点を比較できる参照ログを利用した。
- 現在のIsaac Sim 5.1.0でGPU 2、500×500 RGB、seed 0を使用し、過大成功の全18軌跡を含む代表38試行を実際に再生した。38件が現在のStubBackendの応答、途中採点、終了理由と一致。原因切り分けの15診断では14件が全行動一致し、1件は公式採点・成否一致でエラー文言に差が残った。診断はインメモリ変更で実行した。
- 実装・フロアプランは今回の分析では変更していない。

[全196件の詳細比較](../results/other-success-analysis/comparison.json)・[カテゴリ別集計](../results/other-success-analysis/summary.json)・[Isaac Sim再生ログ](../results/other-success-analysis/isaac-comparison.jsonl)・[過大成功のRGB対比](../results/other-success-analysis/compatibility-differences.jpg)・[暗い観測の改善前後のRGB対比](../results/other-success-analysis/dark-observation-comparison.jpg)・[個別公式再生、診断、RGB](../results/other-success-analysis/)
