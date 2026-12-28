"""Check the v3 notebook without a model. Scoring: right answers must score 1, "apt install" everywhere 0.
Prompts: every request must come out as Gemma's chat template writes it, which trims the spaces around it.

    python3 training/scripts/check_scoring_v3.py      # needs dataset/v3/data (python3 dataset/v3/make.py)
"""
import re,json,os,sys,csv
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src=open(ROOT+'/training/notebooks/v3/shelp_g270_lora_v3.py').read()
def grab(a,b): i=src.index(a); return src[i:src.index(b,i)]
DATA=ROOT+'/dataset/v3/data/shelp-dataset-v3'
ns=dict(shlex=__import__('shlex'),csv=csv,random=__import__('random'),CFG=dict(SEED=42),_probe='a x b',_limit=None,re=re,json=json,os=os,DATA=DATA)
exec(grab('def load(name','PRE, POST'),ns); 
i=src.index('LINE = re.compile'); j=src.index('@torch.no_grad()\ndef generate(users') if '@torch.no_grad()\ndef generate(users' in src else src.index('@torch.no_grad()',i)
exec('\n'.join(l for l in src[i:j].split('\n') if not l.startswith('STOP_IDS')),ns); exec(grab('SYSTEMS = (','results, fails = {}'),ns)
for n in ["test_regression","test_systems","test_paraphrase","test","test_tldr"]:
    rows=ns['load'](n+'.jsonl',3200)
    def gen(u):
        g=[]
        for r in rows:
            if 'accept' in r: g.append('command: %s\nsafety: safe\nexplain: x.'%('none' if r['expect_none'] else r['accept'][0]))
            else: g.append(r['messages'][1]['content'])
        return g
    ns['generate']=gen; m,_=ns['score'](rows,n); assert m['rows']==len(rows) and m['equivalent']==1 and m['fmt']==1,(n,m)
rows=ns['load']('test_systems.jsonl',3200); ns['generate']=lambda u:['command: sudo apt install htop\nsafety: confirm\nexplain: x.']*len(u); m,_=ns['score'](rows,'apt'); assert m['any_option']==0
# Gemma's template: <start_of_turn>user\n + the trimmed text + <end_of_turn>\n<start_of_turn>model\n
class Tok:
    def apply_chat_template(self,messages,**_): return '<start_of_turn>user\n'+messages[0]['content'].strip()+'<end_of_turn>\n<start_of_turn>model\n'
ns['PRE'],ns['POST']=Tok().apply_chat_template([{'content':'x'}]).split('x',1); ns['tok']=Tok()
exec(grab('def prompt_text(','def encode_all('),ns)
for n in ["train","train_small","valid","test","test_paraphrase","test_systems","test_tldr","test_regression"]:
    ns['check_fast_path'](ns['load'](n+'.jsonl'),n+'.jsonl')
print('scoring and prompts work')
