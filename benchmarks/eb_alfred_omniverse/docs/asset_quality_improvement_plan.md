# 食材以外のアセット品質改善案

全73フロア・130軌跡の[アセット棚卸し](simplified_asset_inventory.md)と、GPT-6-luna の [base 50試行の失敗分析](gpt6_luna_base_failure_analysis.md) に基づく。優先順位は、公式環境との視覚・操作上の差と、モデル評価に与える影響を考慮した。以下は今後の実装候補である。

## 優先度1 — 公式シーンの物体集合と識別性

| 対象 | 影響するフロアの例 | 改善方法 |
|---|---|---|
| 非目標物体（Pen、Pan など） | 311、24 | AI2-THOR の初期メタデータから操作可能物体のカテゴリ・個体数・親容器・姿勢を取得する。移植版との差を抽出し、既存 SimReady の Pen、Pan などを追加する。 |
| 金属ラック（Cart） | 401 | 参照 RGB と作業用トレイカートの形状を比較し、棚と区別可能な既存の金属カートを選択する。 |
| テレビ台相当の Dresser | 311 | 公式環境の家具外観・配置に近い既存テレビ台モデルを選ぶ。論理カテゴリと参照側の行動名を保持する。 |
| キッチンアイランド相当の DiningTable | 23 | 参照環境の島型家具に合う既存カウンター・アイランドモデルを選び、現在の CounterTop との区別と支持面の高さを確認する。 |
| WateringCan | 212 | 公式 RGB を照合して、ジョウロの形、色、向き、棚上の配置を合わせる。小物が棚の床面に埋まらないよう確認する。 |
| 鍵などの複数個体 | 202 | 各個体の位置、形状、個体順序と視認性を公式環境に照合する。複数個体を識別できる視点を検証する。 |

検証では公式メタデータとのカテゴリ・個体数の差分を保存し、該当する自由行動の応答と参照再生結果を比較する。公式データの目標カテゴリを追加でモデルに提示する方式は採用しない。

取得済みの SimReady 索引には `fixture_island_a01`、`equipment_utility_cart_e01`、`equipment_multi_tier_bin_cart_c01`、`fixture_cabinet_underSink_a01`、`fixture_cabinet_single_a01` が存在する。島型家具、金属カート、シンク下収納などの候補として、各 USD の外観と寸法を確認する。テレビ台には同梱済みの `grab3d_tv_stand` も候補となる。これらの個別物体への適合性は今後の検証対象である。

## 優先度2 — 寸法・支持面・収納の整合

| 対象 | 改善方法 |
|---|---|
| Cabinet、Drawer、Dresser | 既存モデルの本体・引き出し・扉の分離と配置を確認し、家具全体の寸法および可動範囲を参照に合わせる。引き出しだけが浮いて見える箇所は対応家具の存在と支持関係を照合する。 |
| CounterTop、SinkBasin | 天板・収納・流しの組み合わせを参照RGBと照合し、壁掛けシンクや収納付きシンクを使い分ける。支持面の高さを維持する。 |
| Cup、Bowl、Pot、Pan、Box | 現在の直方体代理形状に加え、収納口、内寸、底面、既存収納物を評価する。繰り返し収納操作で参照側と同じ失敗・保持状態を再現する。 |
| Fridge、Microwave、Safe | ヒンジ、開閉方向、扉開放時の収納口、内部棚の実形状の整合を確認する。閉扉中の内容物の視認性も照合する。 |
| Bed、Sofa、Toilet | マットレス、座面、タンクふたなどの実メッシュ支持面と採点上の配置面を比較し、物体のめり込み・浮きを減らす。 |

既存の配置・収納監査を拡張し、複数物体の連続収納、開閉後の配置、家具を介した接触に対して比較試験を行う。

## 優先度3 — 室内構造と視点

全73フロアには簡略な壁・床を共用している。公式フロアごとの部屋寸法、壁の形状、開口部、家具の姿勢・密度を公式環境の観測から取得し、既存の壁・床・建具・室内アセットで再構成する。カメラ位置、画角、物体の見え方、照明状態を代表タスクと複数視点で照合する。

## 検証方針

各改善単位で、GPU 2、500×500 RGB、seed 0 を用い、対象フロアの初期画像と操作後画像を取得する。元の公式固定行動列に対する SR/GC と応答の互換性を確認した後、GPT-6-luna の自由評価を公式 AI2-THOR と移植版で同じ設定で比較する。評価値、失敗理由、描画アセットの出典と差分を記録する。

