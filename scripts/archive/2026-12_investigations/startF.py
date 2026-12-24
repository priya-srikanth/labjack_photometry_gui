import pandas as pd
M=pd.read_csv(r"N:\MICROSCOPE\Priya\Photometry\qc\bleach_vs_activity_20261218\per_minute.csv")
g=M[(M.minute>=1)&(M.minute<6)].groupby(["fibre","animal","date"]).F.mean().unstack("date")
print((g.div(g[20261204],axis=0)*100).round(0).to_string())
print(g.iloc[:, :1].to_string())
