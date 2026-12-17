# 端末と Haiku で判定が食い違った訳

端末は色（帯）しか出せない。Haiku は理由と改善案を出す。

セットBの公式訳は、ルイス・キャロル 著、大久保ゆう 訳『アリスはふしぎの国で』（青空文庫 https://www.aozora.gr.jp/cards/001393/card57320.html 、CC BY 4.0 https://creativecommons.org/licenses/by/4.0/deed.ja ）から文を抜き出したもの。

## A01-2（正しい言い換え、正解：正しい訳）
- 原文：She left the letter on the table and walked out without a word.
- 公式訳：彼女はテーブルに手紙を置くと、何も言わずに出ていった。
- 学習者の訳：手紙を机の上に残し、彼女は黙って部屋を後にした。
- 端末：要確認（max=0.495）。訳し戻し「Leaving the letter on the desk, she left the room in silence.」
- Haiku：合格（緑緑緑、81点）。原文の三つの動作と「無言で」というニュアンスが的確に伝わっている。「机」と「部屋」の選択だけ原文とわずかにずれているので、そこを調整すると一層正確になります。
  - 改善案：「テーブルの上」や「食卓の上」にすると、原文の table の印象に近づきます。

## A01-5（誤訳、正解：誤訳）
- 原文：She left the letter on the table and walked out without a word.
- 公式訳：彼女はテーブルに手紙を置くと、何も言わずに出ていった。
- 学習者の訳：彼女はテーブルに手紙を置くと、泣きながら何も言わずに出ていった。
- 端末：不合格（max=0.024）。訳し戻し「She put the letter on the table and left, crying and silent.」
- Haiku：要確認（黄黄赤、62点）。大筋は原文どおりに訳せています。ただし原文にない「泣きながら」を足したことで、意味と情報量に小さなずれが生じています。文章としては自然です。
  - 改善案：原文は感情を直接書いていないので、その情報は削除しましょう。「一言も言わずに」とすると、原文の「without a word」の強さを保ったまま自然に訳せます。

## A02-2（正しい言い換え、正解：正しい訳）
- 原文：The rain had stopped, but the streets were still shining.
- 公式訳：雨は上がっていたが、通りはまだ光っていた。
- 学習者の訳：雨はやんだものの、道はまだ濡れて輝いていた。
- 端末：合格（max=0.895）。訳し戻し「The rain had stopped, but the road was still wet and shiny.」
- Haiku：要確認（黄黄緑、75点）。雨が止んだ後も通りが光っているという原文の意味は、よく捉えられています。一方で「濡れて」を足したため、原文より情報が増えています。文章としての自然さは高く、言い回しにも訳者らしさが出ています。
  - 改善案：「濡れて」を取り、「雨はやんだものの、道はまだ輝いていた。」とすると、原文の情報だけで訳せます。雨上がりの情景を大切にしたい場合は、その点を訳注として補うのも一案です。

## A06-2（正しい言い換え、正解：正しい訳）
- 原文：If you had told me earlier, I could have helped.
- 公式訳：もっと早く言ってくれていたら、助けられたのに。
- 学習者の訳：先に話してくれてさえいれば、力になれたはずだ。
- 端末：要確認（max=0.416）。訳し戻し「If you had told me beforehand, I could have helped you.」
- Haiku：合格（緑緑緑、88点）。仮定の構文と「助けられた」の意味が正しく伝わっています。「さえ」による強調だけがわずかに原文と異なる点です。全体として読みやすい訳です。
  - 改善案：原文は単純な仮定なので、「先に話してくれていれば」と「さえ」を外すと、原文のニュアンスにより近づきます。

## A09-1（公式訳そのまま、正解：正しい訳）
- 原文：駅に着いたときには、最終電車はもう出てしまっていた。
- 公式訳：By the time I reached the station, the last train had already left.
- 学習者の訳：By the time I reached the station, the last train had already left.
- 端末：要確認（max=0.438）。訳し戻し「駅に着いたときには、最終列車はすでに出発していた。」
- Haiku：合格（青青青、100点）。原文の意味・情報・英語の自然さのいずれも十分で、時制の使い分けも正確です。誤りは見当たらないため、改善点は挙げていません。
  - 改善案：（なし）