## 実施結果（2026-12-18）

### 物体集合・既存モデル

公式固定セットの全130軌跡のメタデータを取得し、[物体集合差分](../results/nonfood-quality-improvement/inventory-audit.json) を作成した。比較単位は初期メタデータのカテゴリ別個体数で、戸棚の個別収納部、棚の段、コンロのノブなども含む。

| 130軌跡分の集計 | 補完前 | 補完後 |
|---|---:|---:|
| 移植版の初期物体 | 1,996 | 4,047 |
| 公式との不足個体数（全カテゴリ） | 6,695 | 4,644 |
| 公式との不足個体数（食材6カテゴリを除く） | 6,223 | 4,172 |

公式の初期物体数は8,458件。補完前の値には今回の個別家具調整・Pen/Pan の追加を含む。補完データは既存シーンに存在しなかった非食材カテゴリを中心に作成し、支持家具と配置面が確保できる2,051個を追加した。既存カテゴリの個体数不足や独立した収納部の不足が残る。詳細な未対応理由と公式 ID・移植版 ID の対応は物体集合差分に記載した。

| フロア | 実施内容 |
|---|---|
| 401 | SimReady の `equipment_tool_organizer_cart_j01` を使用し、工具用パネルを除いた3段の金属カートにした。公式の明るい棚との識別性を高めるため、Grab3D の白いランドリー棚から装飾物と収納バスケットを除いて使用した。 |
| 311 | Dresser を引き出し家具の同梱モデルに変更し、実メッシュの支持面にテレビを載せた。公式の DiningTable 上の Pen を追加した。 |
| 24 | 公式メタデータに従い、コンロとカウンターに Pan を1個ずつ追加した。 |
| 23 | 公式 RGB では島型収納家具ではなく椅子付き食卓だったため、既存の無垢天板の食卓と椅子を使用した。 |
| 212 | 棚の最下段の実メッシュ面に WateringCan の底面を合わせた。 |
| 202 | 鍵4個の公式別名の順序を設定した。 |

[追加モデルの出典とライセンス](../isaac_sim/props/reference_inventory/)

### 配置・収納の照合

公式と固定300試行の配置操作482回を照合した。Cup/Mug の細長い物体は縦に収納し、FloorPlan23 の Cup の収納容量と内底を設定した。収納失敗時の保持・落下の動作を回帰テストに追加した。配置時には既存収納物との重なりを避ける利用可能な位置を探索する。

| 代理形状の監査項目 | 従来 | 改善後 |
|---|---:|---:|
| 公式の配置応答との一致 | 482/482 | 482/482 |
| 横方向のはみ出し | 46 | 11 |
| 収納内部の高さ超過 | 0 | 0 |
| 兄弟物体との重なり | 84 | 34 |
| 設定支持面との高さの差 | 0 | 0 |

補完直後は兄弟物体との重なりが207回に増えた。支持面上の空き位置探索により34回まで減少した。ここでの数値は採点・接触用代理形状の監査であり、実メッシュの全接触を計測した値は別途必要となる。[配置監査](../results/nonfood-quality-improvement/placement-audit-final.json)

実メッシュの中心線で、カート天面、棚最下段、Dresser 天面、Cup 内底、食卓天面、コンロ上の Pan の底を照合した。カート天面の高さ差は約0.2 mm、ジョウロ・テレビ・Pan の初期底面は当該中心線の測定高さに合わせた。戸棚・引き出し・家電の個別の内寸、開閉時の全接触面には未照合箇所が残る。

### 室内構造と視点

全73フロアの公式到達可能範囲と静的家具アンカーからシーン別の床・壁範囲を生成した。背面壁、左右側壁、手前壁、天井、室内照明を設定し、既存の床・壁テクスチャを使用した。公式の開口部と壁の詳細形状は取得できておらず、直方形の部屋として近似した。公式初期 RGB と移植版の初期 RGB を照合したところ、アンカーによる座標変換後の視点位置差の中央値は約2.27 m、水平向きの差の中央値は90度だった。視点の初期値には従来のシーン設定を使用している。公式のカメラ経路を正確に再現するには家具と壁の座標の追加照合が必要となる。

### 再生成手順

固定参照のチェックアウトを `UPSTREAM` に設定し、その Python 環境から以下を実行する。公式のデータセットが必要となる。

