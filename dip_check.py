"""等低點 vs 每月直接買（首頁「等低點划算嗎？」的數字來源）。用法：py -X utf8 dip_check.py"""
import claims
import list_rule
def sim(d,p,rule,lo=0,hi=None):
    """每月第一個交易日收到 1 元。rule: None=馬上買；(門檻, 最長等幾個月)。訊號隔一日收盤成交。"""
    hi=hi or len(d); cash=[];u=0;paid=0;wait=[];mn=0
    for i in range(lo,hi):
        if i==lo or d[i][:7]!=d[i-1][:7]: cash.append(mn);paid+=1;mn+=1
        if not cash: continue
        if rule is None: go=len(cash)
        else:
            dd=p[i-1]/max(p[i-252:i])-1
            go=len(cash) if dd<=rule[0] else sum(1 for m in cash if rule[1] and mn-1-m>=rule[1])
        for m in cash[:go]: u+=1/p[i]; wait.append(mn-1-m)
        cash=cash[go:]
    return (u*p[hi-1]+len(cash))/paid,(sum(wait)/len(wait) if wait else 0),len(cash)
def perfect(d,p,lo,hi=None):
    hi=hi or len(d);g={}
    for i in range(lo,hi): g.setdefault(d[i][:7],[]).append(p[i])
    return sum(p[hi-1]/min(x) for x in g.values())/len(g)
R={"跌10%才買":(-.1,0),"跌20%才買":(-.2,0),"跌30%才買":(-.3,0),"跌10%才買,最多等12月":(-.1,12),"跌20%才買,最多等12月":(-.2,12)}
e=claims.series("0050.TW");e=[(a,v) for (a,_,_),v in zip(e,list_rule.clean([x[2] for x in e])) if v]
t=[(a,v) for a,_,v in claims.series("^TWII","30y","close") if v]
for nm,s in(("0050含息",e),("加權不含息",t)):
    d=[str(a)[:10] for a,_ in s];p=[v for _,v in s];b=sim(d,p,None,252)[0]
    print(nm,d[252],d[-1],"每月買: 1元變 %.2f"%b,"| 每月都買在當月最低(事後諸葛) %+.1f%%"%(100*(perfect(d,p,252)/b-1)))
    st=[i for i in range(252,len(d)-1240) if d[i][:7]!=d[i-1][:7]]   # 每月起跑、各持續 5 年
    for k,r in R.items():
        v,w,c=sim(d,p,r,252); q=[sim(d,p,r,i,i+1240)[0]/sim(d,p,None,i,i+1240)[0]-1 for i in st]
        q.sort(); print("  %-18s 全期 %+.1f%%  平均等 %.1f 月 剩現金 %d | 5年窗 %d 個: 贏 %.0f%% 中位 %+.1f%% 最差 %+.1f%% 最好 %+.1f%%"%(k,100*(v/b-1),w,c,len(q),100*sum(x>0 for x in q)/len(q),100*q[len(q)//2],100*q[0],100*q[-1]))
    # 跌到門檻「當下買」之後一年
    for th in(-.1,-.2,-.3):
        ev=[];last=-999
        for i in range(252,len(p)):
            dd=p[i]/max(p[i-251:i+1])-1
            if dd<=th and i-last>=120: ev.append(i);last=i
            elif dd<=th: last=last
        ev=[i for i in ev if i+252<len(p)]
        fw=[p[i+252]/p[i]-1 for i in ev]; mn=[min(p[i:i+252])/p[i]-1 for i in ev]
        if ev: print("  跌到%d%% %d次: 一年後上漲 %d 次 平均 %+.0f%%, 買後還再跌最多 平均 %.0f%% 最慘 %.0f%%"%(th*100,len(ev),sum(x>0 for x in fw),100*sum(fw)/len(fw),100*sum(mn)/len(mn),100*min(mn)))