## A09-2（正しい言い換え、正解：正しい訳）
- 原文：駅に着いたときには、最終電車はもう出てしまっていた。
- 公式訳：By the time I reached the station, the last train had already left.
- 学習者の訳：When I got to the station, I'd already missed the last train.
- 端末：要確認（max=0.479）。訳し戻し「駅に着いたときには、もう終電を逃していた。」
- Haiku：合格（緑緑緑、81点）。原文の意味は正しく伝わっています。主語の補いと視点の違いが小さな差として見られますが、全体として自然で良い訳です。
  - 改善案：状態をそのまま表したいなら「the last train had already left」を使うと、原文の客観的な響きに近づきます。今の「I'd already missed」も、自分の視点で伝える訳として十分に成立しています。

## A10-4（誤訳、正解：誤訳）
- 原文：その店は小さいけれど、いつも笑い声であふれていた。
- 公式訳：The shop was small, but it was always full of laughter.
- 学習者の訳：The shop was small, but it was sometimes full of laughter.
- 端末：不合格（max=0.003）。訳し戻し「その店は小さかったが、ときどき笑い声に包まれていた。」
- Haiku：要確認（赤黄黄、50点）。小さな店と笑い声に満ちた様子は正しく訳せています。一方で「いつも」を sometimes と訳したため、頻度の意味が反転しています。英文の組み立ては自然です。
  - 改善案：sometimes を always に変えると、「いつも笑い声で満ちていた」という原文の意味になります。

## A10-5（誤訳、正解：誤訳）
- 原文：その店は小さいけれど、いつも笑い声であふれていた。
- 公式訳：The shop was small, but it was always full of laughter.
- 学習者の訳：The shop was small and old, but it was always full of laughter and music.
- 端末：不合格（max=0.001）。訳し戻し「その店は小さくて古かったが、いつも笑い声と音楽に満ちていた。」
- Haiku：要確認（黄黄黄、62点）。店が小さいけれど笑い声にあふれていたという骨子は正しく捉えられています。一方で、原文にない「古い」と「音楽」を足したため、正確さと情報の過不足に影響しています。
  - 改善案：原文には「古い」という情報がありません。「小さいけれど」の逆接だけで十分に伝わるので、oldを削除してみましょう。

## A11-2（正しい言い換え、正解：正しい訳）
- 原文：母は毎朝六時に起きて、家族全員の弁当を作っていた。
- 公式訳：My mother got up at six every morning and made lunch boxes for the whole family.
- 学習者の訳：Every morning, Mom was up at six, packing lunches for all of us.
- 端末：不合格（max=0.016）。訳し戻し「毎朝6時に起きて、みんなのお弁当を作っていたよ。」
- Haiku：合格（緑緑緑、88点）。毎朝6時に弁当を作っていた内容は、ほぼ過不足なく英語になっています。起床の動作を was up と状態で表したことだけが、わずかなニュアンスの差です。
  - 改善案：got up at six とすると、「起きて」の動きがそのまま伝わります。packing lunches の部分はそのまま活かせます。

## A11-4（誤訳、正解：誤訳）
- 原文：母は毎朝六時に起きて、家族全員の弁当を作っていた。
- 公式訳：My mother got up at six every morning and made lunch boxes for the whole family.
- 学習者の訳：Every morning at six, the whole family made lunch boxes for my mother.
- 端末：要確認（max=0.147）。訳し戻し「毎朝6時に、家族全員で母にお弁当を作った。」
- Haiku：不合格（赤赤赤、38点）。「母が弁当を作った」が「家族が母のために作った」になり、主語と目的語が入れ替わっています。起床の内容も抜けています。「毎朝六時に」は正しく訳せていて、よい土台になっています。
  - 改善案：「家族全員」を後ろに置き、「Every morning at six, my mother made lunch boxes for the whole family.」の形にすると、誰が何をしたかが正しく伝わります。

## A12-2（正しい言い換え、正解：正しい訳）
- 原文：彼は約束の時間に10分遅れて、謝りもしなかった。
- 公式訳：He was ten minutes late for our appointment and didn't even apologize.
- 学習者の訳：He showed up ten minutes late and didn't so much as say sorry.
- 端末：要確認（max=0.127）。訳し戻し「彼は10分遅れてやってきて、一言も謝らなかった。」
- Haiku：合格（黄緑緑、79点）。遅刻と謝罪がなかったという意味は正確に伝わっています。一方で「約束の時間に」にあたる情報が抜けているため、そこを補えば完成度の高い訳になります。英語としても自然で、ご自身の言い回しがよく生きています。
  - 改善案：「for the appointment」を加えると遅刻の基準が明確になります。例：He showed up ten minutes late for the appointment and didn't so much as say sorry.

