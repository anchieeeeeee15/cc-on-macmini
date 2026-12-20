import json
import os
O=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','orca','status')+'/'
st=lambda n: json.load(open(O+n+'.json',encoding='utf-8'))
d=json.load(open('boxes.json')); rows={r['id']:r for r in d['rows']}
def t(s): return s['last_run'][:16].replace('T',' ')
def up(i,f,**kw):
    s=st(f); r=rows[i]; r['state']=kw.pop('state',s['state']); r['updated']=t(s); r.update(kw)
up('G0','⑪目標の追跡',num='7箱',label='外れ1・動いていない6（12/20 19:30）',latest='12/20 19:30に初めての追跡が動いた。外れ1（素材、後で直して順調に）・動いていない6。休場の夜と初回前の箱を外すと、実際に止まっているのは投稿だけ（追跡_2026-12-20.md）')
up('T1','①デイトレ',latest='状態ファイルは15:24の棚卸しのままで「動いていない」と出ている。売買プログラムの報告は12/17・12/18の17:01に書けている。12/20 20:40にanalysis-botが状態を書き直す。12/21の夜から12/20の戦略で動く。過去のシミュレーションは手数料込み約−17.2万円（推定）')
up('T2','②100倍オプション',latest='デイトレと同じ。状態ファイルは15:24の棚卸しのまま。合図の回数はまだ0回（段階表の条件：合図10回で手数料込みプラス）')
up('M1','③素材',num='対象外',label='12/19は取引のない夜（数えない）',latest='12/19（土）は米国の取引がない夜なので外れにしない（boxes.pyを直した、12/20 19:4x）。12/16〜18は書けている',gaps='素材をあとで探せる置き場（索引）がない')
up('D1','④需要メモ',latest='出た席はまだなし。需要から作る流れの初回は12/21 6:40。9:00に出ていなければ編集長が席を名指しする')
up('W1','⑤テキスト',num='0 / 1',label='今日の下書き（日曜は1本。初回 12/21 7:30）',latest='見本v6.1は全部の点検を通った。初回は12/21 7:30')
up('V1','⑥画像・動画',num='2本',label='直近7日の動画（目標1本）・画像33枚',latest='直近7日に動画2本・画像33枚。目標どおり')
up('P1','⑦投稿',latest='公開0本／17本。来週いちばんに直す箱：判定を通った下書きを毎朝9:00に一式にして、本人の「はい」を1本ずつ取る')
up('N1','⑧数字回収',state='not_running',latest='数字が取れる投稿がまだない（7サイトとも投稿なし）。投稿が動けば動く')
up('C1','⑨個人ブランド事業',state='hers',num='段階0（1/4）',label='副業規定は確認済み',latest='会社の副業規定の確認は済んだ（12/20）。次は相談のメニュー1枚、事例2件、窓口1か所',gaps='相談のメニュー（対象・成果・期間・値段）、事例2件、窓口がまだない')
up('C2','⑨個人ブランド事業',state='hers')
up('T3','⑩投資信託積立',state='hers',latest='本人の積立（22万円/月）。記録だけ。本人が言ったら司会が記録する')
d['meta'][0]['value']=d['meta'][0]['value'].replace('（12/20 15:27）','（12/20 19:32、Mac miniから押し出した控え）')
json.dump(d,open('boxes.json','w'),ensure_ascii=False,indent=1)
for r in d['rows']: print(r['id'],r['state'],r['num'],r['updated'])
