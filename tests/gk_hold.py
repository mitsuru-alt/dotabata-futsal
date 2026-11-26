"""The ball in a goalkeeper's hands must never be taken away by an opponent.

Runs the built web version (www/index.html) in headless Chromium, puts a keeper in possession
with his hands, then hits him with every way of winning a ball: tackle, slide, shoulder charge,
the defense special, and a brawl. Usage: python3 tests/gk_hold.py
"""
import pathlib, sys
from playwright.sync_api import sync_playwright

URL = (pathlib.Path(__file__).resolve().parent.parent / 'www' / 'index.html').as_uri()

SETUP = """
() => {
  const D = window.__dotabata;
  window.__T = D.T; Object.defineProperty(window,'S',{get:()=>D.S,configurable:true});
  D.startMatch(); D.beginPlay();
  for (let i = 0; i < 200; i++) D.step(1/60);
  const gk = S.players.find(p => p.role === 'GK' && p.team === S.teams[0]);   // keeper of the human's team
  const foes = S.players.filter(p => p.team !== gk.team && p.role !== 'GK');
  window.__t = {gk, foes};
  return true;
}
"""

# each scenario: put the keeper in the box with the ball in his hands and a foe on top of him
GIVE = """
(kind) => {
  const {gk, foes} = window.__t;
  S.state = 'play'; S.brawl = null; S.brawlCd = 0; S.delay = null;
  for (const p of S.players) { __T.resetP(p); p.inBrawl = false; p.x = __T.toX(p.team, 12); p.y = 3 + (S.players.indexOf(p) % 9) * 1.5; }
  gk.x = __T.toX(gk.team, 2.5); gk.y = 10; gk.face = gk.team.dir > 0 ? 0 : Math.PI;
  S.ball.lastTouch = foes[0].team; S.ball.lastKicker = foes[0];
  __T.take(gk, true);
  const f = foes[0];
  f.x = gk.x + gk.team.dir * 0.7; f.y = gk.y; f.face = Math.atan2(gk.y - f.y, gk.x - f.x);
  f.stats.def = 9; f.stats.spd = 9;
  return {hands: gk.hands, owner: S.ball.owner === gk};
}
"""

def holds():
    return "() => ({owner: S.ball.owner === window.__t.gk, hands: window.__t.gk.hands, brawl: !!S.brawl, ball:[S.ball.x, S.ball.y, S.ball.z]})"

def run(pg, name, act, ticks=45):
    pg.evaluate(GIVE, name)
    lost = 0
    for _ in range(40):                                   # 40 tries each, randomness included
        pg.evaluate(GIVE, name)
        pg.evaluate(act)
        for _ in range(ticks): pg.evaluate("() => window.__dotabata.step(1/60)")
        r = pg.evaluate(holds())
        if not (r['owner'] and r['hands']): lost += 1
    return lost

ACTS = {
  'tackle':  "() => { const {foes}=window.__t; for (let i=0;i<6;i++){ foes[0].tackleCd=0; foes[0].stun=0; __T.doTackle(foes[0]); } }",
  'slide':   "() => { const f=window.__t.foes[0]; f.slideHit=false; f.stamina=100; __T.doSlide(f); }",
  'charge':  "() => { const {gk,foes}=window.__t; const f=foes[0]; f.dashing=true; f.vx=-gk.team.dir*-9; f.vy=0; f.x=gk.x+gk.team.dir*1.4; f.vx=-gk.team.dir*9; }",
  'special': "() => { const f=window.__t.foes[0]; f.spT=5; f.spType='defense'; f.wallCd=0; }",
  'brawl':   "() => { const {gk,foes}=window.__t; __T.startBrawl(gk.x+gk.team.dir*2, gk.y); }",
  'brawl_try':"() => { const {gk,foes}=window.__t; for (const p of S.players) if (p.role!=='GK'){ p.x=gk.x+gk.team.dir*3; p.y=gk.y+(Math.random()-0.5)*2; } __T.tryBrawl(gk.x+gk.team.dir*1,gk.y,1); }",
}

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 844, 'height': 390})
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL); pg.wait_for_timeout(600)
    pg.evaluate(SETUP)
    bad = 0
    for name, act in ACTS.items():
        lost = run(pg, name, act)
        print(f'{name:10s} lost the ball {lost}/40 times')
        bad += lost
    # whole matches: count every time a keeper's held ball changes hands without him kicking/throwing it
    NATURAL = '''
    (n) => {
      const D = window.__dotabata; let stolen = 0, holds = 0, brawls = 0;
      for (let m = 0; m < n; m++) {
        D.startMatch(); D.beginPlay();
        const prev = new Map();
        for (let i = 0; i < 60 * 190 && !D.S.done; i++) {
          D.step(1/60);
          const S = D.S;
          if (S.brawl) brawls += !prev.get('b');
          prev.set('b', !!S.brawl);
          for (const gk of S.players) if (gk.role === 'GK') {
            const was = prev.get(gk), has = S.ball.owner === gk && gk.hands;
            if (has && !was) holds++;
            if (was && !has) {
              // legit exits: he kicked/threw it (hands cleared by kickBall and ball is loose and moving)
              const kicked = !S.ball.owner && !gk.hands;
              if (!kicked) stolen++;
            }
            prev.set(gk, has);
          }
        }
      }
      return {stolen, holds, brawls};
    }
    '''
    r = pg.evaluate(NATURAL, 6)
    print('natural play, 6 matches:', r)
    bad += r['stolen']
    print('errors:', errs)
    b.close()
    sys.exit(1 if bad or errs else 0)
