"""Rebuild the demo classifier. Offline only. numpy + scikit-learn."""
from pathlib import Path
import json
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
rng=np.random.default_rng(532)
# Six normalized UV criteria, triangle and texture load, topology and material complexity
x=rng.uniform(.12,.89,(6000,11))
for row in x:
    ids=rng.choice(11,rng.choice([0,1,2,3],p=[.4,.32,.2,.08]),replace=False)
    row[ids]=rng.uniform(.89,1.85,len(ids))
y=(x.max(axis=1)>1) | ((x[:,1]+x[:,2]>1.66)&(x[:,5]>.7))
y^=rng.random(len(x))<.018
m=GradientBoostingClassifier(n_estimators=95,learning_rate=.13,max_depth=4,random_state=532).fit(x,y)
def tree(t,i=0):
    if t.feature[i]<0:return round(float(t.value[i,0,0]*m.learning_rate),7)
    return [int(t.feature[i]),round(float(t.threshold[i]),6),tree(t,t.children_left[i]),tree(t,t.children_right[i])]
data=dict(base=float(np.log(y.mean()/(1-y.mean()))),trees=[tree(e[0].tree_) for e in m.estimators_])
Path(__file__).with_name('demo-model.json').write_text(json.dumps(data,separators=(',',':')))