```bash
PYTHONPATH="$UPSTREAM" python benchmarks/eb_alfred_omniverse/scripts/replay_reference.py \
  --compatibility-suite --inventory --resolution 300 --jobs 3 \
  --output benchmarks/eb_alfred_omniverse/results/reference-inventory
python -m benchmarks.eb_alfred_omniverse.scripts.augment_reference_scenes \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots benchmarks/eb_alfred_omniverse/results/reference-inventory \
  --audit benchmarks/eb_alfred_omniverse/results/inventory-audit.json
```

生成した `reference_additions.json` と `reference_room_bounds.json` はシーンロード時に使用される。今回の実行では対象6軌跡の既存500/300画像・メタデータを再利用し、その他124軌跡を300×300で取得した。参照チェックアウトのリビジョンは固定セットと同じ `9be4e980e9cd6bcb38373cd4aab7c32724bdd401`。

### 最終検証

Isaac Sim 5.1.0、GPU 2、seed 0、500×500 RGB で全300固定試行を再生し、公式 AI2-THOR と初期 GC、行動応答、途中採点、最終 SR/GC、終了理由が全300件一致した。SR は99.67%、GC は99.83%、例外0件。全9,129個の初期物体に描画アセットが割り当てられた。ユニットテスト53件成功。

- [全73フロアの対照画像](../results/nonfood-quality-improvement/verified/all-floor-comparison.jpg)
- [各フロアの500×500 RGBと対象操作画像](../results/nonfood-quality-improvement/verified/rgb/)
- [固定300試行の集計](../results/nonfood-quality-improvement/verified/summary.json)・[公式との照合](../results/nonfood-quality-improvement/verified/reference-comparison.json)・[アセット割当監査](../results/nonfood-quality-improvement/verified/asset-coverage.json)

GPT-6-luna の前回失敗した base 6試行について、公式 AI2-THOR と改善版で同一の固定プロンプト、10-shot、seed 0、単一RGB、環境フィードバックを使用し自由行動の評価を再実施した。base[44] は公式側の500×500初期化が時間内に完了しなかったため両環境を300×300で照合し、その他5件は500×500とした。

| base | 改善前の GC | 公式 GC | 改善版 GC |
|---|---:|---:|---:|
| 19 | 0 | 1 | 1 |
| 25 | 0 | 1/3 | 1 |
| 34 | 0 | 0 | 0 |
| 37 | 1/3 | 1/3 | 1/3 |
| 44 | 1/2 | 0 | 0 |
| 48 | 1/2 | 1 | 1/2 |
| SR | 0% | 33.33% | 33.33% |
| GC | 22.22% | 44.44% | 47.22% |

カートと Dresser の試行が成功に改善した。Pan、Cup、WateringCan の3件は公式・改善版とも失敗し、鍵の2個取得は公式のみ成功した。自由評価の結果は失敗6件の再実行であり、base 全50件の改善後の成績は未測定である。[自由評価の比較データ](../results/nonfood-quality-improvement/gpt6-comparison.json)

## 追加実装（2026-12-18） — 個体数・収納部・開口部・初期視点

### 公式個体との対応

前回補完済みのシーンを基準に、同じカテゴリの不足個体も公式の親容器・位置・個体 ID から補完した。調理器具と家電は最も具体的な親容器を優先し、置ける支持面がある場合に追加した。独立して動く引き出しは本体とトレイに分け、コンロの火口とノブ、棚段、シンクと盆などの構成部品は対応する既存モデルの表示形状を共有する。公式IDの構成部品を表現する際、同じ物理メッシュを重ねて描画する方式を避けた。

| 130軌跡の集計 | 公式 | 前回 | 改善後 |
|---|---:|---:|---:|
| 全物体レコード | 8,458 | 4,047 | 8,444 |
| Cabinet | 908 | 97 | 921 |
| Drawer | 616 | 26 | 587 |
| Shelf | 174 | 60 | 163 |
| CounterTop | 163 | 87 | 156 |
| StoveBurner | 236 | 8 | 230 |
| StoveKnob | 236 | 0 | 230 |
| Window | 193 | 78 | 193 |
| Egg | 111 | 0 | 111 |

4,397件のレコードを追加し、軌跡・カテゴリ別の不足数は4,644件から635件へ減少した。引き出しを支える非操作家具380件とシャワー本体8件などを別途保持するため、カテゴリ別の過剰数は621件ある。全8,444件は公式と1対1対応した個体数とは異なる。詳細は[カテゴリ別集計](../results/reference-layout-refinement/category-counts.csv)と[軌跡別集計](../results/reference-layout-refinement/trajectory-counts.csv)を参照。

