"""CoreShift 결과 화면 (명세 §8).

저장된 진단 결과(build/*.json)를 불러와 server/pc 표로 보여주고, 세 방식의 비용을
비교한다. 발표장에서 인터넷·API가 안 될 때를 대비해 '저장된 결과 불러오기'가 기본이다.
(비용식은 명세 §7의 초안. 정확한 계산은 B의 cost 모듈로 대체 예정.)

  python app.py            화면 실행 (http://127.0.0.1:7860)
  python app.py --check    gradio 없이 로직만 점검
"""
import glob
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
RANK = {"high": 0, "medium": 1, "low": 2}
# 결과 파일마다 위치 키가 다르다: stage1=location, stage2=module, stage3=function
LOC_KEYS = ("function", "module", "location")


def result_files():
    return sorted(glob.glob(str(BUILD / "*.json")), key=os.path.getmtime, reverse=True)


def loc(f):
    for k in LOC_KEYS:
        if f.get(k):
            return f[k]
    return "?"


def load_findings(path):
    """결과 JSON → (server행들, pc행들, 요약문). 각 행은 [위험도, 위치, 종류, 이유/값]."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("error"):
        return [], [], f"진단 실패: {d['error']}"
    findings = d.get("findings") or []
    rows = {"server": [], "pc": []}
    for f in findings:
        rec = f.get("recommendation")
        if rec not in rows:
            continue
        detail = f.get("reason", "")
        if f.get("value"):
            detail = f"{f['value']} — {detail}"
        rows[rec].append([f.get("risk", ""), loc(f), f.get("type", ""), detail])
    for r in rows.values():
        r.sort(key=lambda x: RANK.get(x[0], 9))
    model = d.get("model", "?")
    summary = (f"모델 {model} · 서버로 {len(rows['server'])}건 · "
               f"클라 OK {len(rows['pc'])}건")
    return rows["server"], rows["pc"], summary


def cost_compare(monthly_revenue, loss_rate_pct, req_per_month, cost_per_req,
                 server_fixed, residual_pct, cloud_hours, gpu_per_hour):
    """명세 §7 초안식. 세 방식의 월 비용(원)."""
    loss = loss_rate_pct / 100
    residual = residual_pct / 100
    as_is = monthly_revenue * loss
    core_server = req_per_month * cost_per_req + server_fixed + monthly_revenue * loss * residual
    full_cloud = cloud_hours * gpu_per_hour + monthly_revenue * loss * residual
    return [
        ["① 그대로 두기", f"{as_is:,.0f}", "서버비 0, 노출 위험 그대로"],
        ["② 핵심만 서버", f"{core_server:,.0f}", "일부 로직만 클라우드 + 남은 피해"],
        ["③ 전체 클라우드", f"{full_cloud:,.0f}", "전부 스트리밍 + 남은 피해"],
    ]


def build_ui():
    import gradio as gr
    files = result_files()
    with gr.Blocks(title="CoreShift") as demo:
        gr.Markdown("# CoreShift — 진단 결과\n출시 전 게임에서 서버로 옮길 핵심 로직과 비용을 본다.")

        with gr.Tab("진단 결과"):
            pick = gr.Dropdown(files, label="저장된 결과", value=files[0] if files else None)
            summary = gr.Markdown()
            gr.Markdown("### 서버가 계산/검증해야 함")
            server_tbl = gr.Dataframe(headers=["위험도", "위치", "종류", "이유/값"],
                                      interactive=False, wrap=True)
            gr.Markdown("### 클라이언트에 둬도 됨")
            pc_tbl = gr.Dataframe(headers=["위험도", "위치", "종류", "이유/값"],
                                  interactive=False, wrap=True)

            def show(path):
                if not path:
                    return "결과 파일이 없습니다.", [], []
                s, p, msg = load_findings(path)
                return msg, s, p

            pick.change(show, pick, [summary, server_tbl, pc_tbl])
            demo.load(show, pick, [summary, server_tbl, pc_tbl])

        with gr.Tab("비용 비교"):
            gr.Markdown("명세 §7 초안식. 손실률·남은 피해 비율은 가정값. (정확한 계산은 추후 B 모듈로)")
            with gr.Row():
                rev = gr.Number(label="월 매출(원)", value=10_000_000)
                loss = gr.Number(label="손실률(%)", value=5)
                resid = gr.Number(label="남는 피해 비율(%)", value=30)
            with gr.Row():
                reqs = gr.Number(label="월 요청 수", value=5_000_000)
                cpr = gr.Number(label="요청당 비용(원)", value=0.2)
                fixed = gr.Number(label="서버 고정비(원)", value=300_000)
            with gr.Row():
                hours = gr.Number(label="월 총 플레이시간", value=50_000)
                gpu = gr.Number(label="시간당 GPU 요금(원)", value=500)
            cost_tbl = gr.Dataframe(headers=["방식", "월 비용(원)", "설명"], interactive=False, wrap=True)
            gr.Button("계산").click(cost_compare, [rev, loss, reqs, cpr, fixed, resid, hours, gpu], cost_tbl)
    return demo


def check():
    # 세 stage의 위치 키를 뷰어가 모두 읽는지
    assert loc({"function": "entry"}) == "entry"
    assert loc({"module": "combat::hit"}) == "combat::hit"
    assert loc({"location": "cfg.toml x"}) == "cfg.toml x"
    files = result_files()
    assert files, "build/*.json 결과가 없음"
    s, p, msg = load_findings(files[0])
    assert isinstance(s, list) and isinstance(p, list) and "서버로" in msg, msg
    rows = cost_compare(10_000_000, 5, 5_000_000, 0.2, 300_000, 30, 50_000, 500)
    # ② 핵심만 = 5e6*0.2 + 3e5 + 1e7*0.05*0.3 = 1,000,000 + 300,000 + 150,000
    assert rows[1][1] == f"{1_450_000:,.0f}", rows[1][1]
    print(f"점검 통과 (결과 파일 {len(files)}개, 첫 파일: {msg})")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        build_ui().launch()
