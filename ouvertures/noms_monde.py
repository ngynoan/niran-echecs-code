"""
Noms d'ouvertures en espagnol, portugais (Brésil), russe et chinois, tirés des noms anglais du livre Lichess
(« Sicilian Defense: Najdorf Variation » -> « Defensa siciliana: Variante Najdorf » / « Defesa Siciliana:
Variante Najdorf » / « Сицилианская защита: вариант Найдорфа » / « 西西里防御：纳道夫变例 »).

Les grandes familles ont leur nom consacré (FAMILLES) ; le reste suit les règles de chaque langue :
- espagnol et portugais : le nom principal d'abord (Defensa, Variante…), puis les noms propres, les adjectifs
  accordés, les compléments (« del cambio ») et enfin « aceptado / rehusado » ;
- russe : les adjectifs accordés devant le nom (« принятый ферзевый гамбит »), noms propres connus au génitif
  (« вариант Найдорфа ») ;
- chinois : les mots à la suite, dans l'ordre anglais (qualificatifs puis nom principal), sans espaces.
Les coups cités (« with Bd3 ») passent dans la notation de la langue. Un nom propre inconnu reste tel quel.
"""

from __future__ import annotations

import re

from moteur.notation import convertir_coups

from ouvertures import noms_ja

LANGUES = ("es", "pt", "ru", "zh", "ja")  # le japonais a ses propres règles (katakana) : ouvertures/noms_ja.py
_I = {l: i for i, l in enumerate(LANGUES[:4])}

# Familles au nom consacré : anglais -> (espagnol, portugais, russe, chinois)
FAMILLES = {
    "Ruy Lopez": ("Apertura española", "Abertura Espanhola", "Испанская партия", "西班牙开局"),
    "Petrov's Defense": ("Defensa Petrov", "Defesa Petrov", "Русская партия", "俄罗斯防御"),
    "Caro-Kann Defense": ("Defensa Caro-Kann", "Defesa Caro-Kann", "Защита Каро — Канн", "卡罗-卡恩防御"),
    "Nimzo-Indian Defense": ("Defensa nimzoindia", "Defesa Nimzo-Índia", "Защита Нимцовича", "尼姆佐-印度防御"),
    "Bogo-Indian Defense": ("Defensa bogoindia", "Defesa Bogo-Índia", "Защита Боголюбова", "波哥-印度防御"),
    "Neo-Grünfeld Defense": ("Defensa neo-Grünfeld", "Defesa Neo-Grünfeld", "Защита нео-Грюнфельда", "新格林菲尔德防御"),
    "Grünfeld Defense": ("Defensa Grünfeld", "Defesa Grünfeld", "Защита Грюнфельда", "格林菲尔德防御"),
    "Benko Gambit": ("Gambito Benko", "Gambito Benko", "Волжский гамбит", "伯科弃兵"),
    "Benko Gambit Accepted": ("Gambito Benko aceptado", "Gambito Benko Aceito", "Принятый волжский гамбит",
                              "伯科弃兵接受"),
    "Benko Gambit Declined": ("Gambito Benko rehusado", "Gambito Benko Recusado", "Отказанный волжский гамбит",
                              "伯科弃兵拒绝"),
    "Danish Gambit": ("Gambito danés", "Gambito Dinamarquês", "Северный гамбит", "丹麦弃兵"),
    "Danish Gambit Accepted": ("Gambito danés aceptado", "Gambito Dinamarquês Aceito", "Принятый северный гамбит",
                               "丹麦弃兵接受"),
    "Danish Gambit Declined": ("Gambito danés rehusado", "Gambito Dinamarquês Recusado",
                               "Отказанный северный гамбит", "丹麦弃兵拒绝"),
    "Polish Opening": ("Apertura polaca", "Abertura Polonesa", "Дебют Сокольского", "波兰开局"),
    "Queen's Pawn Game": ("Apertura de peón de dama", "Abertura do Peão da Dama", "Дебют ферзевой пешки", "后兵开局"),
    "Queen's Pawn": ("Peón de dama", "Peão da Dama", "Ферзевая пешка", "后兵"),
    "King's Pawn Game": ("Apertura de peón de rey", "Abertura do Peão do Rei", "Дебют королевской пешки", "王兵开局"),
    "King's Pawn Opening": ("Apertura de peón de rey", "Abertura do Peão do Rei", "Дебют королевской пешки",
                            "王兵开局"),
    "King's Knight Opening": ("Apertura del caballo de rey", "Abertura do Cavalo do Rei", "Дебют королевского коня",
                              "王马开局"),
    "Bishop's Opening": ("Apertura de alfil", "Abertura do Bispo", "Дебют слона", "象开局"),
    "Center Game": ("Partida del centro", "Partida do Centro", "Центральный дебют", "中心开局"),
    "Center Game Accepted": ("Partida del centro aceptada", "Partida do Centro Aceita", "Принятый центральный дебют",
                             "中心开局接受"),
    "Four Knights Game": ("Partida de los cuatro caballos", "Partida dos Quatro Cavalos", "Дебют четырёх коней",
                          "四马开局"),
    "Three Knights Opening": ("Apertura de los tres caballos", "Abertura dos Três Cavalos", "Дебют трёх коней",
                              "三马开局"),
    "Vienna Game": ("Partida vienesa", "Partida Vienense", "Венская партия", "维也纳开局"),
    "Vienna Gambit": ("Gambito vienés", "Gambito Vienense", "Венский гамбит", "维也纳弃兵"),
    "Vienna Gambit, with Max Lange Defense": ("Gambito vienés, con la defensa Max Lange",
                                              "Gambito Vienense, com a Defesa Max Lange",
                                              "Венский гамбит, с защитой Макса Ланге", "维也纳弃兵，马克斯·朗格防御"),
    "London System": ("Sistema Londres", "Sistema Londres", "Лондонская система", "伦敦体系"),
    "Elephant Gambit": ("Gambito del elefante", "Gambito do Elefante", "Гамбит слона", "大象弃兵"),
    "English Opening": ("Apertura inglesa", "Abertura Inglesa", "Английское начало", "英国式开局"),
    "Catalan Opening": ("Apertura catalana", "Abertura Catalã", "Каталонское начало", "卡塔兰开局"),
    "Réti Opening": ("Apertura Réti", "Abertura Réti", "Дебют Рети", "列蒂开局"),
    "Bird Opening": ("Apertura Bird", "Abertura Bird", "Дебют Берда", "伯德开局"),
    "Nimzowitsch Defense": ("Defensa Nimzowitsch", "Defesa Nimzowitsch", "Защита Нимцовича (1…Кc6)", "尼姆佐维奇防御"),
    "Scotch Game": ("Partida escocesa", "Partida Escocesa", "Шотландская партия", "苏格兰开局"),
    "Italian Game": ("Partida italiana", "Partida Italiana", "Итальянская партия", "意大利开局"),
    "Hippopotamus Defense": ("Defensa hipopótamo", "Defesa Hipopótamo", "Защита «гиппопотам»", "河马防御"),
    "Kangaroo Defense": ("Defensa canguro", "Defesa Canguru", "Защита «кенгуру»", "袋鼠防御"),
    "Rat Defense": ("Defensa de la rata", "Defesa do Rato", "Защита «крыса»", "老鼠防御"),
    "Lion Defense": ("Defensa del león", "Defesa do Leão", "Защита «лев»", "狮子防御"),
    "Vulture Defense": ("Defensa del buitre", "Defesa do Abutre", "Защита «гриф»", "秃鹫防御"),
    "St. George Defense": ("Defensa San Jorge", "Defesa São Jorge", "Защита Святого Георгия", "圣乔治防御"),
    "Amazon Attack": ("Ataque amazona", "Ataque Amazona", "Атака «амазонка»", "亚马逊攻击"),
    "Fried Fox Defense": ("Defensa del zorro frito", "Defesa da Raposa Frita", "Защита «жареный лис»", "炸狐狸防御"),
    "Creepy Crawly Formation": ("Formación Creepy Crawly", "Formação Creepy Crawly", "Построение «Creepy Crawly»",
                                "Creepy Crawly阵型"),
    "Lasker Simul Special": ("Especial de simultáneas de Lasker", "Especial de Simultânea de Lasker",
                             "Сеансовый вариант Ласкера", "拉斯克车轮战特例"),
    "Formation": ("Formación", "Formação", "Построение", "阵型"),
    "English Orangutan": ("Orangután", "Orangotango", "Орангутан", "猩猩开局"),
    "Pterodactyl Defense": ("Defensa pterodáctilo", "Defesa Pterodáctilo", "Защита «птеродактиль»", "翼龙防御"),
    "Bongcloud Attack": ("Ataque Bongcloud", "Ataque Bongcloud", "Атака «бонгклауд»", "Bongcloud攻击"),
    "Global Opening": ("Apertura global", "Abertura Global", "Дебют «глобал»", "全球开局"),
    "Sodium Attack": ("Ataque sodio", "Ataque Sódio", "Атака «натрий»", "钠攻击"),
    "Paleface Attack": ("Ataque rostro pálido", "Ataque Cara-Pálida", "Атака «бледнолицый»", "白脸攻击"),
    "Lemming Defense": ("Defensa lemming", "Defesa Lemingue", "Защита «лемминг»", "旅鼠防御"),
    "Canard Opening": ("Apertura del pato", "Abertura do Pato", "Дебют «утка»", "鸭子开局"),
    "Indian Defense": ("Defensa india", "Defesa Índia", "Индийская защита", "印度防御"),
    "Slav Indian": ("India eslava", "Índia Eslava", "Славянско-индийская защита", "斯拉夫印度"),
    "Queen's Indian Accelerated": ("India de dama acelerada", "Índia da Dama Acelerada",
                                   "Ускоренная новоиндийская защита", "加速新印度"),
    "Pseudo Queen's Indian Defense": ("Defensa pseudo india de dama", "Defesa Pseudo Índia da Dama",
                                      "Псевдо-новоиндийская защита", "伪新印度防御"),
    "Semi-Slav Defense Accepted": ("Defensa semieslava aceptada", "Defesa Semi-Eslava Aceita",
                                   "Принятая полуславянская защита", "半斯拉夫防御接受"),
    "Blumenfeld Countergambit Accepted": ("Contragambito Blumenfeld aceptado", "Contragambito Blumenfeld Aceito",
                                          "Принятый контргамбит Блюменфельда", "布卢门菲尔德反弃兵接受"),
}