### 収納部

- Grab3Dの引き出し本体から閉じた前板を除き、元のトレイメッシュを独立して配置した。開閉は家具の正面向きに沿ってスライドする。
- 既存の収納家具・レンジの実メッシュを測定し、Cabinetの中段・下段、Drawerの底、Fridgeの複数の棚面、Microwaveの内部底面を配置に使用する。収納物の上方余裕と隣接物の重なりから利用可能な棚を選ぶ。
- 公式482回の配置操作応答は全件一致。代理形状の横方向のはみ出し8回、収納内高さ超過0回、計測支持面との差0回、兄弟物体との重なり42回。重なりは前回の34回より増えたため、追加物の支持面配置には改善余地がある。[配置監査](../results/reference-layout-refinement/placement-audit-final.json)

### 開口部・初期カメラ

- 63フロア・130軌跡単位で公式Window全193個に対応する壁開口を作成した。壁のUVを維持し、窓周辺の壁面を矩形の小面に分けた。窓枠・ガラスには既存モデルを使用した。
- 公式の独立型シャワーに既存の開閉扉8件、固定ガラス4件、本体8件を配置した。残るシャワー扉・ガラスは支持構造の配置スペースが不足した。室内出入口の位置は旧AI2-THORの物体メタデータに含まれないため、部屋入口の開口は未再構成である。
- 公式の初期姿勢（エージェント位置、水平向き、俯角）を、既存家具アンカーから得た変換で移植版座標系に反映した。公式環境の生メタデータで確認した視点高差0.675m・画角60度を使用した。変換後座標との水平差中央値は2.27mから0mに減少し、98軌跡は変換位置をそのまま使用、32軌跡は衝突回避のため近傍へ移動した。残差の平均は0.099m、最大1.568m。公式室内構造・家具配置と移植版座標変換自体の誤差は残る。

### 再生成

前回の物体補完データと監査JSON、および公式スナップショットを用いる。

```bash
python -m benchmarks.eb_alfred_omniverse.scripts.refine_reference_scenes \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots benchmarks/eb_alfred_omniverse/results/nonfood-quality-improvement/reference-inventory \
  --prior-audit benchmarks/eb_alfred_omniverse/results/nonfood-quality-improvement/inventory-audit.json \
  --audit benchmarks/eb_alfred_omniverse/results/reference-layout-refinement/inventory-audit.json
```

出力 `isaac_sim/reference_refinements.json` は全130軌跡の追加物体・既存物体の位置更新・開口形状・カメラ姿勢を保持する。生成ファイルの再生成一致を確認した。

最終版のIsaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0による固定300試行は、公式 AI2-THOR と全300件の初期GC・行動応答・途中採点・終了理由が一致した。SR=99.67%、GC=99.83%、最終例外0件。並列実行で描画待ちが長引いた残り8試行は別プロセスで完了した。物体レコード19,703件に描画アセットを対応付け、実メッシュを共有する構成部品は1,299件である。ユニットテスト54件成功。

- [全73フロアの公式・前回・改善後の対照画像](../results/reference-layout-refinement/verified/all-floor-comparison.jpg)
- [固定300試行の公式照合](../results/reference-layout-refinement/verified/reference-comparison.json)
- [描画アセット割当監査](../results/reference-layout-refinement/verified/asset-coverage.json)
- [収納部と窓・シャワー扉の診断画像](../results/reference-layout-refinement/details/)

## 物体不足・出入口・収納物の追加改善

公式130軌跡（73フロア）を初期状態ごとに再照合した。個体不足はカテゴリ単位で公式個体数から移植版個体数を引いた正の差の合計である。室内構造物や既存の余剰個体を含む総数とは区別して集計する。

| 指標 | 前回 | 今回 |
|---|---:|---:|
| 初期物体レコード数（130軌跡） | 8,444 | 9,018 |
| 公式カテゴリの不足個体数 | 635 | 214 |
| 窓開口（130軌跡） | 193 | 193 |
| 室内出入口（130軌跡） | 0 | 174 |
| 公式配置操作との成否一致 | 482/482 | 482/482 |
| 収納物同士の代理形状の重なり | 42 | 14 |
| 支持面からの横方向のはみ出し | 8 | 6 |
| 収納内の高さ超過／支持面との隙間 | 0/0 | 0/0 |

