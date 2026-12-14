"""Local full outer alignment with explicit column selection and no implicit conflict resolution."""
from collections import Counter
from dataclasses import replace
from pathlib import Path

from ..assistant.catalog import Output
from ..assistant.exchange import TABLE,table,workbook
from ..assistant.outputs import inputs,publish
from ..file_insights import MIB


def align(ctx):
    if len(ctx.inputs)!=2 or len({Path(p).resolve() for p in ctx.inputs})!=2:
        raise ValueError("按左右顺序选择两份不同的表格。")
    if not isinstance(ctx.text,(tuple,list)) or len(ctx.text)!=2 or not all(
            isinstance(k,str) and k.strip() for k in ctx.text):
        raise ValueError("请填写左右两表的键列名。")
    budget = 32*MIB
    sides = []
    problems = []
    for side,path,key in zip(("左","右"),ctx.inputs,ctx.text):
        ctx.check()
        (name,data), = inputs(replace(ctx,inputs=(path,)),TABLE,limit=budget).items()
        budget -= len(data)
        header,*rows = table(name,data)
        key = key.strip()
        if key not in header:
            problems.append(f"{side}表缺少列 {key}，当前表头为 "+"、".join(header)[:600])
            continue
        pos = header.index(key)
        counts = Counter(row[pos] for row in rows)
        duplicates = [k for k,n in counts.items() if n>1 and k]
        if duplicates or "" in counts:
            problems.append(f"{side}表有 {counts['']} 行空键、{len(duplicates)} 个重复键。"+
                            "、".join(duplicates[:10])[:500])
            continue
        sides.append((header,{r[pos]:r for r in rows},key))
    if problems:
        return Output("键列缺失、重复或为空，请在本机核对。","\n".join(problems),status="missing")
    (left,a,lk),(right,b,rk) = sides
    shared = [(col,left.index(col),right.index(col)) for col in left if col in right and col not in (lk,rk)]
    keys = sorted(a.keys()|b.keys())
    width = 3+len(left)+len(right)
    if width>100 or len(keys)>4999 or width*(len(keys)+1)>200000:
        raise ValueError("对齐结果超过 100 列、4999 行数据或 20 万个单元格，请分批处理。")
    rows = [("键值","来源","不同字段",*("左."+k for k in left),*("右."+k for k in right))]
    counts = Counter()
    for key in keys:
        ctx.check()
        origin = "仅右" if key not in a else "仅左" if key not in b else "两表"
        differences = [col for col,i,j in shared if a[key][i]!=b[key][j]] if origin=="两表" else []
        counts[origin]+=1
        counts["不同"]+=bool(differences)
        rows.append((key,origin,"、".join(differences),*a.get(key,("",)*len(left)),*b.get(key,("",)*len(right))))
    data = workbook(rows)
    if table("对齐.xlsx",data)!=rows:
        raise ValueError("对齐结果复读不一致，未发布。")
    output = publish(ctx,{"对齐.xlsx":data},"按键对齐")
    if output.status=="ok":
        output.metrics.update(rows=len(keys),matched=counts["两表"],left_only=counts["仅左"],
                              right_only=counts["仅右"],conflicts=counts["不同"])
        output.fact += (f" 两表匹配 {counts['两表']} 行，仅左 {counts['仅左']} 行，仅右 {counts['仅右']} 行，"
                        f"同名字段有差异 {counts['不同']} 行。保留两侧值，请核对。")
    return output