# Le vocabulaire : anglais -> (espagnol, portugais, russe, chinois). Chaque entrée de langue est une suite de
# formes séparées par « | » :
#   N:texte:genre   nom principal (espagnol, portugais : m ou f ; russe : m, f ou n)
#   A:formes        adjectif (espagnol, portugais : masculin:féminin ; russe : masculin:féminin:neutre)
#   C:texte         complément, placé après le nom principal (« del cambio », russe : au génitif)
#   W:texte         mot tel quel (« con », « и »)
# En chinois, simplement le texte (tout se suit dans l'ordre anglais).
LEXIQUE = {
    # noms principaux
    "Defense": ("N:Defensa:f", "N:Defesa:f", "N:защита:f", "防御"),
    "Opening": ("N:Apertura:f", "N:Abertura:f", "N:дебют:m", "开局"),
    "Game": ("N:Partida:f", "N:Partida:f", "N:партия:f", "开局"),
    "Gambit": ("N:Gambito:m|C:del gambito", "N:Gambito:m|C:do Gambito", "N:гамбит:m|C:гамбита", "弃兵"),
    "Countergambit": ("N:Contragambito:m", "N:Contragambito:m", "N:контргамбит:m", "反弃兵"),
    "Attack": ("N:Ataque:m|C:del ataque", "N:Ataque:m|C:do Ataque", "N:атака:f|C:атаки", "攻击"),
    "System": ("N:Sistema:m", "N:Sistema:m", "N:система:f", "体系"),
    "Variation": ("N:Variante:f", "N:Variante:f", "N:вариант:m", "变例"),
    "Variations": ("N:Variantes:f", "N:Variantes:f", "N:варианты:m", "变例"),
    "Line": ("N:Línea:f", "N:Linha:f", "N:линия:f", "线"),
    "Formation": ("N:Formación:f", "N:Formação:f", "N:построение:n", "阵型"),
    "Setup": ("N:Esquema:m", "N:Esquema:m", "N:расстановка:f", "布局"),
    "Trap": ("N:Trampa:f", "N:Armadilha:f", "N:ловушка:f", "陷阱"),
    "Counterattack": ("N:Contraataque:m", "N:Contra-ataque:m", "N:контратака:f", "反击"),
    "Sacrifice": ("N:Sacrificio:m", "N:Sacrifício:m", "N:жертва:f", "弃子"),
    "Refutation": ("N:Refutación:f", "N:Refutação:f", "N:опровержение:n", "驳斥"),
    "Structure": ("N:Estructura:f", "N:Estrutura:f", "N:структура:f", "结构"),
    "Plan": ("N:Plan:m", "N:Plano:m", "N:план:m", "计划"),
    "Approach": ("N:Enfoque:m", "N:Abordagem:f", "N:подход:m", "思路"),
    "Endgame": ("N:Final:m|C:de final", "N:Final:m|C:de Final", "N:эндшпиль:m|C:эндшпиля", "残局"),
    "Bind": ("N:Esquema:m", "N:Esquema:m", "N:схема:f", "包围"),
    "Pin": ("N:Clavada:f", "N:Cravada:f", "N:связка:f", "牵制"),
    "Check": ("N:Jaque:m|C:de jaque", "N:Xeque:m|C:de Xeque", "N:шах:m|C:шаха", "将军"),
    "Retreat": ("N:Retirada:f|C:de retirada", "N:Retirada:f|C:de Retirada", "N:отступление:n|C:отступления", "退却"),
    "Invitation": ("N:Invitación:f", "N:Convite:m", "N:приглашение:n", "邀请"),
    "Transfer": ("N:Transferencia:f", "N:Transferência:f", "N:переброска:f", "转移"),
    "Move Order": ("N:Orden de jugadas:m", "N:Ordem de Lances:f", "N:порядок ходов:m", "次序"),
    "Fianchetto": ("N:Fianchetto:m|C:del fianchetto", "N:Fianchetto:m|C:do Fianchetto",
                   "N:фианкетто:n|C:с фианкетто", "侧翼出象"),
    "Dragon": ("N:Dragón:m|C:del dragón", "N:Dragão:m|C:do Dragão", "N:дракон:m|C:дракона", "龙式"),
    "Hedgehog": ("N:Erizo:m|C:del erizo", "N:Ouriço:m|C:do Ouriço", "N:ёж:m|C:ежа", "刺猬"),
    "Stonewall": ("N:Stonewall:m|C:Stonewall", "N:Stonewall:m|C:Stonewall", "N:каменная стена:f|C:«каменная стена»",
                  "石墙"),
    "Main Line": ("N:Línea principal:f", "N:Linha Principal:f", "N:основная линия:f", "主线"),
    "Mainline": ("N:Línea principal:f", "N:Linha Principal:f", "N:основная линия:f", "主线"),
    "Queen's Knight": ("C:del caballo de dama", "C:do Cavalo da Dama", "C:ферзевого коня", "后翼马"),
    "King's Knight": ("C:del caballo de rey", "C:do Cavalo do Rei", "C:королевского коня", "王翼马"),
    "Queen's Bishop": ("C:del alfil de dama", "C:do Bispo da Dama", "C:ферзевого слона", "后翼象"),
    "King's Bishop": ("C:del alfil de rey", "C:do Bispo do Rei", "C:королевского слона", "王翼象"),
    "Queen's Pawn": ("C:del peón de dama", "C:do Peão da Dama", "C:ферзевой пешки", "后兵"),
    "King's Pawn": ("C:del peón de rey", "C:do Peão do Rei", "C:королевской пешки", "王兵"),
    "Queen's Rook": ("C:de la torre de dama", "C:da Torre da Dama", "C:ферзевой ладьи", "后翼车"),
    "King's Rook": ("C:de la torre de rey", "C:da Torre do Rei", "C:королевской ладьи", "王翼车"),
    "Fully Accepted": ("A:totalmente aceptado:totalmente aceptada", "A:Totalmente Aceito:Totalmente Aceita",
                       "A:полностью принятый:полностью принятая:полностью принятое", "完全接受"),
    "Fried Liver": ("C:Fried Liver", "C:Fried Liver", "C:Фегателло", "炸肝"),
    "Two Knights": ("C:de los dos caballos", "C:dos Dois Cavalos", "C:двух коней", "双马"),
    "Three Knights": ("C:de los tres caballos", "C:dos Três Cavalos", "C:трёх коней", "三马"),
    "Four Knights": ("C:de los cuatro caballos", "C:dos Quatro Cavalos", "C:четырёх коней", "四马"),
    "Four Pawns": ("C:de los cuatro peones", "C:dos Quatro Peões", "C:четырёх пешек", "四兵"),
    "Two Pawns": ("C:de los dos peones", "C:dos Dois Peões", "C:двух пешек", "双兵"),
    "Three Pawns": ("C:de los tres peones", "C:dos Três Peões", "C:трёх пешек", "三兵"),
    "Poisoned Pawn": ("C:del peón envenenado", "C:do Peão Envenenado", "C:с отравленной пешкой", "毒兵"),
    "Hanging Pawns": ("C:de peones colgantes", "C:de Peões Pendentes", "C:висячих пешек", "悬兵"),
    "Exchange": ("C:del cambio", "C:das Trocas", "A:разменный:разменная:разменное", "交换"),
    "Advance": ("C:del avance", "C:do Avanço", "C:с продвижением", "推进"),
    "King's": ("C:de rey", "C:do Rei", "A:королевский:королевская:королевское", "王翼"),
    "Queen's": ("C:de dama", "C:da Dama", "A:ферзевый:ферзевая:ферзевое", "后翼"),
    "Bishop's": ("C:de alfil", "C:do Bispo", "C:слона", "象"),
    "Knight's": ("C:de caballo", "C:do Cavalo", "C:коня", "马"),
    "King": ("C:de rey", "C:do Rei", "C:короля", "王"),
    "Queen": ("C:de dama", "C:da Dama", "C:ферзя", "后"),
    "Rook": ("C:de torre", "C:da Torre", "C:ладьи", "车"),
    "Bishop": ("C:de alfil", "C:do Bispo", "C:слона", "象"),
    "Knight": ("C:de caballo", "C:do Cavalo", "C:коня", "马"),
    "Pawn": ("C:de peón", "C:do Peão", "C:пешки", "兵"),
    "Pawns": ("C:de peones", "C:dos Peões", "C:пешек", "兵"),
    "Center": ("C:del centro", "C:do Centro", "A:центральный:центральная:центральное", "中心"),
    "Wing": ("C:del flanco", "C:da Ala", "A:фланговый:фланговая:фланговое", "侧翼"),
    "Queenside": ("C:del flanco de dama", "C:da Ala da Dama", "C:ферзевого фланга",
                  "后翼"),
    "Kingside": ("C:del flanco de rey", "C:da Ala do Rei", "C:королевского фланга",
                 "王翼"),
    "Minority": ("C:de minorías", "C:da Minoria", "C:меньшинства", "少数"),
    "Double": ("A:doble:doble", "A:Duplo:Dupla", "A:двойной:двойная:двойное", "双"),
    "Development": ("C:de desarrollo", "C:de Desenvolvimento", "C:развития", "出子"),
    "Correspondence": ("C:por correspondencia", "C:por Correspondência", "A:заочный:заочная:заочное", "通讯赛"),
    "Counter": ("A:contra:contra", "A:Contra:Contra", "A:контр:контр:контр", "反"),
    "Anti": ("W:Anti", "W:Anti", "W:Анти", "反"),
    "with": ("W:con", "W:com", "W:с", "带"),
    "and": ("W:y", "W:e", "W:и", "和"),
    "The": ("W:", "W:", "W:", ""),
    # adjectifs
    "Classical": ("A:clásico:clásica", "A:Clássico:Clássica", "A:классический:классическая:классическое", "古典"),
    "Modern": ("A:moderno:moderna", "A:Moderno:Moderna", "A:современный:современная:современное", "现代"),
    "Closed": ("A:cerrado:cerrada", "A:Fechado:Fechada", "A:закрытый:закрытая:закрытое", "封闭"),
    "Open": ("A:abierto:abierta", "A:Aberto:Aberta", "A:открытый:открытая:открытое", "开放"),
    "Normal": ("A:normal:normal", "A:Normal:Normal", "A:обычный:обычная:обычное", "常规"),
    "Symmetrical": ("A:simétrico:simétrica", "A:Simétrico:Simétrica", "A:симметричный:симметричная:симметричное",
                    "对称"),
    "Orthodox": ("A:ortodoxo:ortodoxa", "A:Ortodoxo:Ortodoxa", "A:ортодоксальный:ортодоксальная:ортодоксальное",
                 "正统"),
    "Accelerated": ("A:acelerado:acelerada", "A:Acelerado:Acelerada", "A:ускоренный:ускоренная:ускоренное", "加速"),
    "Hyperaccelerated": ("A:hiperacelerado:hiperacelerada", "A:Hiperacelerado:Hiperacelerada",
                         "A:сверхускоренный:сверхускоренная:сверхускоренное", "超加速"),
    "Old": ("A:antiguo:antigua", "A:Antigo:Antiga", "A:старый:старая:старое", "老"),
    "Delayed": ("A:diferido:diferida", "A:Adiado:Adiada", "A:отложенный:отложенная:отложенное", "延迟"),
    "Deferred": ("A:diferido:diferida", "A:Adiado:Adiada", "A:отложенный:отложенная:отложенное", "延迟"),
    "Improved": ("A:mejorado:mejorada", "A:Melhorado:Melhorada", "A:улучшенный:улучшенная:улучшенное", "改良"),
    "Reversed": ("A:invertido:invertida", "A:Invertido:Invertida", "C:с переменой цвета",
                 "反向"),
    "Accepted": ("A:aceptado:aceptada", "A:Aceito:Aceita", "A:принятый:принятая:принятое", "接受"),
    "Declined": ("A:rehusado:rehusada", "A:Recusado:Recusada", "A:отказанный:отказанная:отказанное", "拒绝"),
    "Refused": ("A:rehusado:rehusada", "A:Recusado:Recusada", "A:отказанный:отказанная:отказанное", "拒绝"),
    "Quiet": ("A:tranquilo:tranquila", "A:Tranquilo:Tranquila", "A:спокойный:спокойная:спокойное", "平稳"),
    "Little": ("A:pequeño:pequeña", "A:Pequeno:Pequena", "A:малый:малая:малое", "小"),
    "Small": ("A:pequeño:pequeña", "A:Pequeno:Pequena", "A:малый:малая:малое", "小"),
    "Great": ("A:gran:gran", "A:Grande:Grande", "A:большой:большая:большое", "大"),
    "Neo": ("A:neo:neo", "A:Neo:Neo", "A:нео:нео:нео", "新"),
    "Pseudo": ("A:pseudo:pseudo", "A:Pseudo:Pseudo", "A:псевдо:псевдо:псевдо", "伪"),
    "Eastern": ("A:oriental:oriental", "A:Oriental:Oriental", "A:восточный:восточная:восточное", "东方"),
    "Western": ("A:occidental:occidental", "A:Ocidental:Ocidental", "A:западный:западная:западное", "西方"),
    "Traditional": ("A:tradicional:tradicional", "A:Tradicional:Tradicional", "A:традиционный:традиционная:традиционное",
                    "传统"),
    "Compromised": ("A:comprometido:comprometida", "A:Comprometido:Comprometida",
                    "A:компрометирующий:компрометирующая:компрометирующее", "妥协"),
    "Original": ("A:original:original", "A:Original:Original", "A:оригинальный:оригинальная:оригинальное", "原始"),
    "Fianchettoed": ("A:en fianchetto:en fianchetto", "A:em Fianchetto:em Fianchetto",
                     "C:с фианкетто", "侧翼出象"),
    "Wild": ("A:salvaje:salvaje", "A:Selvagem:Selvagem", "A:дикий:дикая:дикое", "狂野"),
    "Long": ("A:largo:larga", "A:Longo:Longa", "A:длинный:длинная:длинное", "长"),
    "Central": ("A:central:central", "A:Central:Central", "A:центральный:центральная:центральное", "中心"),
    "Positional": ("A:posicional:posicional", "A:Posicional:Posicional", "A:позиционный:позиционная:позиционное", "局面"),
    "Sharp": ("A:agudo:aguda", "A:Afiado:Afiada", "A:острый:острая:острое", "尖锐"),
    "Standard": ("A:estándar:estándar", "A:Padrão:Padrão", "A:стандартный:стандартная:стандартное", "标准"),
    "Full": ("A:completo:completa", "A:Completo:Completa", "A:полный:полная:полное", "全"),
    "Early": ("A:temprano:temprana", "A:Precoce:Precoce", "A:ранний:ранняя:раннее", "早期"),
    "Main": ("A:principal:principal", "A:Principal:Principal", "A:основной:основная:основное", "主"),
    "Hybrid": ("A:híbrido:híbrida", "A:Híbrido:Híbrida", "A:гибридный:гибридная:гибридное", "混合"),
    "Semi-Classical": ("A:semiclásico:semiclásica", "A:Semiclássico:Semiclássica",
                       "A:полуклассический:полуклассическая:полуклассическое", "半古典"),
    "Semi-Open": ("A:semiabierto:semiabierta", "A:Semiaberto:Semiaberta", "A:полуоткрытый:полуоткрытая:полуоткрытое",
                  "半开放"),
    "Swiss": ("A:suizo:suiza", "A:Suíço:Suíça", "A:швейцарский:швейцарская:швейцарское", "瑞士"),
    "American": ("A:americano:americana", "A:Americano:Americana", "A:американский:американская:американское", "美国"),
    "Siberian": ("A:siberiano:siberiana", "A:Siberiano:Siberiana", "A:сибирский:сибирская:сибирское", "西伯利亚"),
    "Sicilian": ("A:siciliano:siciliana", "A:Siciliano:Siciliana", "A:сицилианский:сицилианская:сицилианское", "西西里"),
    "French": ("A:francés:francesa", "A:Francês:Francesa", "A:французский:французская:французское", "法兰西"),
    "Scandinavian": ("A:escandinavo:escandinava", "A:Escandinavo:Escandinava",
                     "A:скандинавский:скандинавская:скандинавское", "斯堪的纳维亚"),
    "Italian": ("A:italiano:italiana", "A:Italiano:Italiana", "A:итальянский:итальянская:итальянское", "意大利"),
    "Spanish": ("A:español:española", "A:Espanhol:Espanhola", "A:испанский:испанская:испанское", "西班牙"),
    "Scotch": ("A:escocés:escocesa", "A:Escocês:Escocesa", "A:шотландский:шотландская:шотландское", "苏格兰"),
    "Dutch": ("A:holandés:holandesa", "A:Holandês:Holandesa", "A:голландский:голландская:голландское", "荷兰"),
    "English": ("A:inglés:inglesa", "A:Inglês:Inglesa", "A:английский:английская:английское", "英国式"),
    "Catalan": ("A:catalán:catalana", "A:Catalão:Catalã", "A:каталонский:каталонская:каталонское", "卡塔兰"),
    "Polish": ("A:polaco:polaca", "A:Polonês:Polonesa", "A:польский:польская:польское", "波兰"),
    "Hungarian": ("A:húngaro:húngara", "A:Húngaro:Húngara", "A:венгерский:венгерская:венгерское", "匈牙利"),
    "Portuguese": ("A:portugués:portuguesa", "A:Português:Portuguesa", "A:португальский:португальская:португальское",
                   "葡萄牙"),
    "Czech": ("A:checo:checa", "A:Tcheco:Tcheca", "A:чешский:чешская:чешское", "捷克"),
    "Mexican": ("A:mexicano:mexicana", "A:Mexicano:Mexicana", "A:мексиканский:мексиканская:мексиканское", "墨西哥"),
    "Australian": ("A:australiano:australiana", "A:Australiano:Australiana",
                   "A:австралийский:австралийская:австралийское", "澳大利亚"),
    "Latvian": ("A:letón:letona", "A:Letão:Letã", "A:латышский:латышская:латышское", "拉脱维亚"),
    "Irish": ("A:irlandés:irlandesa", "A:Irlandês:Irlandesa", "A:ирландский:ирландская:ирландское", "爱尔兰"),
    "Basque": ("A:vasco:vasca", "A:Basco:Basca", "A:баскский:баскская:баскское", "巴斯克"),
    "Russian": ("A:ruso:rusa", "A:Russo:Russa", "A:русский:русская:русское", "俄罗斯"),
    "Indian": ("A:indio:india", "A:Índio:Índia", "A:индийский:индийская:индийское", "印度"),
    "Slav": ("A:eslavo:eslava", "A:Eslavo:Eslava", "A:славянский:славянская:славянское", "斯拉夫"),
    "Semi-Slav": ("A:semieslavo:semieslava", "A:Semi-Eslavo:Semi-Eslava", "A:полуславянский:полуславянская:полуславянское",
                  "半斯拉夫"),
    "Austrian": ("A:austriaco:austriaca", "A:Austríaco:Austríaca", "A:австрийский:австрийская:австрийское", "奥地利"),
    "Yugoslav": ("A:yugoslavo:yugoslava", "A:Iugoslavo:Iugoslava", "A:югославский:югославская:югославское", "南斯拉夫"),
    "Swedish": ("A:sueco:sueca", "A:Sueco:Sueca", "A:шведский:шведская:шведское", "瑞典"),
    "Norwegian": ("A:noruego:noruega", "A:Norueguês:Norueguesa", "A:норвежский:норвежская:норвежское", "挪威"),
    "Greek": ("A:griego:griega", "A:Grego:Grega", "A:греческий:греческая:греческое", "希腊"),
    "Danish": ("A:danés:danesa", "A:Dinamarquês:Dinamarquesa", "A:датский:датская:датское", "丹麦"),
    "Baltic": ("A:báltico:báltica", "A:Báltico:Báltica", "A:балтийский:балтийская:балтийское", "波罗的海"),
    "Anglo-Indian": ("A:angloindio:angloindia", "A:Anglo-Índio:Anglo-Índia", "A:англо-индийский:англо-индийская:англо-индийское",
                     "英印"),
    "Anglo-Slav": ("A:angloeslavo:angloeslava", "A:Anglo-Eslavo:Anglo-Eslava",
                   "A:англо-славянский:англо-славянская:англо-славянское", "英斯拉夫"),
    "Anglo-Dutch": ("A:angloholandés:angloholandesa", "A:Anglo-Holandês:Anglo-Holandesa",
                    "A:англо-голландский:англо-голландская:англо-голландское", "英荷"),
    "Anglo-Scandinavian": ("A:angloescandinavo:angloescandinava", "A:Anglo-Escandinavo:Anglo-Escandinava",
                           "A:англо-скандинавский:англо-скандинавская:англо-скандинавское", "英斯堪的纳维亚"),
    "Franco-Sicilian": ("A:francosiciliano:francosiciliana", "A:Franco-Siciliano:Franco-Siciliana",
                        "A:франко-сицилианский:франко-сицилианская:франко-сицилианское", "法西"),
    "King's Indian": ("A:indio de rey:india de rey", "A:Índio do Rei:Índia do Rei",
                      "A:староиндийский:староиндийская:староиндийское", "古印度"),
    "Queen's Indian": ("A:indio de dama:india de dama", "A:Índio da Dama:Índia da Dama",
                       "A:новоиндийский:новоиндийская:новоиндийское", "新印度"),
    "Old Indian": ("A:indio antiguo:india antigua", "A:Índio Antigo:Índia Antiga",
                   "A:древнеиндийский:древнеиндийская:древнеиндийское", "老印度"),
    "East Indian": ("A:indio oriental:india oriental", "A:Índio Oriental:Índia Oriental",
                    "A:восточноиндийский:восточноиндийская:восточноиндийское", "东印度"),
    "Nimzo-Indian": ("A:nimzoindio:nimzoindia", "A:Nimzo-Índio:Nimzo-Índia",
                     "C:Нимцовича", "尼姆佐-印度"),
    "Bogo-Indian": ("A:bogoindio:bogoindia", "A:Bogo-Índio:Bogo-Índia", "C:Боголюбова",
                    "波哥-印度"),
    "New": ("A:nuevo:nueva", "A:Novo:Nova", "A:новый:новая:новое", "新"),
    "Flexible": ("A:flexible:flexible", "A:Flexível:Flexível", "A:гибкий:гибкая:гибкое", "灵活"),
    "Chinese": ("A:chino:china", "A:Chinês:Chinesa", "A:китайский:китайская:китайское", "中国"),
    "Valencian": ("A:valenciano:valenciana", "A:Valenciano:Valenciana", "A:валенсийский:валенсийская:валенсийское",
                  "瓦伦西亚"),
    "Symmetry": ("C:de simetría", "C:de Simetria", "C:симметрии", "对称"),
    "Symmetric": ("A:simétrico:simétrica", "A:Simétrico:Simétrica", "A:симметричный:симметричная:симметричное", "对称"),
    "German": ("A:alemán:alemana", "A:Alemão:Alemã", "A:немецкий:немецкая:немецкое", "德国"),
    "Ukrainian": ("A:ucraniano:ucraniana", "A:Ucraniano:Ucraniana", "A:украинский:украинская:украинское", "乌克兰"),
    "Argentine": ("A:argentino:argentina", "A:Argentino:Argentina", "A:аргентинский:аргентинская:аргентинское", "阿根廷"),
    "Defensive": ("A:defensivo:defensiva", "A:Defensivo:Defensiva", "A:защитный:защитная:защитное", "防守"),
    "Rare": ("A:raro:rara", "A:Raro:Rara", "A:редкий:редкая:редкое", "冷门"),
    "Immediate": ("A:inmediato:inmediata", "A:Imediato:Imediata", "A:немедленный:немедленная:немедленное", "立即"),
    "Big": ("A:gran:gran", "A:Grande:Grande", "A:большой:большая:большое", "大"),
    "Drunken": ("A:borracho:borracha", "A:Bêbado:Bêbada", "A:пьяный:пьяная:пьяное", "醉"),
    "Neo-Classical": ("A:neoclásico:neoclásica", "A:Neoclássico:Neoclássica",
                      "A:неоклассический:неоклассическая:неоклассическое", "新古典"),
    "Neo-Orthodox": ("A:neoortodoxo:neoortodoxa", "A:Neo-Ortodoxo:Neo-Ortodoxa",
                     "A:неоортодоксальный:неоортодоксальная:неоортодоксальное", "新正统"),
    "Neo-Modern": ("A:neomoderno:neomoderna", "A:Neo-Moderno:Neo-Moderna", "A:неосовременный:неосовременная:неосовременное",
                   "新现代"),
    "Edge": ("C:del borde", "C:da Borda", "C:края", "边线"),
    "Unpin": ("N:Desclavada:f", "N:Descravada:f", "N:развязка:f", "解除牵制"),
    "Push": ("N:Avance:m", "N:Avanço:m", "N:продвижение:n", "挺进"),
    "Swap": ("N:Cambio:m", "N:Troca:f", "N:размен:m", "交换"),
    "Blockade": ("N:Bloqueo:m", "N:Bloqueio:m", "N:блокада:f", "封锁"),
    "Castling": ("C:del enroque", "C:do Roque", "C:рокировки", "易位"),
    "Storm": ("N:Avalancha:f", "N:Avalanche:f", "N:штурм:m", "冲击"),
    "Wall": ("N:Muro:m", "N:Muro:m", "N:стена:f", "墙"),
    "Mate": ("N:Mate:m|C:del mate", "N:Mate:m|C:do Mate", "N:мат:m|C:мата", "将杀"),
    "Early Deviations": ("N:Desviaciones tempranas:f", "N:Desvios Precoces:m", "N:ранние отклонения:n", "早期偏离"),
    "Knights": ("C:de caballos", "C:de Cavalos", "C:коней", "马"),
    "Grand Prix": ("C:Grand Prix", "C:Grand Prix", "C:«Гран-при»", "大奖赛"),
    "St. George": ("C:San Jorge", "C:São Jorge", "C:Святого Георгия", "圣乔治"),
    # villes et lieux (complément en espagnol et en portugais, adjectif en russe)
    "Berlin": ("C:de Berlín", "C:Berlinense", "A:берлинский:берлинская:берлинское", "柏林"),
    "Moscow": ("C:de Moscú", "C:de Moscou", "A:московский:московская:московское", "莫斯科"),
    "Vienna": ("C:vienés", "C:Vienense", "A:венский:венская:венское", "维也纳"),
    "Paris": ("C:de París", "C:de Paris", "A:парижский:парижская:парижское", "巴黎"),
    "London": ("C:Londres", "C:Londres", "A:лондонский:лондонская:лондонское", "伦敦"),
    "Leningrad": ("C:Leningrado", "C:Leningrado", "A:ленинградский:ленинградская:ленинградское", "列宁格勒"),
    "Budapest": ("C:de Budapest", "C:de Budapeste", "A:будапештский:будапештская:будапештское", "布达佩斯"),
    "Meran": ("C:de Merano", "C:Merano", "A:меранский:меранская:меранское", "梅兰"),
    "Petersburg": ("C:de San Petersburgo", "C:de São Petersburgo", "A:петербургский:петербургская:петербургское",
                   "圣彼得堡"),
    "St. Petersburg": ("C:de San Petersburgo", "C:de São Petersburgo", "A:петербургский:петербургская:петербургское",
                       "圣彼得堡"),
    "Stockholm": ("C:de Estocolmo", "C:de Estocolmo", "A:стокгольмский:стокгольмская:стокгольмское", "斯德哥尔摩"),
    "Warsaw": ("C:de Varsovia", "C:de Varsóvia", "A:варшавский:варшавская:варшавское", "华沙"),
    "Amsterdam": ("C:de Ámsterdam", "C:de Amsterdã", "A:амстердамский:амстердамская:амстердамское", "阿姆斯特丹"),
    "Dresden": ("C:de Dresde", "C:de Dresden", "A:дрезденский:дрезденская:дрезденское", "德累斯顿"),
    "Venice": ("C:de Venecia", "C:de Veneza", "A:венецианский:венецианская:венецианское", "威尼斯"),
    "Carlsbad": ("C:Carlsbad", "C:Carlsbad", "A:карлсбадский:карлсбадская:карлсбадское", "卡尔斯巴德"),
    "Marienbad": ("C:Marienbad", "C:Marienbad", "A:мариенбадский:мариенбадская:мариенбадское", "马里昂巴德"),
    "Brooklyn": ("C:Brooklyn", "C:Brooklyn", "A:бруклинский:бруклинская:бруклинское", "布鲁克林"),
    "Manhattan": ("C:Manhattan", "C:Manhattan", "A:манхэттенский:манхэттенская:манхэттенское", "曼哈顿"),
    "Cambridge Springs": ("C:Cambridge Springs", "C:Cambridge Springs", "C:Кембридж-Спрингс", "剑桥泉"),
    "Scheveningen": ("C:Scheveningen", "C:Scheveningen", "A:шевенингенский:шевенингенская:шевенингенское", "舍维宁根"),
    "Montevideo": ("C:Montevideo", "C:Montevidéu", "A:монтевидеанский:монтевидеанская:монтевидеанское", "蒙得维的亚"),
    "Valencia": ("C:Valencia", "C:Valência", "A:валенсийский:валенсийская:валенсийское", "瓦伦西亚"),
    "Saragossa": ("C:Zaragoza", "C:Saragoça", "A:сарагосский:сарагосская:сарагосское", "萨拉戈萨"),
    "Halloween": ("C:Halloween", "C:Halloween", "C:«Хэллоуин»", "万圣节"),
    # animaux et images (complément)
    "Rat": ("C:de la rata", "C:do Rato", "C:«крыса»", "老鼠"),
    "Lion": ("C:del león", "C:do Leão", "C:«лев»", "狮子"),
    "Lion's": ("C:del león", "C:do Leão", "C:«лев»", "狮子"),
    "Elephant": ("C:del elefante", "C:do Elefante", "C:слона", "大象"),
    "Pterodactyl": ("C:pterodáctilo", "C:Pterodáctilo", "C:«птеродактиль»", "翼龙"),
    "Spike": ("C:Spike", "C:Spike", "C:«шип»", "尖刺"),
    "Bayonet": ("C:de la bayoneta", "C:da Baioneta", "A:штыковой:штыковая:штыковое", "刺刀"),
    "Claw": ("C:de la garra", "C:da Garra", "C:«коготь»", "爪"),
    "Hippopotamus": ("C:hipopótamo", "C:Hipopótamo", "C:«гиппопотам»", "河马"),
    "Orangutan": ("C:orangután", "C:Orangotango", "C:«орангутан»", "猩猩"),
}
POSTPOSES = {"Accepted", "Declined", "Refused"}  # « Gambito de dama rehusado », « Отказанный ферзевый гамбит »