- 既存の Grab3D、NVIDIA 等のモデルを使って574レコードを追加した。うち147件は出入口の扉・扉枠、16件は既存メッシュを共有する部品である。カテゴリ別不足を421個削減した。公式 Unity シーンから3,315件の名前付き物体のメッシュ・コライダー寸法を取得し、追加物体の寸法の根拠にした。大型家具、家電、食器等の配置には支持面・床面・周囲の家具との空き領域を調べ、流し、引き出し、洗濯かごの蓋などを対応する構成部品として追加した。
- ローカルにインストールされた AI2-THOR `thor-201909061227-Linux64` の Unity シーンを読み取り、70フロアで97箇所の出入口を特定した。81箇所は扉や枠のワールド座標メッシュ境界、16箇所は水平壁断面の切れ目（高さ推定）に基づく。原本の Unity メッシュはエクスポートせず、座標・寸法・壁区間・シーン番号等の幾何メタデータのみを記録した。FloorPlan204、410、427では確実な出入口の根拠を確認できなかった。
- 移植版の室内壁へ測定位置を投影し、扉枠・扉には CC0 の既存アセットを用い、開口周辺の壁面を分割した。補完家具には入口前の空き領域を確保し、窓との干渉を解消した。既存の矩形室内シェルへの変換に伴う投影位置の差は中央値0.981m、最大2.847mである。入口内側の奥行き0.46mの代理領域を監査した結果、174箇所のうち59箇所で初期物体との重なりがなく、115箇所で既存家具等との重なりが残る。公式室内壁の形状と家具配置を再構成するための課題として記録した。[入口前の代理形状監査](../results/reference-completion/entrance-clearance.json)
- トイレのタンク上面・便座蓋を個別の支持面として計測し、補完収納物の配置を見直した。引き出し内の薄い物体は、十分な余裕がある場合に別の薄い物体の上面を支持面として使う。形状と空き領域の許す範囲で配置し、公式の操作応答との互換性を保持した。残る214個の不足個体と14件の重なりは以下の監査に記録した。重なりはカウンター、棚、ドレッサー、サイドテーブルの開放面に限られ、戸棚・引き出し・冷蔵庫などの閉じた収納内では検出されなかった。

### 再生成手順

`DATA` は既存のデータセットディレクトリ、`R` は結果ディレクトリ、`UNITY_DATA` は上記の公式 Unity データディレクトリを指定する。抽出スクリプトには `UnityPy` および `numpy` が必要。既存モデル・公式スナップショットの取得手順は前の節を参照する。

```bash
R=benchmarks/eb_alfred_omniverse/results
python benchmarks/eb_alfred_omniverse/scripts/extract_reference_openings.py \
  --unity-data "$UNITY_DATA" \
  --floor-plans benchmarks/eb_alfred_omniverse/isaac_sim/reference_room_bounds.json \
  --output "$R/reference-completion/reference-entrances-exact.json"
python benchmarks/eb_alfred_omniverse/scripts/extract_reference_object_sizes.py \
  --unity-data "$UNITY_DATA" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --output "$R/reference-completion/reference-object-sizes.json"
python -m benchmarks.eb_alfred_omniverse.scripts.complete_reference_scenes \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --prior-audit "$R/nonfood-quality-improvement/inventory-audit.json" \
  --refinement-audit "$R/reference-layout-refinement/inventory-audit.json" \
  --entrances "$R/reference-completion/reference-entrances-exact.json" \
  --object-sizes "$R/reference-completion/reference-object-sizes.json" \
  --audit "$R/reference-completion/inventory-audit.json"
```

- [出入口の公式座標・寸法・変換位置（CSV）](../results/reference-completion/entrance-positions.csv)
- [公式 Unity から取得したフロア別出入口情報](../results/reference-completion/reference-entrances-exact.json)
- [残存する不足個体の軌跡・カテゴリ別一覧（CSV）](../results/reference-completion/remaining-objects.csv)
- [物体数監査](../results/reference-completion/inventory-audit.json)・[配置監査](../results/reference-completion/placement-audit.json)

### 固定試行の最終検証

Isaac Sim 5.1.0、GPU 2、500×500、seed 0で公式固定300試行を実行し、全300件で公式の初期GC、行動、応答、途中採点、終了理由に一致した（SR=99.67%、GC=99.83%、例外0件）。初期物体レコード21,058件にすべて描画アセットを割り当てた（共有メッシュ部品1,322件）。ユニットテスト55件成功。補完データおよび監査JSONの再生成一致も確認した。

