"""A2e-3 — Adaptation des tests qui codent les ANCIENNES valeurs de ressources ou le délai de 7 200 s (décision de Billel
du 21/11/2026). Chaque remplacement est vérifié (nombre exact d'occurrences) ; fins de ligne conservées. Aucun test de
sécurité (PIN, autorisation, anti-rejeu, STOP, ancres) n'est modifié. Usage : python -IBS -X utf8 adapter_tests.py <copie>"""
import sys
from pathlib import Path
root = Path(sys.argv[1])

EDITS = {
 "test_pilot.py": [
  ('self.m.ram=GIB-1;self.p.apply("confirm",req)\n        self.assertIn("1 024",self.p.reason)',
   'self.m.ram=700*2**20;self.p.apply("confirm",req)   # A2e-3 : plancher 768 Mio avant lancement\n        self.assertIn("768 Mio",self.p.reason)', 1),
  ('for attr,bad,expected in (("missing",True,"indisponibles"),("offset",-3,"périmées"),("cpu",85,"limite"),\n                                  ("busy",90,"limite"),("free",4*GIB,"Espace"),("others",1,"encodeur")):',
   '# A2e-3 : CPU >= 95 % ; activité disque : plus aucun refus ; réserve disque 1 Gio + prévision + pic.\n        for attr,bad,expected in (("missing",True,"indisponible"),("offset",-3,"périmée"),("cpu",95,"CPU 95 %"),\n                                  ("free",GIB,"espace disque"),("others",1,"encodeur")):', 1),
  ('self.running();self.m.ram=GIB-1\n        self.assertEqual(self.command("tick")["status"],"En pause")',
   'self.running();self.m.ram=250*2**20   # A2e-3 : arrêt pendant l\'encodage sous 300 Mio\n        self.assertEqual(self.command("tick")["status"],"En pause")', 1),
 ],
 "test_finalisation.py": [
  ('c.m.ram=fixture.GIB-1', 'c.m.ram=700*2**20   # A2e-3 : plancher 768 Mio', 1),
 ],
 "test_failures.py": [
  ('if len(launches)==1 and self.count()==1 and not waits:self.ram=GIB-1;return self.sample()',
   'if len(launches)==1 and self.count()==1 and not waits:self.ram=700*2**20;return self.sample()   # A2e-3 : < 768 Mio', 1),
  ('handles,folder=spawned(self.root)\n            self.ram=GIB-1',
   'handles,folder=spawned(self.root)\n            self.ram=250*2**20   # A2e-3 : RAM critique pendant l\'encodage (< 300 Mio)', 1),
 ],
 "test_quiz_guards.py": [
  ('self.ram=1024**3-1\n        with self.assertRaises(ResourcePause):self.admit(token)',
   'self.ram=700*1024**2   # A2e-3 : plancher 768 Mio\n        with self.assertRaises(ResourcePause):self.admit(token)', 1),
 ],
 "test_a1_auth.py": [
  ('self.m.ram = 1024 * 2**20 - 1', 'self.m.ram = 700 * 2**20   # A2e-3 : plancher 768 Mio', 2),
 ],
 "test_va009.py": [
  ('H2=7200', 'H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)', 1),
  ('self.ram=GIB-1                                       # RAM', 'self.ram=700*2**20                                   # RAM (A2e-3 : < 768 Mio)', 1),
 ],
 "test_mode_eco.py": [
  ('H2=7200', 'H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)', 1),
  ('c.m.ram=GIB-1                                    # RAM insuffisante : refus même après 2 h\n        self.assertIn("1 024",c.command("start")["reason"])',
   'c.m.ram=700*MIB                                  # RAM insuffisante : refus même après le délai (A2e-3)\n        self.assertIn("768 Mio",c.command("start")["reason"])', 1),
  ('c.m.ram=GIB-1\n        self.assertIn("1 024",c.command("start")["reason"])     # refus à la préparation',
   'c.m.ram=700*MIB\n        self.assertIn("768 Mio",c.command("start")["reason"])   # refus à la préparation (A2e-3)', 1),
  ('c.m.ram=GIB-1;c.p.apply("confirm",req)                  # refus à la confirmation',
   'c.m.ram=700*MIB;c.p.apply("confirm",req)                # refus à la confirmation (A2e-3)', 1),
  ('# Admissions at T, T+2h, T+4h30 in one cycle; STOP + reboot; at T+6h the 6 h cycle rule allows a\n        # new cycle, so only the persisted 2 h lock (last admission T+4h30) can refuse.',
   '# Admissions at T, T+H2, T+6h-100s in one cycle; STOP + reboot; at T+6h the 6 h cycle rule allows a\n        # new cycle, so only the persisted H2 lock (last admission 100 s earlier) can refuse (A2e-3 : H2 = 300 s).', 1),
  ('c.clock.t=t0+16200;c.confirm("start");stamp=self.cadence()', 'c.clock.t=t0+21500;c.confirm("start");stamp=self.cadence()', 1),
  ('c.clock.t=t0+16200+H2', 'c.clock.t=t0+21500+H2', 1),
  ('self.assertEqual(p["min_start_interval_seconds"],7200)', 'self.assertEqual(p["min_start_interval_seconds"],300)   # A2e-3', 1),
  ('min_start_interval_seconds=7199', 'min_start_interval_seconds=299', 1),
  ('c.m.ram=1024*MIB-1\n        self.assertFalse(c.p.snapshot()["can_start"]);self.assertIn("1 024",c.command("start")["reason"])\n        c.m.ram=1024*MIB',
   'c.m.ram=768*MIB-1   # A2e-3 : plancher 768 Mio avant lancement\n        self.assertFalse(c.p.snapshot()["can_start"]);self.assertIn("768 Mio",c.command("start")["reason"])\n        c.m.ram=768*MIB', 1),
  ('c.m.ram=GIB-1;self.assertEqual(c.command("tick")["status"],"En pause");paused=c.clock.t\n        c.m.ram=int(1.25*GIB)-1                            # au-dessus du plancher, sous le seuil de reprise',
   'c.m.ram=250*MIB;self.assertEqual(c.command("tick")["status"],"En pause");paused=c.clock.t   # A2e-3 : < 300 Mio\n        c.m.ram=768*MIB-1                                  # au-dessus du seuil critique, sous le seuil de reprise', 1),
  ('c.m.ram=int(1.25*GIB)\n        c.clock.t+=5;c.command("tick");first=c.clock.t        # premier échantillon stable\n        while c.clock.t-first<55:c.clock.t+=5;c.command("tick")\n        self.assertEqual(self.phase(),"PAUSE")               # 55 s stables : insuffisant\n        c.clock.t+=5;c.command("tick")\n        self.assertEqual(self.phase(),"REPRISE")             # 60 s stables et >120 s depuis la pause',
   'c.m.ram=768*MIB                                    # A2e-3 : reprise dès 768 Mio stables pendant 15 s\n        c.clock.t+=5;c.command("tick");first=c.clock.t        # premier échantillon stable\n        while c.clock.t-first<10:c.clock.t+=5;c.command("tick")\n        self.assertEqual(self.phase(),"PAUSE")               # 10 s stables : insuffisant\n        c.clock.t+=5;c.command("tick")\n        self.assertEqual(self.phase(),"REPRISE")             # 15 s stables et >120 s depuis la pause', 1),
  ('c.m.ram=GIB-1;c.command("tick");paused=c.clock.t', 'c.m.ram=250*MIB;c.command("tick");paused=c.clock.t   # A2e-3 : < 300 Mio pendant l\'encodage', 1),
  ('self.assertEqual(self.phase(),"PAUSE")               # stable depuis >60 s mais <120 s',
   'self.assertEqual(self.phase(),"PAUSE")               # stable depuis >15 s mais <120 s', 1),
 ],
 "test_e1_pause.py": [
  ('H2=7200', 'H2=300   # A2e-3 : délai entre tentatives admises (décision de Billel du 21/11/2026)', 1),
  ('for _ in range(11):c.clock.t+=600;c.command("tick")                 # 1 h 50 : rien ne repart seul',
   'for _ in range(5):c.clock.t+=50;c.command("tick")                  # 250 s (< H2) : rien ne repart seul', 1),
  ('c.clock.t+=H2-6600', 'c.clock.t+=H2-250', 1),
  ('c.m.ram=GIB-1;self.assertEqual(c.command("tick")["status"],"En pause")   # pause ressources',
   'c.m.ram=250*2**20;self.assertEqual(c.command("tick")["status"],"En pause")   # pause ressources (A2e-3 : < 300 Mio)', 1),
  ('c.m.ram=GIB-1;c.command("tick")\n        c.m.ram=2*GIB\n        for _ in range(30)',
   'c.m.ram=250*2**20;c.command("tick")   # A2e-3 : < 300 Mio pendant l\'encodage\n        c.m.ram=2*GIB\n        for _ in range(30)', 1),
 ],
}
for name, edits in EDITS.items():
    path = root / name
    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new, count in edits:
        n = text.count(old)
        if n != count:
            raise SystemExit(f"STOP {name} : {n} occurrence(s) au lieu de {count} pour {old[:60]!r}")
        text = text.replace(old, new)
    if crlf:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
    print(f"{name} : {len(edits)} remplacement(s) appliqués (CRLF={crlf})")