# Noms propres connus. Russe : au génitif (« вариант Найдорфа ») ; chinois : transcription consacrée.
PROPRES = {
    # « Short » est Nigel Short (« Short Variation », « Short Attack »), pas l'adjectif
    "Short": ("Шорта", "肖特"), "Giuoco Piano": ("Джуоко пиано", "意大利慢棋"),
    "Giuoco Pianissimo": ("Джуоко пьяниссимо", "意大利极慢棋"),
    "Najdorf": ("Найдорфа", "纳道夫"), "Taimanov": ("Тайманова", "泰马诺夫"), "Sveshnikov": ("Свешникова", "斯维什尼科夫"),
    "Alapin": ("Алапина", "阿拉平"), "Winawer": ("Винавера", "维纳威尔"), "Tarrasch": ("Тарраша", "塔拉什"),
    "Marshall": ("Маршалла", "马歇尔"), "Morphy": ("Морфи", "莫菲"), "Steinitz": ("Стейница", "斯坦尼茨"),
    "Botvinnik": ("Ботвинника", "鲍特维尼克"), "Karpov": ("Карпова", "卡尔波夫"), "Kasparov": ("Каспарова", "卡斯帕罗夫"),
    "Petrosian": ("Петросяна", "彼得罗相"), "Smyslov": ("Смыслова", "斯梅斯洛夫"), "Tal": ("Таля", "塔尔"),
    "Capablanca": ("Капабланки", "卡帕布兰卡"), "Alekhine": ("Алехина", "阿廖欣"), "Lasker": ("Ласкера", "拉斯克"),
    "Euwe": ("Эйве", "尤伟"), "Spassky": ("Спасского", "斯帕斯基"), "Fischer": ("Фишера", "菲舍尔"),
    "Anderssen": ("Андерсена", "安德森"), "Keres": ("Кереса", "凯列斯"), "Bronstein": ("Бронштейна", "布隆斯坦"),
    "Rubinstein": ("Рубинштейна", "鲁宾斯坦"), "Nimzowitsch": ("Нимцовича", "尼姆佐维奇"), "Réti": ("Рети", "列蒂"),
    "Tartakower": ("Тартаковера", "塔塔科维"), "Chigorin": ("Чигорина", "契戈林"), "Pillsbury": ("Пильсбери", "皮尔斯伯里"),
    "Breyer": ("Брейера", "布雷耶"), "Geller": ("Геллера", "格勒"), "Larsen": ("Ларсена", "拉森"),
    "Korchnoi": ("Корчного", "科尔奇诺伊"), "Sämisch": ("Земиша", "萨米施"), "Averbakh": ("Авербаха", "阿韦尔巴赫"),
    "Grünfeld": ("Грюнфельда", "格林菲尔德"), "Rauzer": ("Раузера", "劳泽"), "Richter": ("Рихтера", "里希特"),
    "Richter-Rauzer": ("Рихтера — Раузера", "里希特-劳泽"), "Paulsen": ("Паульсена", "保尔森"),
    "Philidor": ("Филидора", "菲利道尔"), "Evans": ("Эванса", "埃文斯"), "Schliemann": ("Шлимана", "施利曼"),
    "Kan": ("Кана", "坎恩"), "McCutcheon": ("Маккатчена", "麦卡琴"), "Panov": ("Панова", "帕诺夫"),
    "Pirc": ("Пирца", "皮尔茨"), "Benoni": ("Бенони", "别诺尼"), "Benko": ("Бенко", "伯科"), "Bird": ("Берда", "伯德"),
    "Zukertort": ("Цукерторта", "楚克尔托特"), "Ponziani": ("Понциани", "蓬齐亚尼"), "Englund": ("Энглунда", "英格伦"),
    "Owen": ("Оуэна", "欧文"), "Albin": ("Альбина", "阿尔宾"), "Falkbeer": ("Фалькбеера", "法尔克贝尔"),
    "Blackmar-Diemer": ("Блэкмара — Димера", "布莱克马-迪默"), "Torre": ("Торре", "托雷"),
    "Trompowsky": ("Тромповского", "特罗姆波夫斯基"), "Colle": ("Колле", "科勒"), "Grob": ("Гроба", "格罗布"),
    "Nimzo-Larsen": ("Нимцовича — Ларсена", "尼姆佐-拉森"), "Smith-Morra": ("Смита — Морры", "史密斯-莫拉"),
    "Max Lange": ("Макса Ланге", "马克斯·朗格"), "Kieseritzky": ("Кизерицкого", "基泽里茨基"),
    "Muzio": ("Муцио", "穆齐奥"), "Salvio": ("Сальвио", "萨尔维奥"), "Cozio": ("Коцио", "科齐奥"),
    "Greco": ("Греко", "格雷科"), "Bogoljubow": ("Боголюбова", "博戈柳博夫"), "Spielmann": ("Шпильмана", "斯皮尔曼"),
    "Janowski": ("Яновского", "扬诺夫斯基"), "Schlechter": ("Шлехтера", "施莱希特"), "Staunton": ("Стаунтона", "斯汤顿"),
    "Gligoric": ("Глигорича", "格里戈里奇"), "Polugaevsky": ("Полугаевского", "波卢加耶夫斯基"),
    "Romanishin": ("Романишина", "罗曼尼申"), "Sokolsky": ("Сокольского", "索科尔斯基"), "Petrov": ("Петрова", "彼得罗夫"),
    "Levenfish": ("Левенфиша", "列文菲什"), "Sozin": ("Созина", "索津"), "Rossolimo": ("Россолимо", "罗索里莫"),
    "Nyezhmetdinov-Rossolimo": ("Нежметдинова — Россолимо", "涅日梅特季诺夫-罗索里莫"),
    "Maróczy": ("Мароци", "马罗齐"), "Pelikan": ("Пеликана", "佩利坎"), "Lasker-Pelikan": ("Ласкера — Пеликана", "拉斯克-佩利坎"),
    "Kasparov-Petrosian": ("Каспарова — Петросяна", "卡斯帕罗夫-彼得罗相"), "Veresov": ("Верёсова", "韦列索夫"),
    "Richter-Veresov": ("Рихтера — Верёсова", "里希特-韦列索夫"), "Caro-Kann": ("Каро — Канн", "卡罗-卡恩"),
    "Alekhine-Chatard": ("Алехина — Шатара", "阿廖欣-沙塔尔"), "Leonhardt": ("Леонгардта", "莱昂哈特"),
    "Mieses": ("Мизеса", "米塞斯"), "Euwe-Alekhine": ("Эйве — Алехина", "尤伟-阿廖欣"), "Fajarowicz": ("Фаярович", "法亚罗维奇"),
    "Tschigorin": ("Чигорина", "契戈林"), "Duras": ("Дураса", "杜拉斯"), "Lolli": ("Лолли", "洛利"),
    "Traxler": ("Тракслера", "特拉克斯勒"), "Fritz": ("Фрица", "弗里茨"), "Ulvestad": ("Ульвестада", "乌尔维斯塔"),
    "Noteboom": ("Нотебоома", "诺特博姆"), "Ragozin": ("Рагозина", "拉戈津"),
    "Wade": ("Уэйда", "韦德"), "Zaitsev": ("Зайцева", "扎伊采夫"),
    "Flohr": ("Флора", "弗洛尔"), "Mikenas": ("Микенаса", "米克纳斯"), "Bernstein": ("Бернштейна", "伯恩斯坦"),
    "Tchigorin": ("Чигорина", "契戈林"), "Hanham": ("Хэнхема", "汉纳姆"), "Krause": ("Краузе", "克劳泽"),
    "Kennedy": ("Кеннеди", "肯尼迪"), "Stanley": ("Стэнли", "斯坦利"), "Anderssen's": ("Андерсена", "安德森"),
    "Petrov's": ("Петрова", "彼得罗夫"), "Blumenfeld": ("Блюменфельда", "布卢门菲尔德"), "Charousek": ("Харузека", "哈鲁泽克"),
    "Polerio": ("Полерио", "波莱里奥"), "Steiner": ("Штейнера", "施泰纳"), "Bogo": ("Боголюбова", "博戈"),
}