- [全73フロアの公式・前回・改善後の比較RGB](../results/reference-completion/verified/all-floor-comparison.jpg)
- [固定300試行の公式照合](../results/reference-completion/verified/reference-comparison.json)
- [最終配置監査](../results/reference-completion/verified/placement-audit.json)・[描画アセット監査](../results/reference-completion/verified/asset-coverage.json)

## 残存不足の全補完と出入口の干渉解消

公式130軌跡について、前回の個体・出入口監査から残った不足物体と配置誤差を再調整した。公式座標を移植版の家具アンカーで変換した位置と、実際の開口中心の水平距離を、前回と同じ指標で比較する。

| 指標 | 前回 | 今回 |
|---|---:|---:|
| 公式カテゴリの不足個体数 | 214 | 0 |
| 初期物体レコード数（130軌跡） | 9,018 | 9,292 |
| 室内出入口 | 174 | 174 |
| 公式位置からの水平差 中央値 | 0.981m | 0.643m |
| 同 平均 | 0.997m | 0.772m |
| 同 最大 | 2.847m | 2.229m |
| 出入口前の代理領域と物体の干渉 | 115 | 0 |
| 扉枠相当の開口代理領域との干渉 | 未計測 | 0 |
| 窓開口 | 193 | 193 |

- 公式の残存不足214個を47フロア、86軌跡に追加した。Pot、Pan、HousePlant、CoffeeMachine、Kettle、Laptop、食材、家具、衛生設備などには同梱または既存の公開USDを使った。収納家具・カウンターの不足した支持スペースには既存モデルの分割カウンター等60レコードを追加した。公式の親カテゴリがある189個のうち135個は同じカテゴリの支持面に配置できた。残る54個は近接する代替支持面や床面を使用した（例：占有済みのコンロから近くのカウンターへの調理器具）。
- 公式Unityの測定壁区間に基づき、28フロアの48箇所（軌跡単位）を室内間仕切りの開口として再構成した。その他の入口は外周壁面の空き区間を探索し、必要な場合に壁面を外側へ移動した。既存家具や初期カメラ位置をできるだけ保持した。部屋の床面積の拡大率は中央値1.116倍、最大1.959倍である。
- 新しい外周壁に窓・壁付け設備を追従させ、窓、家具、扉枠との残存干渉も修正した。出入口前は外周入口で奥行き0.50m、間仕切り入口で両側合計1.0m、高さ1.70m、幅は開口の85%の代理領域で監査した。さらに開口全高・開口幅+0.10m・厚さ0.20mの扉枠相当領域を監査した。全174箇所で、いずれの領域にも独立描画物体の軸平行代理形状との重なりがない。公式の壁・家具配置を完全に一致させるための位置差は残る。
- 公式固定配置操作482回の成否は全件一致した。支持面からの横方向はみ出し6件、開放面の収納物同士の重なり14件、閉じた収納内の高さ超過と支持面との差は0件を維持した。

### 再生成

前節の公式メタデータ、3段階の補完監査、物体寸法およびUnity出入口計測結果を使用する。

```bash
R=benchmarks/eb_alfred_omniverse/results
python -m benchmarks.eb_alfred_omniverse.scripts.finish_reference_layouts \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --prior-audit "$R/nonfood-quality-improvement/inventory-audit.json" \
  --refinement-audit "$R/reference-layout-refinement/inventory-audit.json" \
  --completion-audit "$R/reference-completion/inventory-audit.json" \
  --object-sizes "$R/reference-completion/reference-object-sizes.json" \
  --entrances "$R/reference-completion/reference-entrances-exact.json" \
  --audit "$R/reference-finished/inventory-audit.json"
```

出力 `isaac_sim/reference_finished.json` は新規物体、物体の位置・向きの更新、室内寸法、外周壁および間仕切りの開口情報を保持する。通常の `load_scene` から適用される。

- [復元した214個の源ID・位置・支持面（CSV）](../results/reference-finished/restored-objects.csv)
- [全174出入口の公式・移植位置と前回との差（CSV）](../results/reference-finished/entrance-positions.csv)
- [出入口前および扉枠の干渉監査](../results/reference-finished/entrance-clearance.json)
- [物体数・支持面・室内寸法監査](../results/reference-finished/inventory-audit.json)

