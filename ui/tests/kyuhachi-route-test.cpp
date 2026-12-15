#include "kyuhachirun.h"
#include <cassert>
int main() {
  kyuhachi::FTap f;
  assert(!f.up() && !f.chord());
  f.down(); f.down(); assert(f.up());
  f.down(); assert(f.chord()); assert(!f.up());
  f.down(); assert(f.up());

  assert(kyuhachi::selected("pc98","","kyuhachi_sa",true));
  assert(kyuhachi::selected("pc98","kyuhachi_sa","np2kai",true));
  assert(!kyuhachi::selected("pc98","kairo98","kyuhachi_sa",true));
  assert(!kyuhachi::selected("pc98","np2kai","kyuhachi_sa",true));
  assert(!kyuhachi::selected("pc98","kyuhachi_sa","",false));
  assert(!kyuhachi::selected("pc98","","",true));
  assert(!kyuhachi::selected("dos","kyuhachi_sa","",true));
  assert(kyuhachi::supported("/data/roms/pc98/테스트 파일.HDI"));
  assert(!kyuhachi::supported("/data/roms/pc98/테스트.zip"));
  assert(!kyuhachi::supported("/data/roms/pc98/other.D88/file"));
}