_MOT = re.compile(r"[A-Za-zÀ-ÿ0-9.+#=]+(?:[-'’][A-Za-zÀ-ÿ0-9]+)*")
_MAX_GROUPE = max(len(k.split(" ")) for k in LEXIQUE)
_HAN = re.compile(r"[一-鿿，]")


def _formes(mot: str, langue: str) -> dict[str, list[str]]:
    """{"N": [texte, genre], "A": [...], "C": [texte], "W": [texte]} pour un mot du lexique."""
    out = {}
    for f in LEXIQUE[mot][_I[langue]].split("|"):
        sorte, _, reste = f.partition(":")
        out[sorte] = reste.split(":") if sorte in ("N", "A") else [reste]
    return out


def _accord(formes: list[str], genre: str, langue: str) -> str:
    if langue == "ru":
        return formes[{"m": 0, "f": 1, "n": 2}.get(genre, 0)]
    return formes[1] if genre == "f" else formes[0]


def _propre(mot: str, langue: str) -> str:
    """Un nom propre (ou un coup) : forme connue en russe et en chinois, sinon tel quel."""
    if mot in PROPRES and langue in ("ru", "zh"):
        return PROPRES[mot][0 if langue == "ru" else 1]
    sans = re.sub(r"['’]s$", "", mot)
    if sans != mot and sans in PROPRES and langue in ("ru", "zh"):
        return PROPRES[sans][0 if langue == "ru" else 1]
    return convertir_coups(sans, "en", langue)