### 最終検証

Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で固定300試行を再生した。扉枠の最終調整が入った21軌跡の50試行と、比較画像用の代表2試行を追加再生し、該当する結果を最終データに置き換えた。全300件で公式の初期GC、行動応答、途中採点、終了理由が一致した。SR=99.67%、GC=99.83%、例外0件。初期物体21,700件の描画アセット割当をすべて確認した（共有メッシュ部品1,322件）。ユニットテスト56件成功、生成データと監査JSONの再生成一致を確認した。

- [全73フロアの公式・前回・今回の比較RGB](../results/reference-finished/verified/all-floor-comparison.jpg)
- [固定300試行の公式照合](../results/reference-finished/verified/reference-comparison.json)
- [最終配置監査](../results/reference-finished/verified/placement-audit.json)・[描画アセット監査](../results/reference-finished/verified/asset-coverage.json)

## 出入口の位置誤差上限と収納先の追加修正

前節の174出入口のうち、公式座標の移植版変換位置から1.5mを超えていた23箇所（14フロア、23軌跡）を再配置した。公式の水平座標変換そのものを変更せず、出入口の実際の中心を移動した。測定壁面の向き・寸法を保持し、間仕切りを再配置し、必要に応じて家具とその収納物・共有部品を一体として移動した。FloorPlan203では同寸法・同状態の扉の割り当て順を公式位置と照合し直した。

| 指標 | 前回 | 今回 |
|---|---:|---:|
| 位置誤差1.5m超の出入口 | 23 | 0 |
| 位置誤差 中央値 | 0.643m | 0.621m |
| 位置誤差 平均 | 0.772m | 0.648m |
| 位置誤差 最大 | 2.229m | 1.478m |
| 出入口前・扉枠の代理形状の干渉 | 0 | 0 |
| 追加物体の公式収納先カテゴリとの差 | 54 | 0 |

収納先カテゴリが公式と異なっていた54個（38軌跡）を修正した。公式の収納先カテゴリを持つ追加物体189個すべてでカテゴリが一致した。公式の実際の個体と同じ収納先を優先し、空きがない場合は同カテゴリの別個体・追加の既存支持モデルを使用した。

- 29個の調理器具について、4口レンジの実際の五徳位置を使い、21個は既存レンジの空き五徳・既存レンジの再配置を利用した。残る8個には同梱の Grab3D 携帯コンロを追加した。コンロ全体を表す論理レコードも、実際の1口の位置を算出して使用した。
- 戸棚・引き出し・テーブル・ドレッサー類は空き領域と支持面を照合した。引き出しには寸法に応じて横倒し配置を使用した。必要な場所では既存モデルを利用した追加支持家具12レコードを設けた。
- FloorPlan412の2個の公式 `FloorLamp` はシンクに付く高さ約0.16mの照明であることを公式Unityから測定した。既存のCC0デスクランプのヘッドを利用した照明形状へ交換し、シンクとの公式収納関係を復元した。
- シャワーカーテン・カーテン・TV台は、公式メタデータの収納関係が通常の物体の載置と異なるため、浴槽付属部品、窓付けカーテン、TV台内の共有棚部品として論理的な親関係を復元した。
- 不足カテゴリは0個を維持した。20件の追加支持モデルを含め、130軌跡の初期物体レコードは9,312件となった。収納先カテゴリ一致は公式の個体IDが完全に一致することを保証しない。

### 再生成

現行の `reference_finished.json` と前節の監査結果を使用する。通常のシーン読み込みで `reference_entrance_refinement.json`、`reference_storage_refinement.json` が追加適用される。

```bash
R=benchmarks/eb_alfred_omniverse/results
python -m benchmarks.eb_alfred_omniverse.scripts.repair_entrance_positions \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --audit "$R/entrance-position-repair/audit.json"
python -m benchmarks.eb_alfred_omniverse.scripts.repair_reference_storage \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --prior-audit "$R/nonfood-quality-improvement/inventory-audit.json" \
  --refinement-audit "$R/reference-layout-refinement/inventory-audit.json" \
  --completion-audit "$R/reference-completion/inventory-audit.json" \
  --finished-audit "$R/reference-finished/inventory-audit.json" \
  --object-sizes "$R/reference-completion/reference-object-sizes.json" \
  --audit "$R/storage-repair/audit.json"
```

- [全174出入口の修正前後の位置差](../results/entrance-position-repair/entrance-positions.csv)
- [最終入口の位置誤差・物体干渉監査](../results/entrance-position-repair/final-clearance.json)
- [54個の公式・修正後の収納先カテゴリと個体ID](../results/storage-repair/corrected-receptacles.csv)
- [最終個体数・189個の収納先カテゴリ監査](../results/storage-repair/final-inventory.json)

