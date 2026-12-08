# 方法：走棋前如何思考

## 每步棋前的检查
<!-- id: verification_avant_coup | categorie: methode | etiquettes: motif:piece_laissee_en_prise motif:mat_permis motif:prise_perdante motif:piece_en_prise motif:reponse_adverse -->
初学者和中级棋手之间的对局，大多数是因为一个战术失误而输掉，而不是因为计划不好。最值得养成的习惯，是在松手之前快速检查一遍。

第一个问题：对手的这步棋改变了什么？它现在攻击哪个子，打开了哪条线？

第二个问题：在我走完之后的局面里，对手有哪些将军、吃子和威胁？按这个顺序看，因为将军是最具强制性的着法。

第三个问题：我移动的子会不会落到被攻击的格子上？它有保护吗？我移走的这个子原来是否在保护别的东西？

这个检查只需几秒钟，却能避免大多数大错。

## 将军、吃子、威胁
<!-- id: echecs_prises_menaces | categorie: methode | etiquettes: motif:echec motif:mat motif:menace_mat motif:fourchette motif:menace motif:occasion_manquee -->
要找到强着，先看最具强制性的着法：将军，然后吃子，然后威胁。将军迫使对手处理王；吃子往往迫使对手回吃；威胁迫使对手防守。

这个方法双向有效：进攻时它能找到组合，防守时它能看出对手在准备什么。即使一步棋看起来会丢子，只要它是将军，也值得看一看：很多将杀都从带将军的弃子开始。

## 子力价值
<!-- id: valeur_des_pieces | categorie: methode | etiquettes: motif:prise_perdante motif:piece_en_prise motif:piece_laissee_en_prise -->
要判断一次兑换是否划算，可以用“兵”来计算：兵值 1，马值 3，象值 3，车值 5，后值 9。王没有价值，因为失去王就输掉了对局。

马换象是等价交换。用车换马或象会“丢半子”（约 2 个兵）。这些数值只是参考：非常活跃的子力可能比被困住的子力更有价值，而在残局中，接近升变的兵可能和一个子一样值钱。

## 数清进攻者和防守者
<!-- id: compter_attaquants | categorie: methode | etiquettes: motif:prise_perdante motif:piece_en_prise motif:piece_laissee_en_prise motif:defense -->
在某个格子上吃子之前，先数一数有多少子在攻击它、多少子在保护它。如果进攻者更多，吃子通常能得子。如果数量相同，就看子力价值：先用价值最低的子去吃。

常见的错误是用更值钱的子去吃有保护的子：用后去吃一个有兵保护的马，就是用后换马。还要注意同一条线上藏在其他子后面的子（X 光），它们会在第一次吃子后加入。

## 子力被攻击时怎么办
<!-- id: piece_attaquee | categorie: methode | etiquettes: motif:defense motif:menace motif:piece_en_prise -->
当你的子被攻击时，有几种应对方式。把它移到安全的格子。如果进攻者的价值等于或高于它，就用另一个子保护它。用一个子挡住攻击线。吃掉进攻者。或者用更强的威胁反击，例如将军或攻击对方的后。

做选择之前，先看进攻者的价值：被兵攻击的子几乎总是必须移开，因为仅仅保护是不够的（用一个子换一个兵会丢子）。

## 保持主动
<!-- id: initiative | categorie: methode | etiquettes: motif:menace motif:menace_mat motif:echec phase:milieu -->
掌握主动权，就是走出迫使对手应对的着法：威胁、攻击子力、将军。对手忙于应对时，就无法执行自己的计划。

当你掌握主动时，尽量用新的威胁保持它，而不是走缓着。当对手掌握主动时，先化解他的威胁，再寻找能夺回控制权的着法，常常是带先手地出动一个子力。
