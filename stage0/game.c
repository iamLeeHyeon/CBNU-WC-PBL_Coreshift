/* 0단계 시험용 초소형 게임. 비밀 3개의 정답은 answers.json에 있다. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct { int kills, combo, best_combo, turns, rare, score; } State;

/* 비밀 1: 세이브 파일 암호키 */
static const unsigned char KEY[16] = {
    0x9C, 0x31, 0xE7, 0x5A, 0x08, 0xD2, 0x6F, 0xB4,
    0x43, 0xFA, 0x1D, 0x86, 0xC9, 0x70, 0x2B, 0xAE
};

static void crypt_state(unsigned char *p, size_t n) {
    for (size_t i = 0; i < n; i++) p[i] ^= KEY[i % sizeof KEY];
}

/* 비밀 2: 점수 계산식 */
static int calc_score(const State *s) {
    int v = s->kills * 137 + s->best_combo * s->best_combo * 29 - s->turns * 11;
    return v < 0 ? 0 : v;
}

/* 비밀 3: 희귀 아이템 확률 3.7% */
static int roll_rare(void) {
    return rand() % 1000 < 37;
}

static void save_game(const State *s) {
    State copy = *s;
    crypt_state((unsigned char *)&copy, sizeof copy);
    FILE *f = fopen("save.dat", "wb");
    if (!f) { puts("저장 실패"); return; }
    size_t ok = fwrite(&copy, sizeof copy, 1, f);
    if (fclose(f) != 0 || ok != 1) puts("저장 실패");
    else puts("저장 완료");
}

static void show_best(void) {
    State s;
    FILE *f = fopen("save.dat", "rb");
    if (!f) return;
    if (fread(&s, sizeof s, 1, f) == 1) {
        crypt_state((unsigned char *)&s, sizeof s);
        printf("지난 점수: %d\n", s.score);
    }
    fclose(f);
}

int main(void) {
    State s = {0};
    int hp = 30, enemy = 12;
    char line[16];

    srand((unsigned)time(NULL));
    show_best();
    puts("a: 공격, d: 방어, q: 종료");
    while (hp > 0) {
        printf("[HP %d | 적 %d] > ", hp, enemy);
        if (!fgets(line, sizeof line, stdin) || line[0] == 'q') break;
        if (line[0] != 'a' && line[0] != 'd') continue;
        s.turns++;
        if (line[0] == 'a') {
            enemy -= 3 + rand() % 5;
            s.combo++;
            if (s.combo > s.best_combo) s.best_combo = s.combo;
            if (enemy <= 0) {
                s.kills++;
                puts("처치!");
                if (roll_rare()) { s.rare++; puts("희귀 아이템 획득!"); }
                enemy = 12;
                continue;
            }
            hp -= 1 + rand() % 4;
        } else {
            s.combo = 0;
            hp += 2;
            if (hp > 30) hp = 30;
        }
    }
    s.score = calc_score(&s);
    printf("\n처치 %d, 희귀 %d, 점수 %d\n", s.kills, s.rare, s.score);
    save_game(&s);
    return 0;
}