### 最終検証

Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で公式固定300試行を再生した。全300件で初期GC・行動応答・途中採点・終了理由が公式に一致し、SR=99.67%、GC=99.83%、例外0件。公式配置操作482/482件一致、横方向はみ出し6件、開放面の重なり14件、閉じた収納内の高さ超過と支持面の隙間0件を維持した。初期描画アセット21,743/21,743件割当済み。ユニットテスト58件成功。両方の補正データと監査JSONの再生成一致を確認した。

- [全73フロアの公式・前回・今回の比較RGB](../results/storage-repair/verified/all-floor-comparison.jpg)
- [固定300試行の公式照合](../results/storage-repair/verified/reference-comparison.json)
- [最終配置監査](../results/storage-repair/verified/placement-audit.json)・[描画アセット監査](../results/storage-repair/verified/asset-coverage.json)

## 出入口の位置誤差を0.8m以下に調整

前節の公式座標からの水平位置誤差を再監査し、0.8mを超えていた33フロア・61軌跡の73箇所を対象に調整した。公式座標の変換を保持し、測定された壁面向き、出入口幅・高さ、周辺壁区間を基に、外周開口または間仕切りの開口位置を探索した。家具の干渉がある場合には収納物や構成部品を含む家具単位で移動した。移動量の大きかった配置は、より近い空き領域で成立する候補も探索した。

| 指標 | 前回 | 今回 |
|---|---:|---:|
| 位置誤差0.8m超の出入口 | 73 | 0 |
| 最大位置誤差 | 1.478m | 0.788m |
| 位置誤差中央値 | 0.621m | 0.352m |
| 位置誤差平均 | 0.648m | 0.366m |
| 出入口前・扉枠の物体代理形状の干渉 | 0 | 0 |
| 公式の収納先カテゴリと一致する追加物体 | 189/189 | 189/189 |
| 公式カテゴリ不足 | 0 | 0 |

全174出入口・193窓開口、前回の9,312個の初期物体を維持した。室内外周寸法と初期カメラ座標は保持し、初期カメラ位置への新たな物体の重なりは検出されなかった。出入口の実測寸法と既存家具の代理形状に基づく空き領域を確保するため、一部の家具は大きく移動しており、最大移動量はFloorPlan309のベッドとその上の物体の2.592mであった。全体で475個の非出入口物体に水平位置の更新がある。公式家具配置との位置差は引き続き改善の余地がある。

### 再生成

```bash
R=benchmarks/eb_alfred_omniverse/results
python -m benchmarks.eb_alfred_omniverse.scripts.refine_entrance_alignment \
  --splits-file "$DATA/splits.json" --data-root "$DATA/trajectories" \
  --snapshots "$R/nonfood-quality-improvement/reference-inventory" \
  --audit "$R/entrance-alignment/audit.json"
```

`isaac_sim/reference_entrance_alignment.json` は前節の出入口・収納先補正の後、通常のシーン読み込みで適用する。更新対象は物体の位置・向きと壁開口である。

- [174出入口の公式・移植位置と修正前後の誤差（CSV）](../results/entrance-alignment/entrance-positions.csv)
- [最終位置誤差と干渉・収納先・個体数の監査](../results/entrance-alignment/final-clearance.json)
- [修正対象61軌跡の詳細監査](../results/entrance-alignment/audit.json)

### 最終検証

Isaac Sim 5.1.0、GPU 2、500×500 RGB、seed 0で固定300試行を再生し、家具の移動量を追加調整した3軌跡の9試行を最終データで再生した。全300件が公式の初期GC、行動応答、途中採点、終了理由と一致した。SR=99.67%、GC=99.83%、例外0件。初期描画アセット21,743/21,743件（共有部品1,322件）を割り当てた。配置操作482回の全件一致、横方向はみ出し6件、開放面での重なり14件、閉じた収納内高さ超過・支持面の隙間0件を維持した。ユニットテスト58件成功。最初の可行な配置を再利用した追加探索において、最終補正データと監査JSONの再生成一致を確認した。

- [全73フロアの公式・前回・今回の比較RGB](../results/entrance-alignment/verified/all-floor-comparison.jpg)
- [公式固定300試行の照合](../results/entrance-alignment/verified/reference-comparison.json)
- [最終配置監査](../results/entrance-alignment/verified/placement-audit.json)・[描画アセット監査](../results/entrance-alignment/verified/asset-coverage.json)