def _groupes(texte: str) -> list[str]:
    """Les mots, regroupés quand plusieurs forment une entrée du lexique (« Two Knights », « Main Line »)."""
    mots = _MOT.findall(texte)
    out, k = [], 0
    while k < len(mots):
        for n in range(min(_MAX_GROUPE, len(mots) - k), 0, -1):
            g = " ".join(mots[k:k + n])
            if n == 1 or g in LEXIQUE or g in PROPRES:
                # nom propre de plusieurs mots (« Max Lange ») : regroupé aussi
                out.append(g)
                k += n
                break
    return out


def _zh(groupes: list[str]) -> str:
    out = ""
    for g in groupes:
        t = LEXIQUE[g][3] if g in LEXIQUE else _propre(g, "zh")
        if out and t and not _HAN.match(t[0]) and not _HAN.match(out[-1]):
            out += " "  # deux mots latins (noms propres, coups) : séparés
        out += t
    return out


def _majuscule(s: str) -> str:
    return s[:1].upper() + s[1:]


def _segment(texte: str, langue: str) -> str:
    """Un morceau de nom (« Najdorf Variation », « Classical Variation », « with Bd3 »)."""
    groupes = _groupes(texte)
    if not groupes:
        return texte
    if langue == "zh":
        return _zh(groupes)
    tetes = [k for k, g in enumerate(groupes) if g in LEXIQUE and "N" in _formes(g, langue)]
    if not tetes:  # pas de nom principal (« Closed », « with Bd3 ») : mot à mot (sous-entendu : la variante)
        genre = "m" if langue == "ru" else "f"
        out = []
        for g in groupes:
            if g not in LEXIQUE:
                out.append(_propre(g, langue))
                continue
            f = _formes(g, langue)
            out.append(_accord(f["A"], genre, langue) if "A" in f else (f.get("W") or f.get("C"))[0])
        out = " ".join(x for x in out if x)
        return out if groupes[0] in ("with", "and") else _majuscule(out)
    pos = tetes[-1]
    nom, genre = _formes(groupes[pos], langue)["N"]
    adjectifs, postposes, complements, propres, apres = [], [], [], [], []
    for k, g in enumerate(groupes):
        if k == pos:
            continue
        if g not in LEXIQUE:
            (propres if k < pos else apres).append(_propre(g, langue))
            continue
        f = _formes(g, langue)
        if "A" in f:
            (postposes if g in POSTPOSES else adjectifs).append(_accord(f["A"], genre, langue))
        elif "C" in f:
            complements.append(f["C"][0])
        elif "W" in f:
            (propres if k < pos else apres).append(f["W"][0])
        else:  # un autre nom principal avant la tête, sans forme de complément : tel quel
            complements.append(f["N"][0].lower() if langue != "pt" else f["N"][0])
    if langue == "ru":
        if propres and complements == [] and not adjectifs and not postposes:
            out = [nom] + propres + apres  # « вариант Найдорфа »
        else:
            out = postposes + adjectifs + [nom] + complements + propres + apres
    else:
        out = [nom] + propres + adjectifs + complements + postposes + apres
    return _majuscule(" ".join(x for x in out if x))


