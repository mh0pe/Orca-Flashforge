"""Strict reader for actual native observations, without computing expected results."""
from __future__ import annotations
import re

LAYOUT_STAGES = ["empty", "two_rows", "cleared", "readded_one", "readded_two"]


def parse_observations(text):
    rows=[]; press=[]; colors=[]; layouts=[]
    for line in text.splitlines():
        if not line.startswith("MODEL_"): continue
        if match := re.fullmatch(r"MODEL_PRESS old=([01]) next=([01]) hit=([01]) pressed=([01]) emitted=([0-9]+)",line):
            old,nxt,hit,pressed,emitted=map(int,match.groups())
            row={"kind":"press","old":bool(old),"next":bool(nxt),"hit":bool(hit),"pressed":bool(pressed),"emitted":emitted}
            press.append(row)
        elif match := re.fullmatch(r"MODEL_COLOR pressed=([01]) hover=([01]) selected=([01]) background=([0-9]+) foreground=([0-9]+)",line):
            pressed,hover,selected,bg,fg=map(int,match.groups())
            if bg>0xffffff or fg>0xffffff: raise ValueError("Actual native RGB value is out of range")
            row={"kind":"color","pressed":bool(pressed),"hover":bool(hover),"selected":bool(selected),"background":bg,"foreground":fg}
            colors.append(row)
        elif match := re.fullmatch(r"MODEL_LAYOUT stage=([a-z_]+) widths=(-|[1-9][0-9]*(?:,[1-9][0-9]*)*) row_height=([1-9][0-9]*) width=([1-9][0-9]*) height=([1-9][0-9]*)",line):
            stage,widths,height,width,result_height=match.groups()
            values=[] if widths=="-" else list(map(int,widths.split(',')))
            if len(values)>2 or any(value>4096 for value in values) or int(height)>256:
                raise ValueError("Actual native layout inputs exceed the selected bounded profile")
            row={"kind":"layout","stage":stage,"widths":values,"row_height":int(height),"width":int(width),"height":int(result_height)}
            layouts.append(row)
        else:
            raise ValueError("Malformed or unknown native observation line")
        rows.append(row)
    bools=[False,True]
    if [(r["old"],r["next"],r["hit"]) for r in press] != [(a,b,c) for a in bools for b in bools for c in bools]:
        raise ValueError("Native press-input census or order differs")
    if [(r["pressed"],r["hover"],r["selected"]) for r in colors] != [(a,b,c) for a in bools for b in bools for c in bools]:
        raise ValueError("Native color-input census or order differs")
    if [r["stage"] for r in layouts]!=LAYOUT_STAGES or [r["kind"] for r in rows]!=["press"]*8+["color"]*8+["layout"]*5:
        raise ValueError("Native correspondence observation census or order differs")
    if len(layouts[1]["widths"])!=2: raise ValueError("Missing actual maximum-width input pair")
    wide,narrow=layouts[1]["widths"]; height=layouts[1]["row_height"]
    if wide<=narrow or [r["widths"] for r in layouts]!=[[],[wide,narrow],[],[narrow],[narrow,wide]]:
        raise ValueError("Native layout input sequence differs")
    if any(r["row_height"]!=height for r in layouts): raise ValueError("Native DIP row height changed")
    return {"schema_version":1,"suite":"device_filter","rows":rows,
        "oracle_arguments":{"row_height":height,"narrow_width":narrow,"wide_width":wide},
        "values_are_native_observations":True,"expected_results_computed_by_reader":False,
        "formal_verification_complete":False,"universal_cpp_refinement_proved":False,"coverage_credit":False}
