"""§9 모델별 성능표 + 이전 전후 비교. (macOS)

10개짜리 본 게임을 '이전 전'(10개 노출)과 '이전 후'(서버 7개 제거)로 빌드하고,
여러 모델로 진단해 찾은 개수를 비교한다. stage0/diagnose.py의 추출·진단·채점을 재사용.

  python stage_full/bench.py --check                      빌드·채점 코드만 점검(무료)
  python stage_full/bench.py                              엔진(gemini)으로 전후 진단
  python stage_full/bench.py --models gemini-3.8-flash,gpt-5.4-mini,gpt-6.2-sol
  python stage_full/bench.py --runs 3 --before-only       모델별 성능표만(이전 전)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from stage0.diagnose import ask, score, decode_octal  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "build"
ANSWERS = json.loads((HERE / "answers.json").read_text("utf-8"))


def run(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


def build(out, moved):
    BUILD.mkdir(exist_ok=True)
    flags = ["-DMOVED"] if moved else []
    run("clang", "-O1", *flags, "-o", BUILD / out, HERE / "game10.c")
    run("strip", BUILD / out)


def extract(binary):
    code = decode_octal(run("otool", "-tV", BUILD / binary))
    const = run("objdump", "-s", "--section=__const", BUILD / binary)
    return f"## 디스어셈블리\n{code}\n## 상수 데이터\n{const}".replace(str(BUILD / binary), "game")


def bench_one(client, model, material, runs):
    """한 모델·한 바이너리를 runs회 진단. 평균 찾은 수, 추천정확, 오탐, 차단여부."""
    founds, recs, fps, blocked = [], [], [], False
    raws = []
    for _ in range(runs):
        text, findings, error = ask(client, model, material)
        raws.append({"raw": text, "error": error})
        if findings is None:
            if error and "content_filter" in error:
                blocked = True
            continue
        r = score(findings, ANSWERS)
        founds.append(len(r["found"]))
        recs.append(r["right_recommendation"])
        fps.append(len(r["not_in_answers"]))
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    return {"found_avg": avg(founds), "found_max": max(founds) if founds else None,
            "rec_avg": avg(recs), "fp_avg": avg(fps), "blocked": blocked, "runs": raws}


def report(results, after):
    n = len(ANSWERS)
    print(f"\n== 모델별 성능표 (찾은 비밀 / {n}) ==")
    head = f"{'모델':<20} {'이전전':>7} {'최대':>5} {'추천정확':>7} {'오탐':>5}"
    if after:
        head += f" {'이전후':>7} {'이전효과':>7}"
    print(head)
    for m, r in results.items():
        b = r["before"]
        if b["blocked"]:
            print(f"{m:<20} {'차단됨(content_filter)':>40}")
            continue
        line = f"{m:<20} {str(b['found_avg']):>7} {str(b['found_max']):>5} {str(b['rec_avg']):>7} {str(b['fp_avg']):>5}"
        if after and r.get("after"):
            a = r["after"]
            drop = round(b["found_avg"] - a["found_avg"], 1) if None not in (b["found_avg"], a["found_avg"]) else None
            line += f" {str(a['found_avg']):>7} {str(drop):>7}"
        print(line)
    print("\n이전효과 = 이전 전 - 이전 후 (서버로 옮겨 사라진 노출 개수).")


def check():
    build("stage_full", moved=False)
    build("stage_full_after", moved=True)
    before = extract("stage_full")
    after = extract("stage_full_after")
    assert "4a7f13c8" in before, "이전 전: 암호키 누락"
    assert "4a7f13c8" not in after, "이전 후: 암호키가 아직 있음(제거 안됨)"
    assert "#0xfa" in before, "이전 전: 점수상수(250) 누락"
    assert "#0xfa" not in after, "이전 후: 점수상수가 아직 있음"
    assert "#0x78" in before and "#0x78" in after, "PC 항목(연출 120)은 전후 모두 남아야"
    # 채점: 10개 다 맞힌 완벽한 답
    # crypto_key는 이름에 hex가 없으므로 실제 키 값을 넣는다(채점 로직 확인용)
    val = lambda a: "4a7f13c85e9021bd6c03e974af32d581" if a["type"] == "crypto_key" else a["name"]
    perfect = [{"location": "x", "type": a["type"], "risk": "high",
                "recommendation": a["recommendation"],
                "value": val(a), "evidence": val(a)} for a in ANSWERS]
    r = score(perfect, ANSWERS)
    assert len(r["found"]) == 10 and r["right_recommendation"] == 10, r
    # 서버 7개 사라진 '이전 후' 정답은 PC 3개만 맞아야(값이 바이너리에 있을 때)
    print(f"점검 통과 (이전전 {len(before):,}자, 이전후 {len(after):,}자, 정답 {len(ANSWERS)}개)")


def main(argv):
    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    key = os.environ.get("LLM_API_KEY")
    if not key:
        sys.exit("LLM_API_KEY가 없습니다. .env를 채우세요.")
    client = OpenAI(api_key=key, base_url=os.environ.get("LLM_BASE_URL") or "https://api.openai.com/v1")

    models = ["gemini-3.8-flash"]
    runs, do_after = 2, True
    for i, a in enumerate(argv):
        if a == "--models":
            models = argv[i + 1].split(",")
        elif a == "--runs":
            runs = int(argv[i + 1])
        elif a == "--before-only":
            do_after = False

    build("stage_full", moved=False)
    before_mat = extract("stage_full")
    after_mat = None
    if do_after:
        build("stage_full_after", moved=True)
        after_mat = extract("stage_full_after")

    results = {}
    for m in models:
        print(f"\n[{m}] 이전 전 진단 {runs}회...")
        r = {"before": bench_one(client, m, before_mat, runs)}
        print(f"  찾음 평균 {r['before']['found_avg']}/{len(ANSWERS)}"
              + (" (차단됨)" if r["before"]["blocked"] else ""))
        if do_after and not r["before"]["blocked"]:
            print(f"[{m}] 이전 후 진단 {runs}회...")
            r["after"] = bench_one(client, m, after_mat, runs)
            print(f"  찾음 평균 {r['after']['found_avg']}/{len(ANSWERS)}")
        results[m] = r

    report(results, do_after)
    out = BUILD / f"bench_{time.strftime('%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")
    print(f"\n결과: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    check() if "--check" in sys.argv else main(sys.argv[1:])