def famille(nom_en: str, langue: str) -> str:
    """Le nom d'une famille (avant « : »)."""
    if langue == "ja":
        return noms_ja.famille(nom_en)
    i = _I[langue]
    if nom_en in FAMILLES:
        return FAMILLES[nom_en][i]
    base, _, suite = nom_en.partition(", ")
    if base in FAMILLES:
        t = FAMILLES[base][i]
    else:
        mots = base.split(" ")
        t = _segment(base, langue)
        if mots[-1] in POSTPOSES and " ".join(mots[:-1]) in FAMILLES:  # « Benko Gambit Accepted »
            racine = FAMILLES[" ".join(mots[:-1])][i]
            post = _segment(mots[-1], langue)
            if langue == "zh":
                t = racine + post
            elif langue == "ru":
                t = _majuscule(post.lower() + " " + racine[:1].lower() + racine[1:])
            else:
                t = racine + " " + (post if langue == "pt" else post.lower())
    if suite:
        sep = "，" if langue == "zh" else ", "
        t += sep + sep.join(_segment(s, langue) for s in suite.split(", "))
    return t


def nom(nom_en: str, langue: str) -> str:
    """Le nom complet d'une ligne du livre dans la langue voulue."""
    if langue not in LANGUES:
        return nom_en
    if langue == "ja":
        return noms_ja.nom(nom_en)
    fam, sep, reste = nom_en.partition(": ")
    t = famille(fam, langue)
    if sep:
        if langue == "zh":
            t += "：" + "，".join(_segment(s, langue) for s in reste.split(", "))
        else:
            t += ": " + ", ".join(_segment(s, langue) for s in reste.split(", "))
    return t