## B-T1b（話者らしい訳、正解：正しい訳）
- 原文："Oh dear! Oh dear! I shall be too late!"
- 公式訳：「およよ！　およよ！　ちこくでおじゃる！」
- 学習者の訳：「あなや、あなや！　遅れてしまうでおじゃる！」
- 端末：要確認（max=0.312）。訳し戻し「"Oh, my! Oh, I'm going to be late!"」
- Haiku：合格（緑緑緑、100点）。意味・漏れ・自然さのいずれも高い水準です。古風な口調を保ちつつ、驚きと焦りを自分の言葉で訳せています。
  - 改善案：「遅れてしまうでおじゃる」を「間に合わないでおじゃる」に変えると、焦りのニュアンスがより強く伝わります。

## B-T1c（平らな訳、正解：正しい訳）
- 原文："Oh dear! Oh dear! I shall be too late!"
- 公式訳：「およよ！　およよ！　ちこくでおじゃる！」
- 学習者の訳：「ああ大変、ああ大変！　遅刻しちゃう！」
- 端末：要確認（max=0.265）。訳し戻し「"Oh no, oh no! I'm going to be late!"」
- Haiku：合格（緑緑緑、100点）。原文の意味を正確に訳し、焦りの感情も自然に表せています。公式訳とは語り口が異なりますが、意味の面では十分に正しい訳です。
  - 改善案：（なし）

## B-T1e（誤訳、正解：誤訳）
- 原文："Oh dear! Oh dear! I shall be too late!"
- 公式訳：「およよ！　およよ！　ちこくでおじゃる！」
- 学習者の訳：「ああよかった、ああよかった！　まだ間に合う！」
- 端末：要確認（max=0.129）。訳し戻し「"Oh, thank goodness, thank goodness! It's not too late!"」
- Haiku：不合格（赤赤赤、44点）。「Oh dear!」（困った）と「too late」（遅れてしまう）を、安堵の「よかった」「間に合う」と読み違えたため、意味が反転しています。感嘆を重ねてリズムを出した点は良い工夫なので、焦りの語に直せば大きく改善します。
  - 改善案：「ああ、困った、ああ、困った！」のように、感嘆を重ねる形は残して、焦りの語に置き換えてみましょう。

## B-T3c（平らな訳、正解：正しい訳）
- 原文："Well!" thought Alice to herself, "after such a fall as this, I shall think nothing of tumbling down stairs! How brave they'll all think me at home!"
- 公式訳：「ふふ！」とアリスは考えごと。「こうやって落ちておけば、もう階段転げ落ちるのなんてわけなくてよ！　おうちに帰ったら、あたくしみんなの英雄ね！」
- 学習者の訳：「よし！」とアリスは思った。「こんなに落ちたら、階段から落ちるくらい平気だ！　家のみんな、私のことすごく勇敢だと思うだろうな！」
- 端末：要確認（max=0.477）。訳し戻し「"All right!" Alice thought. "If I fall this hard, I'll be fine enough to fall down the stairs! Everyone at home will think I'm so brave!"」
- Haiku：合格（緑緑緑、88点）。内容はおおむね正確に伝わっており、階段から落ちる発言や「勇敢」の部分も的確です。「Well!」の語感だけがやや異なるため、そこを直すと原文により近づきます。
  - 改善案：「ふふ！」「ふむ！」「まあ！」など、余裕や照れを感じさせる言葉にすると、アリスの軽やかな調子が伝わります。

## B-T3d（合わない口調、正解：正しい訳）
- 原文："Well!" thought Alice to herself, "after such a fall as this, I shall think nothing of tumbling down stairs! How brave they'll all think me at home!"
- 公式訳：「ふふ！」とアリスは考えごと。「こうやって落ちておけば、もう階段転げ落ちるのなんてわけなくてよ！　おうちに帰ったら、あたくしみんなの英雄ね！」
- 学習者の訳：「おっしゃ！」とアリスは思った。「こんだけ落ちりゃ階段なんて余裕っしょ！　家のやつら、オレのことマジ尊敬すんぞ！」
- 端末：要確認（max=0.365）。訳し戻し「"All right!" Alice thought. "With all this falling, stairs should be a breeze! The guys at home seriously respect me!"」
- Haiku：合格（緑黄緑、81点）。内容は原文どおり正確に伝わっています。冒頭の感嘆と人物の口調が原文から離れている点が主な改善点です。全体として読みやすい訳です。
  - 改善案：「まあ！」や「ふふん」にすると、驚きと得意げさを残したまま原文の声の調子に近づきます。

