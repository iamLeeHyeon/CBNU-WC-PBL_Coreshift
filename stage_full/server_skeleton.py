"""핵심 로직 서버 — 스켈레톤 (명세 §6, B가 채울 전단계).

진단에서 "서버로" 나온 7개(암호키·점수·드롭·강화·천장·쿠폰·보상한도)를
클라에서 떼어 여기로 옮긴다. 핵심 원칙: **클라가 보낸 결과(점수 등)를 믿지 않는다.**
행동 기록만 받아 서버가 다시 계산하고, 불가능한 값은 거절한다.

B 할 일:
  - calc_score 등 7개 함수의 진짜 값을 여기 둔다(클라에서 제거).
  - 2~3개만 실제 FastAPI 엔드포인트로 노출하면 파일럿 완료 기준 충족.
  - app.py(결과 화면)/비용 계산기와 연결.

  pip install fastapi uvicorn
  uvicorn stage_full.server_skeleton:app --reload   # 서버 실행
  python stage_full/server_skeleton.py --check      # fastapi 없이 로직만 점검
"""
import sys

# ---- 비밀 값(서버만 안다). 클라 바이너리에는 없어야 한다. ----
_KEY = bytes.fromhex("4a7f13c85e9021bd6c03e974af32d581")
_PITY = 90
_DAILY_CAP = 1500


def calc_score(kills: int, best_combo: int, deaths: int) -> int:
    """행동 기록으로 서버가 직접 계산. 클라가 보낸 점수는 쓰지 않는다."""
    v = kills * 250 + best_combo * best_combo * 40 - deaths * 60
    return max(0, v)


def validate_run(kills: int, turns: int, deaths: int) -> bool:
    """불가능한 기록 거절: 턴보다 처치가 많을 수 없고, 음수 불가."""
    if min(kills, turns, deaths) < 0:
        return False
    return kills <= turns  # 공격 턴당 최대 1처치


def reward_left(got_today: int) -> int:
    return max(0, _DAILY_CAP - got_today)


def pity_hit(pulls: int) -> bool:
    return pulls >= _PITY


def coupon_ok(digit_sum: int) -> bool:
    return digit_sum == 23


def submit_score(kills: int, best_combo: int, deaths: int, turns: int):
    """클라가 '점수 9999' 같은 값을 보내도 무시하고 서버가 재계산 후 검증."""
    if not validate_run(kills, turns, deaths):
        return {"ok": False, "reason": "불가능한 플레이 기록"}
    return {"ok": True, "score": calc_score(kills, best_combo, deaths)}


def build_app():
    from fastapi import FastAPI
    from pydantic import BaseModel

    app = FastAPI(title="CoreShift 핵심 로직 서버")

    class Run(BaseModel):
        kills: int
        best_combo: int
        deaths: int
        turns: int

    @app.post("/score")
    def score(run: Run):
        return submit_score(run.kills, run.best_combo, run.deaths, run.turns)

    @app.get("/reward")
    def reward(got_today: int):
        return {"left": reward_left(got_today)}

    @app.get("/pity")
    def pity(pulls: int):
        return {"guaranteed": pity_hit(pulls)}

    return app


def check():
    # 정상 기록은 서버 재계산
    r = submit_score(kills=3, best_combo=4, deaths=0, turns=10)
    assert r["ok"] and r["score"] == 3 * 250 + 16 * 40, r
    # 클라가 조작한 '점수'는 애초에 받지 않는다(인자에 없음) — 불가능 기록은 거절
    assert submit_score(kills=99, best_combo=0, deaths=0, turns=5)["ok"] is False
    assert submit_score(kills=-1, best_combo=0, deaths=0, turns=5)["ok"] is False
    assert reward_left(1600) == 0 and reward_left(400) == 1100
    assert pity_hit(90) and not pity_hit(89)
    assert coupon_ok(23) and not coupon_ok(22)
    print("서버 로직 점검 통과 (FastAPI 없이)")


app = None
if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    else:
        import uvicorn
        app = build_app()
        uvicorn.run(app, host="127.0.0.1", port=8000)
