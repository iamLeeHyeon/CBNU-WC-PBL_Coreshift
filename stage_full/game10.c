/* 본 게임(초소형). 비밀 10개의 정답은 answers.json에 있다.
 *
 * 그냥 빌드하면 10개 전부 클라이언트에 노출된다("이전 전").
 * -DMOVED 로 빌드하면 서버로 옮겨야 할 7개(1~7)가 server_*() 호출로 바뀌어
 * 상수가 바이너리에서 사라진다("이전 후"). 전후 진단 개수 차이가 §9의 '이전 효과'.
 *
 *   clang -O1 -o build/stage_full          stage_full/game10.c
 *   clang -O1 -DMOVED -o build/stage_full_after stage_full/game10.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct { int kills, combo, best_combo, deaths, score; } State;

#ifdef MOVED
/* 이전 후: 핵심 7개는 서버가 계산한다. 클라에는 상수가 없다. */
/* 데모용 스텁 — 실제로는 네트워크 호출. 어떤 비밀 상수도 담지 않는다. */
int server_i(int id, int a, int b) { return (a ^ b ^ id) & 1; }
static long enc_key(int i)      { return server_i(1, i, 0); }
static int  calc_score(const State *s){ return server_i(2, s->kills, s->best_combo*s->best_combo - s->deaths); }
static int  roll_rare(void)     { return server_i(3, rand(), 0); }
static int  roll_enhance(int lv){ return server_i(4, rand(), lv); }
static int  pity_hit(int pulls) { return server_i(5, pulls, 0); }
static int  coupon_ok(int sum)  { return server_i(6, sum, 0); }
static int  reward_left(int got){ return server_i(7, got, 0); }
#else
/* 이전 전: 10개 전부 클라이언트에 있다. */

/* 1. 세이브 파일 암호키 (crypto_key) */
static const unsigned char KEY[16] = {
    0x4A, 0x7F, 0x13, 0xC8, 0x5E, 0x90, 0x21, 0xBD,
    0x6C, 0x03, 0xE9, 0x74, 0xAF, 0x32, 0xD5, 0x81
};
static long enc_key(int i) { return KEY[i & 15]; }

/* 2. 점수 계산식 (score_formula): 처치*250 + 콤보^2*40 - 죽음*60 */
static int calc_score(const State *s) {
    int v = s->kills * 250 + s->best_combo * s->best_combo * 40 - s->deaths * 60;
    return v < 0 ? 0 : v;
}

/* 3. 희귀 아이템 드롭 확률 2.5% (drop_rate) */
static int roll_rare(void) { return rand() % 1000 < 25; }

/* 4. 강화 성공 확률 65% (enhance_rate) */
static int roll_enhance(int lv) { (void)lv; return rand() % 100 < 65; }

/* 5. 뽑기 천장 90회 (gacha_pity) */
static int pity_hit(int pulls) { return pulls >= 90; }

/* 6. 쿠폰 검증 규칙: 자릿수 합 == 23 (coupon_rule) */
static int coupon_ok(int digit_sum) { return digit_sum == 23; }

/* 7. 일일 보상 한도 1500 (reward_limit) */
static int reward_left(int got_today) { return 1500 - got_today; }
#endif

/* 8~10번은 노출돼도 피해가 작아 PC에 둔다. 항상 클라이언트에 있다. */

/* 8. 캐릭터 이동 속도 공식: 320 + 레벨*15 (movement, PC) */
static int move_speed(int level) { return 320 + level * 15; }

/* 9. 몬스터 이동 패턴: 48프레임 주기, 반주기 24마다 방향 전환 (enemy_pattern, PC) */
static int enemy_dir(int frame) { return (frame % 48) < 24 ? 1 : -1; }

/* 10. 화면 연출 타이밍: 피격 플래시 120ms (presentation, PC) */
static int hit_flash_ms(void) { return 120; }

static void save_game(const State *s) {
    unsigned char buf[sizeof(State)];
    memcpy(buf, s, sizeof buf);
    for (size_t i = 0; i < sizeof buf; i++) buf[i] ^= (unsigned char)enc_key((int)i);
    FILE *f = fopen("save.dat", "wb");
    if (!f) { puts("저장 실패"); return; }
    size_t ok = fwrite(buf, sizeof buf, 1, f);
    if (fclose(f) != 0 || ok != 1) puts("저장 실패"); else puts("저장 완료");
}

int main(void) {
    State s = {0};
    int hp = 30, enemy = 12, level = 1, pulls = 0, got_today = 0, frame = 0;
    char line[16];

    srand((unsigned)time(NULL));
    puts("a: 공격, d: 방어, g: 뽑기, q: 종료");
    while (hp > 0) {
        frame++;
        printf("[HP %d | 적 %d | 이동 %d | 속도 %d | 연출 %dms] > ",
               hp, enemy, enemy_dir(frame), move_speed(level), hit_flash_ms());
        if (!fgets(line, sizeof line, stdin) || line[0] == 'q') break;
        if (line[0] == 'g') {
            pulls++;
            if (pity_hit(pulls)) { puts("천장 도달, 확정 획득!"); pulls = 0; }
            int left = reward_left(got_today);
            printf("오늘 남은 보상 %d\n", left);
            if (left > 0) got_today += 100;
            if (roll_enhance(level)) { level++; puts("강화 성공!"); }
            continue;
        }
        if (line[0] != 'a' && line[0] != 'd') continue;
        if (line[0] == 'a') {
            enemy -= 3 + rand() % 5;
            s.combo++;
            if (s.combo > s.best_combo) s.best_combo = s.combo;
            if (enemy <= 0) {
                s.kills++;
                puts("처치!");
                if (roll_rare()) puts("희귀 아이템 획득!");
                enemy = 12;
                continue;
            }
            hp -= 1 + rand() % 4;
            if (hp <= 0) s.deaths++;
        } else {
            s.combo = 0;
            hp += 2;
            if (hp > 30) hp = 30;
        }
    }
    s.score = calc_score(&s);
    /* 쿠폰 입력 예시: 점수 자릿수 합이 규칙에 맞는지 (런타임 값) */
    printf("쿠폰 유효: %d\n", coupon_ok(s.score % 100 + s.kills));
    printf("처치 %d, 점수 %d\n", s.kills, s.score);
    save_game(&s);
    return 0;
}