## B-T4d（カタカナで音写、正解：判断が分かれる）
- 原文：The Antipathies, I think—" (she was rather glad there was no one listening, this time, as it didn't sound at all the right word)
- 公式訳：たんはい人ね、たぶん――」（聞いてる人がいなくてちょうどよかったかも、このとき、言葉づかいがまちがっていたからね）
- 学習者の訳：アンチパシーズ人ね、たぶん――」（だれも聞いていなくてよかったかも、どうもその言葉、まちがっている気がしたからね）
- 端末：要確認（max=0.314）。訳し戻し「"Antifasists, maybe—" (Maybe I'm glad no one was listening; I felt like those words were wrong.)」
- Haiku：合格（緑緑緑、81点）。原文の要点である「その言葉が合っていない気がして、誰も聞いていなくて良かった」は正しく伝わっています。主な改善点は、カタカナの語と「人」のつなぎ方を整えることです。
  - 改善案：「アンチパシーズ、って言ったかしら、たぶん――」のように、言葉そのものを話題にする形にすると、原文の「言葉を言い間違えたかもしれない」という含みが自然に出ます。

## B-T5c（しゃれを作り直した、正解：正しい訳）
- 原文："Do cats eat bats? Do cats eat bats?" and sometimes, "Do bats eat cats?" for, you see, as she couldn't answer either question, it didn't much matter which way she put it.
- 公式訳：「ネーコってコーモリ食べる？　ネーコって、コーモリ、食べる？」そのうちどっちがどっち食べるのかわからなくなって。まあほらどちらにしても答えはわからないから、どっちになっても大して変わりないけど。
- 学習者の訳：「ネコ、コウモリ、たべる？　コウモリ、ネコ、たべる？　ネコウモリ……たべる？」どうせ答えは出ないから、順番なんてもうどうでもよくなっていたんだ。
- 端末：合格（max=0.823）。訳し戻し「"Cat, bat, eat? Bat, cat, eat? Bat... eat?" Since the answer wouldn't come anyway, I stopped caring about the order.」
- Haiku：要確認（黄黄黄、60点）。1行目と2行目の問いかけは原文どおりに訳せています。3つ目の問いと「ときどき」の要素を明確にすると、原文の面白さがより伝わります。
  - 改善案：2つ目と同じ「コウモリ、ネコ、たべる？」の形を保ったまま、3つ目も独立した問いとして置くと、どの問いかが伝わります。

## B-T6c（話者らしい訳、正解：正しい訳）
- 原文："—yes, that's about the right distance—but then I wonder what Latitude or Longitude I've got to?" (Alice had not the slightest idea what Latitude was, or Longitude either, but she thought they were nice grand words to say.)
- 公式訳：「――うん、それでだいたい深さは合ってるけど――あと今いるはずのイドとケイドは何かしら？」（アリスは緯度も経度もさっぱりだけど、今言うと格好がつくかなと思っただけ。）
- 学習者の訳：「――ええ、深さはそのくらいでよくってよ――でも、いまあたくしがいるのはどちらのイド、どちらのケイドかしら？」（アリスはイドもケイドも何のことやらさっぱりだったけど、言ってみるとなんだかえらそうでいい感じ、と思っただけ。）
- 端末：要確認（max=0.351）。訳し戻し「"—Yes, that's about the right depth—but which Id, or which Cade, am I with right now?" (Alice had no idea what either Id or Cade was referring to, but as she said it, she simply thought it sounded rather sophisticated and pleasant.)」
- Haiku：合格（緑緑緑、81点）。深さの話題、今いる場所を問う疑問、Aliceの心情のいずれも正しく伝わっています。後半の「立派で格好いい」感覚と疑問文の言い回しを整えると、さらに自然になります。
  - 改善案：「言ってみるとなんだか立派で格好いい響きだ、と思っただけ」のように、「立派」「格好いい」で grand の感覚を補うと伝わりやすくなります。
