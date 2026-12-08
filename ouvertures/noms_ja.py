"""
Noms d'ouvertures en japonais, tirés des noms anglais du livre Lichess.

En japonais, les noms d'ouvertures s'écrivent en katakana, mot à mot dans l'ordre anglais, séparés par « ・ »
(« Sicilian Defense: Najdorf Variation » -> « シシリアン・ディフェンス：ナイドルフ・バリエーション »,
« Queen's Gambit Declined » -> « クイーンズ・ギャンビット・ディクラインド »). La famille est séparée de la variante
par « ： », les variantes entre elles par « 、 ». « with Bd3 » devient « Bd3付き ». Les coups restent en notation
anglaise, comme partout en japonais ; un nom propre inconnu reste en lettres latines.
"""

from __future__ import annotations

import re

KANA = {
    # noms principaux
    "Defense": "ディフェンス", "Opening": "オープニング", "Game": "ゲーム", "Gambit": "ギャンビット",
    "Countergambit": "カウンターギャンビット", "Attack": "アタック", "System": "システム",
    "Variation": "バリエーション", "Variations": "バリエーション", "Line": "ライン", "Formation": "フォーメーション",
    "Setup": "セットアップ", "Trap": "トラップ", "Counterattack": "カウンターアタック", "Sacrifice": "サクリファイス",
    "Refutation": "リフューテーション", "Structure": "ストラクチャー", "Plan": "プラン", "Approach": "アプローチ",
    "Endgame": "エンドゲーム", "Bind": "バインド", "Pin": "ピン", "Check": "チェック", "Retreat": "リトリート",
    "Invitation": "インビテーション", "Transfer": "トランスファー", "Move": "ムーブ", "Order": "オーダー",
    "Fianchetto": "フィアンケット", "Dragon": "ドラゴン", "Hedgehog": "ヘッジホッグ", "Stonewall": "ストーンウォール",
    "Main": "メイン", "Mainline": "メインライン", "Queen's": "クイーンズ", "King's": "キングズ",
    "Bishop's": "ビショップズ", "Knight's": "ナイツ", "Queen": "クイーン", "King": "キング", "Rook": "ルーク",
    "Bishop": "ビショップ", "Knight": "ナイト", "Knights": "ナイツ", "Pawn": "ポーン", "Pawns": "ポーンズ",
    "Fully": "フーリー", "Accepted": "アクセプテッド", "Declined": "ディクラインド", "Refused": "リフューズド",
    "Fried": "フライド", "Liver": "リバー", "Fox": "フォックス", "Two": "ツー", "Three": "スリー", "Four": "フォー",
    "Poisoned": "ポイズンド", "Hanging": "ハンギング", "Exchange": "エクスチェンジ", "Advance": "アドバンス",
    "Center": "センター", "Wing": "ウィング", "Queenside": "クイーンサイド", "Kingside": "キングサイド",
    "Minority": "マイノリティー", "Double": "ダブル", "Development": "ディベロップメント",
    "Correspondence": "コレスポンデンス", "Counter": "カウンター", "Anti": "アンチ",
    # adjectifs
    "Classical": "クラシカル", "Modern": "モダン", "Closed": "クローズド", "Open": "オープン", "Normal": "ノーマル",
    "Symmetrical": "シンメトリカル", "Orthodox": "オーソドックス", "Accelerated": "アクセラレーテッド",
    "Hyperaccelerated": "ハイパーアクセラレーテッド", "Old": "オールド", "Delayed": "ディレイド",
    "Deferred": "ディファード", "Improved": "インプルーブド", "Reversed": "リバースド", "Quiet": "クワイエット",
    "Little": "リトル", "Small": "スモール", "Great": "グレート", "Neo": "ネオ", "Pseudo": "シュード",
    "Semi": "セミ", "Ultra": "ウルトラ", "Eastern": "イースタン", "Western": "ウエスタン",
    "Traditional": "トラディショナル", "Compromised": "コンプロマイズド", "Original": "オリジナル",
    "Fianchettoed": "フィアンケット", "Wild": "ワイルド", "Long": "ロング", "Central": "セントラル",
    "Positional": "ポジショナル", "Sharp": "シャープ", "Standard": "スタンダード", "Full": "フル", "Early": "アーリー",
    "Hybrid": "ハイブリッド", "Swiss": "スイス", "American": "アメリカン", "Siberian": "シベリアン",
    "Sicilian": "シシリアン", "French": "フレンチ", "Scandinavian": "スカンジナビアン", "Italian": "イタリアン",
    "Spanish": "スパニッシュ", "Scotch": "スコッチ", "Dutch": "ダッチ", "English": "イングリッシュ",
    "Catalan": "カタラン", "Polish": "ポーリッシュ", "Hungarian": "ハンガリアン", "Portuguese": "ポルトガル",
    "Czech": "チェコ", "Mexican": "メキシカン", "Australian": "オーストラリアン", "Latvian": "ラトビアン",
    "Irish": "アイリッシュ", "Basque": "バスク", "Russian": "ロシアン", "Indian": "インディアン", "Slav": "スラブ",
    "Austrian": "オーストリアン", "Yugoslav": "ユーゴスラブ", "Swedish": "スウェーディッシュ",
    "Norwegian": "ノルウェージャン", "Greek": "グリーク", "Danish": "デニッシュ", "Baltic": "バルティック",
    "Anglo": "アングロ", "Franco": "フランコ", "East": "イースト", "New": "ニュー", "Flexible": "フレキシブル",
    "Chinese": "チャイニーズ", "Valencian": "バレンシアン", "Symmetry": "シンメトリー", "Symmetric": "シンメトリック",
    "German": "ジャーマン", "Ukrainian": "ウクライニアン", "Argentine": "アルゼンチン", "Defensive": "ディフェンシブ",
    "Rare": "レア", "Immediate": "イミディエイト", "Big": "ビッグ", "Drunken": "ドランクン", "Edge": "エッジ",
    "Unpin": "アンピン", "Push": "プッシュ", "Swap": "スワップ", "Blockade": "ブロッケード", "Castling": "キャスリング",
    "Storm": "ストーム", "Wall": "ウォール", "Mate": "メイト", "Deviations": "デビエーション",
    "Grand": "グラン", "Prix": "プリ", "St.": "セント", "George": "ジョージ", "Simul": "シミュル",
    "Special": "スペシャル", "Wayward": "ウェイワード", "Outflank": "アウトフランク",
    # villes et lieux
    "Berlin": "ベルリン", "Moscow": "モスクワ", "Vienna": "ウィーン", "Paris": "パリ", "London": "ロンドン",
    "Leningrad": "レニングラード", "Budapest": "ブダペスト", "Meran": "メラン", "Petersburg": "ペテルブルク",
    "Stockholm": "ストックホルム", "Warsaw": "ワルシャワ", "Amsterdam": "アムステルダム", "Dresden": "ドレスデン",
    "Venice": "ベニス", "Carlsbad": "カールスバート", "Marienbad": "マリエンバート", "Brooklyn": "ブルックリン",
    "Manhattan": "マンハッタン", "Cambridge": "ケンブリッジ", "Springs": "スプリングス",
    "Scheveningen": "スヘフェニンゲン", "Montevideo": "モンテビデオ", "Valencia": "バレンシア",
    "Saragossa": "サラゴサ", "Halloween": "ハロウィーン", "Zurich": "チューリッヒ", "Hastings": "ヘイスティングズ",
    "Mannheim": "マンハイム", "Barmen": "バルメン", "Agincourt": "アジャンクール", "York": "ヨーク",
    "Rio": "リオ", "Romford": "ロムフォード",
    # animaux et images
    "Rat": "ラット", "Lion": "ライオン", "Lion's": "ライオンズ", "Elephant": "エレファント",
    "Pterodactyl": "プテロダクティル", "Spike": "スパイク", "Bayonet": "バヨネット", "Claw": "クロー",
    "Hippopotamus": "ヒポポタマス", "Orangutan": "オランウータン", "Kangaroo": "カンガルー", "Vulture": "バルチャー",
    "Amazon": "アマゾン", "Creepy": "クリーピー", "Crawly": "クローリー", "Bongcloud": "ボンクラウド",
    "Global": "グローバル", "Sodium": "ソディウム", "Paleface": "ペイルフェイス", "Lemming": "レミング",
    "Canard": "カナール", "Pteranodon": "プテラノドン", "Rhamphorhynchus": "ランフォリンクス",
    "Quetzalcoatlus": "ケツァルコアトルス", "Siroccopteryx": "シロッコプテリクス", "Anhanguera": "アンハングエラ",
    "Mokele": "モケーレ", "Mbembe": "ムベンベ", "Fingerslip": "フィンガースリップ", "Clam": "クラム",
    "Napoleon": "ナポレオン", "Hector": "ヘクトル",
    # noms propres
    "Ruy": "ルイ", "Lopez": "ロペス", "Petrov's": "ペトロフ", "Caro": "カロ", "Kann": "カン",
    "Short": "ショート", "Giuoco": "ジュオコ", "Piano": "ピアノ", "Pianissimo": "ピアニッシモ",
    "Najdorf": "ナイドルフ", "Taimanov": "タイマノフ", "Sveshnikov": "スベシニコフ", "Alapin": "アラピン",
    "Winawer": "ウィナワー", "Tarrasch": "タラッシュ", "Marshall": "マーシャル", "Morphy": "モーフィー",
    "Steinitz": "シュタイニッツ", "Botvinnik": "ボトビニク", "Karpov": "カルポフ", "Kasparov": "カスパロフ",
    "Petrosian": "ペトロシアン", "Smyslov": "スミスロフ", "Tal": "タリ", "Capablanca": "カパブランカ",
    "Alekhine": "アレヒン", "Lasker": "ラスカー", "Euwe": "エイベ", "Spassky": "スパスキー", "Fischer": "フィッシャー",
    "Anderssen": "アンデルセン", "Anderssen's": "アンデルセン", "Keres": "ケレス", "Bronstein": "ブロンシュタイン",
    "Rubinstein": "ルビンシュタイン", "Nimzowitsch": "ニムゾヴィッチ", "Nimzo": "ニムゾ", "Bogo": "ボゴ",
    "Réti": "レティ", "Tartakower": "タルタコワ", "Chigorin": "チゴリン", "Tchigorin": "チゴリン",
    "Tschigorin": "チゴリン", "Pillsbury": "ピルズベリー", "Breyer": "ブライヤー", "Geller": "ゲラー",
    "Larsen": "ラーセン", "Korchnoi": "コルチノイ", "Sämisch": "ゼーミッシュ", "Averbakh": "アベルバフ",
    "Grünfeld": "グリュンフェルト", "Rauzer": "ラウザー", "Richter": "リヒター", "Paulsen": "パウルゼン",
    "Philidor": "フィリドール", "Evans": "エバンス", "Schliemann": "シュリーマン", "Kan": "カン",
    "McCutcheon": "マカッチョン", "Panov": "パノフ", "Pirc": "ピルツ", "Benoni": "ベノニ", "Benko": "ベンコ",
    "Bird": "バード", "Zukertort": "ツケルトート", "Ponziani": "ポンツィアーニ", "Englund": "イングルンド",
    "Owen": "オーウェン", "Albin": "アルビン", "Falkbeer": "ファルクビア", "Blackmar": "ブラックマー",
    "Diemer": "ディーマー", "Torre": "トーレ", "Trompowsky": "トロンポウスキー", "Colle": "コール", "Grob": "グロブ",
    "Smith": "スミス", "Morra": "モーラ", "Max": "マックス", "Lange": "ランゲ", "Kieseritzky": "キーゼリツキー",
    "Muzio": "ムツィオ", "Salvio": "サルビオ", "Cozio": "コツィオ", "Greco": "グレコ", "Bogoljubow": "ボゴリューボフ",
    "Spielmann": "シュピールマン", "Janowski": "ヤノフスキー", "Schlechter": "シュレヒター", "Staunton": "スタントン",
    "Gligoric": "グリゴリッチ", "Polugaevsky": "ポルガエフスキー", "Romanishin": "ロマニシン",
    "Sokolsky": "ソコルスキー", "Petrov": "ペトロフ", "Levenfish": "レベンフィッシュ", "Sozin": "ソージン",
    "Rossolimo": "ロッソリモ", "Nyezhmetdinov": "ネジメトジノフ", "Maróczy": "マローツィ", "Pelikan": "ペリカン",
    "Veresov": "ベレソフ", "Chatard": "シャタール", "Leonhardt": "レオンハルト", "Mieses": "ミーゼス",
    "Fajarowicz": "ファヤロビッチ", "Duras": "ドゥラス", "Lolli": "ロッリ", "Traxler": "トラクスラー",
    "Fritz": "フリッツ", "Ulvestad": "ウルベスタッド", "Noteboom": "ノートボーム", "Ragozin": "ラゴージン",
    "Wade": "ウェイド", "Zaitsev": "ザイツェフ", "Flohr": "フロール", "Mikenas": "ミケナス", "Bernstein": "バーンスタイン",
    "Hanham": "ハンハム", "Krause": "クラウゼ", "Kennedy": "ケネディ", "Stanley": "スタンリー",
    "Blumenfeld": "ブルーメンフェルト", "Charousek": "カロウセク", "Polerio": "ポレリオ", "Steiner": "シュタイナー",
    "Van": "ファン", "Geet": "ヘート", "O'Kelly": "オケリー", "McDonnell": "マクドネル", "Zilbermints": "ジルバーミンツ",
    "Kádas": "カーダシュ", "Myers": "マイヤーズ", "Jaenisch": "イェーニッシュ", "Reshevsky": "レシェフスキー",
    "Ware": "ウェア", "Stoltz": "ストルツ", "Czerniak": "チェルニアク", "Harrwitz": "ハルウィッツ",
    "Blackburne": "ブラックバーン", "Borg": "ボルグ", "Horwitz": "ホロヴィッツ", "Gunderam": "グンデラム",
    "Milner": "ミルナー", "Barry": "バリー", "Allgaier": "アルガイアー", "Noa": "ノア", "Barnes": "バーンズ",
    "Pachman": "パフマン", "Lemberger": "レンベルガー", "Mayet": "マイエト", "Damiano": "ダミアーノ",
    "Göring": "ゲーリング", "From's": "フロム", "From": "フロム", "Krejcik": "クレイチク", "Gurgenidze": "グルゲニゼ",
    "Opocensky": "オポチェンスキー", "Henneberger": "ヘンネベルガー", "Teichmann": "タイヒマン", "Berger": "ベルガー",
    "Panteldakis": "パンテルダキス", "Rosentreter": "ローゼントレーター", "Gunsberg": "ガンズバーグ",
    "Brinckmann": "ブリンクマン", "Panno": "パンノ", "Basman": "バスマン", "Van't": "ファント", "Kruijs": "クライス",
    "Gurevich": "グレビッチ", "Gibbins": "ギビンズ", "Weidenhagen": "ヴァイデンハーゲン", "Ilyin": "イリイン",
    "Zhenevsky": "ジェネフスキー", "Prins": "プリンス", "Lutikov": "ルティコフ", "Simagin": "シマギン",
    "Boleslavsky": "ボレスラフスキー", "Yates": "イェーツ", "l'Hermet": "レルメ", "Urusov": "ウルソフ",
    "Cunningham": "カニンガム", "Schallopp": "シャロップ", "Brentano": "ブレンターノ", "Cochrane": "コクラン",
    "Gedult": "ゲドゥルト", "Bücker": "ビュッカー", "Hergert": "ヘルゲルト", "Carls": "カールス", "Soller": "ゾラー",
    "Hunt": "ハント", "Kmoch": "クモッホ", "Trifunovic": "トリフノビッチ", "Vitolins": "ビトリンシュ",
    "Byrne": "バーン", "Dubois": "デュボワ", "Bastrikov": "バストリコフ", "Bourdonnais": "ブルドネ",
    "Svenonius": "スベノニウス", "Stahlberg": "ストールベリ", "Alatortsev": "アラトルツェフ", "Canal": "カナル",
    "MacLeod": "マクラウド", "Norwalde": "ノルヴァルデ", "Sörensen": "セーレンセン", "Lewis": "ルイス",
    "Bardeleben": "バルデレーベン", "Miles": "マイルズ", "Fraser": "フレーザー", "Ghulam": "グラーム",
    "Kassim": "カッシム", "Rosenthal": "ローゼンタール", "Stafford": "スタッフォード", "Tayler": "テイラー",
    "Cordel": "コルデル", "Showalter": "ショウォルター", "Worrall": "ウォラル", "Rapport": "ラポート",
    "Jobava": "ジョバワ", "Amar": "アマー", "Keene": "キーン", "Keoni": "ケオニ", "Hiva": "ヒバ",
    "Williams": "ウィリアムズ", "Lisitsyn": "リシツィン", "Kotov": "コトフ", "Schmid": "シュミット",
    "Senechaud": "セネショー", "Balogh": "バログ", "Chekhover": "チェホーベル", "Kholmov": "ホルモフ",
    "Stein": "シュタイン", "Labahn": "ラバーン", "Mindeno": "ミンデノ", "Wiel": "ビール", "Mengarini": "メンガリーニ",
    "Abrahams": "エイブラハムズ", "Kupreichik": "クプレイチク", "Guimard": "ギマール", "Haberditz": "ハーバーディッツ",
    "Morozevich": "モロゼビッチ", "Burn": "バーン", "Pollock": "ポロック", "Thorold": "ソロルド",
    "Hamppe": "ハンペ", "Pierce": "ピアース", "Kaufmann": "カウフマン", "Boden": "ボーデン", "Mason": "メイソン",
    "Glek": "グレク", "Harding": "ハーディング", "Romanovsky": "ロマノフスキー", "Rabinovich": "ラビノビッチ",
    "Howell": "ハウエル", "Levitsky": "レビツキー", "Chebanenko": "チェバネンコ", "Makogonov": "マコゴノフ",
    "Riumin": "リューミン", "Clemenz": "クレメンツ", "Bugayev": "ブガエフ", "Schuehler": "シューラー",
    "Columpio": "コルンピオ", "Venezolana": "ベネソラーナ",
    "Laroche": "ラロシュ", "Novosibirsk": "ノボシビルスク", "Pfeiffer": "ファイファー", "Sleipnir": "スレイプニル",
    "Graz": "グラーツ", "Hobbs": "ホッブズ", "Horsefly": "ホースフライ", "Mujannah": "ムジャンナ", "Arctic": "アークティック",
    "Ross": "ロス", "Shabalov": "シャバロフ", "Norfolk": "ノーフォーク", "Folly": "フォリー", "Tennison": "テニソン",
    "Adorjan": "アドリアン", "Snake": "スネーク", "Bled": "ブレッド", "Kurajica": "クライツァ", "Bellon": "ベロン",
    "Hartlaub": "ハルトラウプ", "Beefeater": "ビーフィーター", "Lizard": "リザード", "Robatsch": "ロバッチュ",
    "Lazard": "ラザール", "Omega": "オメガ", "Raptor": "ラプター", "Döry": "デーリ", "Wagner": "ワーグナー",
    "Gibbon": "ギボン", "Duz": "ドゥズ", "Khotimirsky": "ホチミルスキー", "Hromádka": "フロマートカ",
    "Burille": "ブリル", "Sosonko": "ソソンコ", "Nescafe": "ネスカフェ", "Frappe": "フラッペ", "Uhlmann": "ウールマン",
    "Barcza": "バルツァ", "Tate": "テイト", "Carr": "カー", "Goldsmith": "ゴールドスミス", "Colorado": "コロラド",
    "Connection": "コネクション", "Erben": "エルベン", "Wind": "ウィンド", "Goteborg": "ヨーテボリ",
    "Gipslis": "ギプスリス", "Schiller": "シラー", "Pytel": "ピテル", "Welling": "ウェリング", "Alburt": "アルバート",
    "Mongredien": "モングレディエン", "Suttles": "サトルズ", "Cave": "ケーブ", "Ljubojevic": "リュボエビッチ",
    "Unzicker": "ウンツィカー", "Weiss": "ワイス", "Hillbilly": "ヒルビリー", "De": "デ", "Bruycker": "ブライカー",
    "Landau": "ランダウ", "Rasa": "ラサ", "Studier": "シュトゥディア", "Hennig": "ヘニッヒ", "Ivanchuk": "イワンチュク",
    "Seirawan": "セイラワン", "Kronberger": "クロンベルガー", "Santasiere": "サンタシエール", "Chicago": "シカゴ",
    "Carlsen": "カールセン", "Chameleon": "カメレオン", "Westerinen": "ウェステリネン", "Kramnik": "クラムニク",
    "Jaffe": "ジャッフェ", "Palatnik": "パラトニク", "Grigoriev": "グリゴリエフ", "Sherbakov": "シェルバコフ",
    "Adams": "アダムズ", "Lipnitsky": "リプニツキー", "Browne": "ブラウン", "Banzai": "バンザイ", "Leong": "レオン",
    "Duhm": "ドゥーム", "Chistyakov": "チスチャコフ", "Süchting": "ジュヒティング", "Wolf": "ウルフ", "Paoli": "パオリ",
    "Head": "ヘッド", "Lasa": "ラーザ", "Halasz": "ハラース", "Lanc": "ランツ", "Arnold": "アーノルド",
    "Calabrese": "カラブレーゼ", "Frankenstein": "フランケンシュタイン", "Dracula": "ドラキュラ", "Bledow": "ブレドウ",
    "Gianutio": "ジャヌーティオ", "Hein": "ハイン", "Schurig": "シューリッヒ", "Bertin": "ベルタン",
    "Abbazia": "アッバツィア", "Young": "ヤング", "Sarratt": "サラット", "Silberschmidt": "ジルバーシュミット",
    "Riviere": "リビエール", "Whip": "ウィップ", "Neumann": "ノイマン", "Rice": "ライス", "Busch": "ブッシュ",
    "Gass": "ガス", "Corkscrew": "コークスクリュー", "Rellstab": "レルシュタープ", "Millennium": "ミレニアム",
    "Keidansky": "カイダンスキー", "Murrey": "マレー", "Schmidt": "シュミット", "Intermezzo": "インテルメッツォ",
    "Potter": "ポッター", "Belgrade": "ベオグラード", "Dubov": "ドゥボフ", "Kloss": "クロス", "Knorre": "クノレ",
    "Mortimer": "モーティマー", "Janeiro": "ジャネイロ", "Noah's": "ノアズ", "Ark": "アーク", "Wormald": "ウォーモルド",
    "Ekstrom": "エクストレム", "Dilworth": "ディルワース", "Motzko": "モツコ", "Weinsbach": "ヴァインスバッハ",
    "Zeller": "ツェラー", "Popiel": "ポピエル", "Morris": "モリス", "Chandler": "チャンドラー",
    "Wiesbaden": "ヴィースバーデン", "Furman": "フルマン", "Sideline": "サイドライン", "Belyavsky": "ベリャフスキー",
    "Prague": "プラハ", "Szabo": "サボー", "Lundin": "ルンディン", "Lesser": "レッサー", "Hübner": "ヒューブナー",
    "Donner": "ドナー",
    # petits mots des noms étrangers (« El Columpio », « de la », « von », « der »)
    "El": "エル", "La": "ラ", "San": "サン", "de": "デ", "del": "デル", "von": "フォン", "der": "デル",
}
VIDES = {"The"}  # mots qui disparaissent

