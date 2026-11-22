"""Corrections après l'essai 1 de test_tableau_de_bord (remplacements exacts, comptés)."""
from pathlib import Path
import os
os.chdir(Path(__file__).resolve().parents[2])
def rep(f, a, b, n=1):
    p = Path(f); t = p.read_text(encoding="utf-8")
    assert t.count(a) == n, (f, a[:60], t.count(a)); p.write_text(t.replace(a, b), encoding="utf-8")
T = "test_tableau_de_bord.py"; D = "tableau_de_bord.py"
rep(T, "        self.e.render_h264 = self.fake_render\n    def fake_render",
       "        self.e.render_h264 = self.fake_render\n        self.test_mp4s = []\n"
       "    def tearDown(self):\n        for mp4 in self.test_mp4s: mp4.unlink(missing_ok=True)      # fichiers de TEST retirés avant le contrôle MP4\n"
       "        super().tearDown()\n    def fake_render")
rep(T, "        self.addCleanup(lambda: mp4.unlink(missing_ok=True))\n", "        self.test_mp4s.append(mp4)\n", 2)
rep(T, 'd.pin_entry.insert(0, TEST_PIN); d.pin_entry.event_generate("<Return>"); self.tk_root.update()',
       'd.pin_entry.insert(0, TEST_PIN); d.pin_ok.invoke(); self.tk_root.update()')
rep(D, '        ttk.Button(row, text="Valider", command=lambda: finish(True)).pack(side="left", padx=4)',
       '        self.pin_ok = ttk.Button(row, text="Valider", command=lambda: finish(True)); self.pin_ok.pack(side="left", padx=4)')
rep(D, "on_done=lambda code: self.root.after(0, self.refresh_tables)):",
       "on_done=lambda code: self._refresh_needed.set()):          # jamais d'appel Tk depuis le fil de travail")
rep(D, "        self._shown = 0\n", "        self._shown = 0\n        self._refresh_needed = threading.Event()\n")
rep(D, "        self.b_start.configure(state=\"disabled\" if self.centre.busy else \"normal\")\n        self.root.after(200, self._tick)",
       "        if self._refresh_needed.is_set():\n            self._refresh_needed.clear(); self.refresh_tables()\n"
       "        self.b_start.configure(state=\"disabled\" if self.centre.busy else \"normal\")\n        self.root.after(200, self._tick)")
rep(D, "    def refresh_tables(self):\n        self.t_lib.delete(*self.t_lib.get_children())",
       "    def refresh_tables(self):\n        keep = self.selected()\n        self.t_lib.delete(*self.t_lib.get_children())")
rep(D, "v[\"statut\"], v.get(\"date\", \"\")))\n",
       "v[\"statut\"], v.get(\"date\", \"\")))\n"
       "        if keep and self.t_lib.exists(keep): self.t_lib.selection_set(keep)\n")
print("ok")