_MOT = re.compile(r"[A-Za-zÀ-ÿ0-9.+#=]+(?:[-'’][A-Za-zÀ-ÿ0-9]+)*")


def _mot(m: str) -> str | None:
    """Un mot en katakana (« Najdorf » -> « ナイドルフ ») ; None s'il est inconnu."""
    m = m.replace("’", "'")
    if m in KANA:
        return KANA[m]
    if m.endswith("'s") and m[:-2] in KANA:
        return KANA[m[:-2]]
    if "-" in m:  # « Caro-Kann », « Anti-Berlin », « Richter-Rauzer » : chaque moitié
        parts = [_mot(p) for p in m.split("-")]
        if all(parts):
            return "・".join(parts)
    return None


def segment(texte: str) -> str:
    """Un morceau de nom (« Najdorf Variation » -> « ナイドルフ・バリエーション », « with Bd3 » -> « Bd3付き »)."""
    mots = _MOT.findall(texte)
    avec = bool(mots) and mots[0] == "with"
    if avec:
        mots = mots[1:]
    out = ""
    latin_avant = False
    for m in mots:
        if m in VIDES:
            continue
        if m == "and":
            out += "＆"
            latin_avant = False
            continue
        k = _mot(m)
        latin = k is None
        t = m if latin else k
        if out and not out.endswith("＆"):
            out += " " if (latin or latin_avant) else "・"
        out += t
        latin_avant = latin
    return out + ("付き" if avec else "") if out else texte


def famille(nom_en: str) -> str:
    base, _, suite = nom_en.partition(", ")
    t = segment(base)
    if suite:
        t += "、" + "、".join(segment(s) for s in suite.split(", "))
    return t


def nom(nom_en: str) -> str:
    fam, sep, reste = nom_en.partition(": ")
    t = famille(fam)
    if sep:
        t += "：" + "、".join(segment(s) for s in reste.split(", "))
    return t
