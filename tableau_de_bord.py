"""VIRALAGENT ECO — CENTRE DE CONTRÔLE (tableau de bord Windows, Tkinter, bibliothèque standard uniquement).

Lancement : double-clic sur ViralAgent.pyw (Billel seul, IA fermées, Pilotage-A1 fermé).
- Le tableau de bord est le SEUL propriétaire du journal essais\\console-locale (verrou OS) : refus clair si Pilotage-A1
  ou une autre console l'utilise déjà.
- Le moteur tourne dans un fil de travail : l'interface ne se bloque jamais.
- ▶ DÉMARRER réutilise render_once.run() (aucune deuxième logique de rendu) : contrôles, PIN de réarmement, cycle,
  ressources, PIN d'autorisation, UNE vidéo. real_render_enabled est mis à true SEULEMENT après la vérification réussie
  du PIN de réarmement, puis remis à false dans TOUS les cas (fin, erreur, ARRÊTER, fermeture de la fenêtre).
- ■ ARRÊTER : engine.stop() immédiat, toujours actif.
- Le PIN est saisi masqué (show="*"), jamais affiché ni journalisé, effacé après usage (limite : Python ne garantit pas
  l'effacement en mémoire).
- Aucune publication, aucun réseau. La bibliothèque (bibliotheque.json, dans la copie) ne touche JAMAIS au journal de
  sécurité ; SUPPRIMER envoie une vidéo de la bibliothèque à la CORBEILLE de Windows (jamais de suppression définitive,
  jamais les preuves).
"""
import ctypes
import json
import os
from pathlib import Path
import queue
import re
import secrets
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ESSAI = "console-locale"
LIBRARY = HERE / "bibliotheque.json"
PROTECTED_FOLDERS = ("d894548ba66a43dba76027caabf70fdf",)       # dossier de preuve du 21/11 : jamais supprimé
STATUS_EVERY = 2.0

class Cancelled(Exception):
    """Saisie interrompue par ARRÊTER ou la fermeture de la fenêtre."""

class Borrowed:
    """Le moteur du tableau de bord prêté à render_once.run() : il reste ouvert à la fin du rendu."""
    def __init__(self, engine):
        self._engine = engine
    def close(self):
        pass
    def __getattr__(self, name):
        return getattr(self._engine, name)

# --- Corbeille de Windows (SHFileOperationW + FOF_ALLOWUNDO) -----------------------------------------------------
class _ShFileOp(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p),
                ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]
FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
RECYCLE_FLAGS = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI

def recycle_to_bin(path):
    """Envoie UN fichier à la corbeille (annulable). Jamais de suppression définitive."""
    op = _ShFileOp(None, FO_DELETE, str(path) + "\0", None, RECYCLE_FLAGS, 0, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.fAnyOperationsAborted:
        raise OSError("corbeille : opération refusée")

# --- Logique du centre de contrôle (sans interface, testable) ------------------------------------------------------
class Centre:
    def __init__(self, engine, meter, *, library=LIBRARY, run_render=None, recycle=recycle_to_bin, opener=None,
                 clock=time.monotonic):
        import render_once
        self.engine, self.meter, self.library_path = engine, meter, Path(library)
        self.run_render = run_render or render_once.run
        self.recycle, self.opener, self.clock = recycle, opener or os.startfile, clock
        self.messages = []                         # (niveau, texte, heure) — jamais de secret
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.worker = None
        self.started_at = None
        self.last_output = []

    # messages : Information / Avertissement / Erreur
    def say(self, level, text):
        with self.lock:
            self.messages.append((level, text, time.strftime("%H:%M:%S")))
            del self.messages[:-200]

    @property
    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    # contrôles préalables, sans PIN et sans l'indicateur (il n'est activé qu'après le PIN de réarmement)
    def precheck(self):
        import anchors, hashlib, quiz_guards as quiz, real_auth
        problems = []
        with self.engine.gate.connection() as db:
            status = anchors.status(self.engine, db)
            store = real_auth.pin_store_status(self.engine, db)
        if status is not None:
            problems.append(f"ancres non conformes ({status})")
        if store is not None:
            problems.append(f"fichier du PIN non conforme ({store})")
        try:
            if hashlib.sha256(quiz.MANIFEST.read_bytes()).hexdigest() != quiz.MANIFEST_SHA:
                problems.append("MANIFESTE.json différent du manifeste approuvé")
            with quiz.pin_poses(self.engine.root / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA):
                pass
        except Exception as error:
            problems.append(f"images approuvées incomplètes ou modifiées ({type(error).__name__})")
        return problems

    def set_flag(self, value):
        """true UNIQUEMENT après la vérification réussie du PIN de réarmement ; false dans tous les autres cas."""
        import real_auth, recovery
        if value is not True:
            recovery._flags_false(self.engine)
            return
        conf = json.loads(self.engine.settings.read_text(encoding="utf-8"))
        conf["real_render_enabled"] = True
        tmp = self.engine.settings.with_name(self.engine.settings.name + "." + secrets.token_hex(4) + ".tmp")
        tmp.write_text(json.dumps(conf, indent=2), encoding="utf-8")
        os.replace(tmp, self.engine.settings)
        real_auth.watch_settings(self.engine)      # changement journalisé

    def start(self, ask_pin, on_done=lambda code: None):
        """▶ DÉMARRER : lance le parcours dans un fil de travail. ask_pin(libellé) -> PIN (ou Cancelled)."""
        if self.busy:
            self.say("Avertissement", "Un rendu est déjà en cours.")
            return False
        self.cancel.clear()
        self.worker = threading.Thread(target=self._run, args=(ask_pin, on_done), daemon=True)
        self.worker.start()
        return True

    def _run(self, ask_pin, on_done):
        import real_auth, render_once
        code = 1
        self.started_at = self.clock()
        self.last_output = []
        try:
            problems = self.precheck()
            if problems:
                for p in problems:
                    self.say("Erreur", "Rendu refusé : " + p + ". Action : signaler à Billel ; rien n'a été demandé.")
                return
            pin = ask_pin("PIN de réarmement")
            if self.cancel.is_set():
                raise Cancelled()
            try:
                real_auth.verify_owner_pin(self.engine, pin)
            except Exception as error:
                pin = None
                self.say("Erreur", f"PIN refusé ({error}). Le rendu réel reste désactivé.")
                return
            self.set_flag(True)
            self.say("Information", "PIN vérifié : rendu réel activé pour cet essai uniquement.")
            bridge = _Bridge(self, ask_pin, first_pin=pin)
            pin = None
            code = self.run_render([ESSAI], engine_factory=lambda: Borrowed(self.engine), ui=bridge, meter=self.meter)
            self._after_render(code)
        except (Cancelled, KeyboardInterrupt):
            self.say("Avertissement", "Démarrage interrompu (ARRÊTER). Aucun rendu.")
            code = 130
        except Exception as error:
            self.say("Erreur", f"{type(error).__name__} : {error}")
        finally:
            try:
                self.set_flag(False)
            finally:
                try:
                    with self.engine.gate.connection() as db:
                        running = self.engine.gate.state(db)[0] == "RUN"
                    if running:
                        self.engine.stop("tableau-de-bord fin d'essai")   # retour en STOP après chaque essai
                except Exception:
                    pass
                self.started_at = None
                on_done(code)

    def _after_render(self, code):
        text = "\n".join(self.last_output)
        if code == 0:
            m = re.search(r"Fichier : (.+trial\.mp4)", text)
            s = re.search(r"SHA-256 : ([0-9a-f]{64}|\S+)", text)
            if m:
                self.add_to_library(Path(m.group(1)), s.group(1) if s else "")
            self.say("Information", "Vidéo de test produite. Vérifiez-la avec 👀 APERÇU, puis APPROUVER ou REJETER.")
        elif code == 130:
            self.say("Avertissement", "Rendu arrêté (STOP). Aucune vidéo validée.")
        else:
            self.say("Erreur", "Rendu non effectué. Cause : " + (self._cause(text) or "voir l'historique")
                     + ". Action : corriger la cause indiquée puis réessayer après le délai de 300 s.")

    @staticmethod
    def _cause(text):
        lines = [l for l in text.splitlines() if l.startswith(("REFUS", "Cause précise"))]
        return " ; ".join(lines) if lines else None

    def stop(self):
        """■ ARRÊTER : toujours actif ; engine.stop() dans un fil séparé (l'interface ne se bloque pas)."""
        self.cancel.set()
        def do():
            try:
                self.engine.stop("tableau-de-bord ARRÊTER")
                self.say("Avertissement", "ARRÊTER : STOP global posé.")
            except Exception as error:
                self.say("Erreur", f"ARRÊTER : {type(error).__name__} : {error}")
        t = threading.Thread(target=do, daemon=True); t.start()
        return t

    def close(self, timeout=15):
        """Fermeture de la fenêtre : ARRÊTER si un rendu tourne, indicateur remis à false, moteur fermé."""
        try:
            if self.busy:
                self.stop().join(timeout)
                self.worker.join(timeout)
        finally:
            try:
                self.set_flag(False)
            finally:
                self.engine.close()

    # état (CPU, RAM, disque, moteur, ligne « Sécurité ») — sans secret
    def status(self):
        s = self.engine.sample(self.meter.read)
        with self.engine.gate.connection() as db:
            state = self.engine.gate.state(db)[0]
        try:
            security = self.engine.security_summary()["text"]
        except Exception as error:
            security = f"État de sécurité illisible ({type(error).__name__}) : autorisations refusées."
        return dict(cpu=None if s is None else s.cpu, ram=None if s is None else s.ram,
                    busy=None if s is None else s.busy, engine="STOP" if state == "STOP" else "RÉARMÉ",
                    security=security, rendering=self.busy)

    def progress(self):
        """Progression lue dans progress.json du dossier de tentative le plus récent (pendant un rendu)."""
        if not self.busy or self.started_at is None:
            return None
        best = None
        for p in self.engine.root.glob("*/progress.json"):
            try:
                if best is None or p.stat().st_mtime > best.stat().st_mtime:
                    best = p
            except OSError:
                continue
        if best is None:
            return None
        try:
            doc = json.loads(best.read_text(encoding="utf-8"))
            frame, total = int(doc["frame"]), int(doc["total"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        elapsed = max(0.0, self.clock() - self.started_at)
        remaining = elapsed * (total - frame) / frame if frame else None
        return dict(frame=frame, total=total, percent=100.0 * frame / total if total else 0.0,
                    elapsed=elapsed, remaining=remaining)

    # historique (lecture seule) : tentatives, durées, résultats, causes ; aucun jeton, aucune empreinte
    def history(self, limit=50):
        rows = []
        with self.engine.gate.connection() as db:
            for r in db.execute("""SELECT a.folder,a.state,a.reason,v.at,v.done,v.elapsed FROM render_attempt a
                                   JOIN video v ON v.id=a.task ORDER BY a.id DESC LIMIT ?""", (limit,)):
                cause = None
                try:
                    doc = json.loads((self.engine.root / r["folder"] / "resource-stop.json").read_text(encoding="utf-8"))
                    cause = f"{doc['cause']} : {doc['detail']}"
                except (OSError, ValueError, KeyError, TypeError):
                    pass
                rows.append(dict(tentative=r["folder"][:8], etat=r["state"], raison=r["reason"] or "",
                                 debut=r["at"], duree=r["elapsed"], cause=cause or ""))
        return rows

    # bibliothèque (bibliotheque.json, dans la copie ; JAMAIS dans le journal de sécurité)
    def load_library(self):
        try:
            doc = json.loads(self.library_path.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and isinstance(doc.get("videos"), dict):
                return doc
        except (OSError, ValueError):
            pass
        return {"version": 1, "videos": {}}

    def save_library(self, doc):
        tmp = self.library_path.with_name(self.library_path.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.library_path)

    def add_to_library(self, mp4, sha):
        doc = self.load_library()
        doc["videos"][mp4.parent.name] = {"fichier": str(mp4), "sha256": sha, "statut": "à vérifier",
                                          "date": time.strftime("%d/%m/%Y %H:%M")}
        self.save_library(doc)

    def set_status(self, key, statut):
        if statut not in ("approuvée", "rejetée"):
            raise ValueError("statut")
        doc = self.load_library()
        if key not in doc["videos"]:
            raise KeyError(key)
        doc["videos"][key]["statut"] = statut          # REJETER ne supprime rien
        self.save_library(doc)

    def preview(self, key):
        video = self.load_library()["videos"][key]
        self.opener(video["fichier"])                    # lecteur de Windows, lecture seule

    def safe_to_delete(self, path):
        """Uniquement une vidéo de la bibliothèque : essais\\console-locale\\<32 hex>\\trial.mp4 ; jamais les preuves."""
        path = Path(path).resolve()
        root = self.engine.root.resolve()
        if path.name != "trial.mp4" or path.parent.parent != root:
            return False
        folder = path.parent.name
        if not re.fullmatch(r"[0-9a-f]{32}", folder) or folder in PROTECTED_FOLDERS:
            return False
        for bad in (root / "approved-frames", HERE / "config", HERE / "PREUVES"):
            if bad.resolve() in path.parents:
                return False
        return path.is_file()

    def delete(self, key, confirm1, confirm2):
        """🗑 SUPPRIMER : double confirmation ; vers la CORBEILLE de Windows ; refus pour tout le reste."""
        doc = self.load_library()
        video = doc["videos"].get(key)
        if video is None or not (confirm1 and confirm2):
            raise PermissionError("suppression non confirmée ou vidéo hors bibliothèque")
        if not self.safe_to_delete(video["fichier"]):
            raise PermissionError("suppression refusée : fichier protégé ou hors bibliothèque")
        self.recycle(Path(video["fichier"]))
        video["statut"] = "supprimée (corbeille)"
        self.save_library(doc)

    def parameters(self):
        from adaptive import policy
        p = policy()
        mio = lambda n: f"{n / 2**20:.0f} Mio"
        return [
            ("RAM avant lancement", f"refus sous {mio(p['ram_floor_bytes'])}", "Sous ce seuil, Windows manque de mémoire pour encoder."),
            ("RAM pendant l'encodage", f"arrêt sous {mio(p['ram_critical_bytes'])} (provisoire)", "Arrêt propre avant que le PC ne sature."),
            ("Processeur avant lancement", f"refus si ≥ {p['cpu_limit']} % de façon soutenue", "Un pic isolé ne bloque pas."),
            ("Processeur pendant l'encodage", "aucun arrêt", "L'encodage lui-même charge le processeur."),
            ("Activité disque", "aucun refus", "L'écriture de la vidéo occupe le disque : c'est normal."),
            ("Espace disque", f"réserve de {mio(p['free_disk_floor_bytes'])} + prévision + pic", "Évite de remplir le disque C:."),
            ("Délai entre deux essais", f"{p['min_start_interval_seconds']} s", "Laisse refroidir le PC entre deux tentatives."),
            ("Reprise après pause", f"{mio(p['resume_ram_bytes'])} stables {p['stable_seconds']} s, et {p['retry_seconds']} s après la pause", "Évite les reprises trop rapides."),
            ("Autorisation", "PIN à chaque essai, valable 120 s, usage unique", "Personne d'autre que Billel ne peut lancer un rendu."),
        ]

class _Bridge:
    """Interface prêtée à render_once.run() : premier PIN déjà vérifié, second PIN demandé à Billel."""
    def __init__(self, centre, ask_pin, first_pin):
        self.centre, self.ask_pin, self._first = centre, ask_pin, first_pin
    def getpass(self, prompt):
        if self.centre.cancel.is_set():
            raise KeyboardInterrupt
        if self._first is not None:
            pin, self._first = self._first, None
            return pin
        pin = self.ask_pin("PIN d'autorisation du rendu")
        if self.centre.cancel.is_set():
            raise KeyboardInterrupt
        return pin
    def print(self, text=""):
        text = str(text)
        self.centre.last_output.append(text)
        level = "Erreur" if text.startswith("REFUS") else "Information"
        self.centre.say(level, text)

# --- Interface Tkinter --------------------------------------------------------------------------------------------
class Dashboard:
    def __init__(self, tk_root, centre, *, ask_pin=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root, self.centre = tk_root, centre
        self.ask_pin = ask_pin or self.dialog_pin
        self._pin_requests = queue.Queue()
        self.closed = False
        root = tk_root
        root.title("VIRALAGENT ECO — CENTRE DE CONTRÔLE")
        root.geometry("1040x700")
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        top = ttk.Frame(root, padding=8); top.pack(fill="x")
        ttk.Label(top, text="VIRALAGENT ECO — CENTRE DE CONTRÔLE", font=("Segoe UI", 14, "bold")).pack(side="left")
        bar = ttk.Frame(root, padding=(8, 0)); bar.pack(fill="x")
        self.b_start = ttk.Button(bar, text="▶ DÉMARRER", command=self.on_start)
        self.b_stop = ttk.Button(bar, text="■ ARRÊTER", command=self.on_stop)
        self.b_pause = ttk.Button(bar, text="⏸ PAUSE", state="disabled")
        self.b_batch = ttk.Button(bar, text="📦 LOT DE 5", state="disabled")
        self.b_publish = ttk.Button(bar, text="📤 PUBLIER", state="disabled")
        self.b_params = ttk.Button(bar, text="⚙ PARAMÈTRES", command=self.on_params)
        for b in (self.b_start, self.b_stop, self.b_pause, self.b_batch, self.b_publish, self.b_params):
            b.pack(side="left", padx=3, pady=4)
        self.tooltips = {self.b_pause: "Non disponible : utilisez ARRÊTER",
                         self.b_batch: "Bientôt : nécessite plusieurs contenus approuvés",
                         self.b_publish: "Publication non configurée"}
        for widget, text in self.tooltips.items():
            _Tooltip(tk, widget, text)
        mid = ttk.Frame(root, padding=8); mid.pack(fill="x")
        state = ttk.LabelFrame(mid, text="📊 ÉTAT", padding=6); state.pack(side="left", fill="both", expand=True)
        self.v_res = tk.StringVar(value="CPU — ; RAM — ; disque —")
        self.v_engine = tk.StringVar(value="Moteur : —")
        self.v_security = tk.StringVar(value="Sécurité : —")
        for v in (self.v_res, self.v_engine, self.v_security):
            ttk.Label(state, textvariable=v, wraplength=600, justify="left").pack(anchor="w")
        prog = ttk.LabelFrame(mid, text="PROGRESSION", padding=6); prog.pack(side="left", fill="both", padx=(8, 0))
        self.progress = ttk.Progressbar(prog, length=260, maximum=100); self.progress.pack()
        self.v_prog = tk.StringVar(value="Aucun rendu en cours"); ttk.Label(prog, textvariable=self.v_prog).pack()
        tabs = ttk.Notebook(root); tabs.pack(fill="both", expand=True, padx=8)
        hist = ttk.Frame(tabs); tabs.add(hist, text="📜 HISTORIQUE")
        self.t_hist = ttk.Treeview(hist, columns=("t", "e", "d", "r"), show="headings", height=8)
        for col, title, w in (("t", "Tentative", 110), ("e", "Résultat", 140), ("d", "Durée (s)", 90), ("r", "Cause", 600)):
            self.t_hist.heading(col, text=title); self.t_hist.column(col, width=w, anchor="w")
        self.t_hist.pack(fill="both", expand=True)
        lib = ttk.Frame(tabs); tabs.add(lib, text="🎬 BIBLIOTHÈQUE")
        self.t_lib = ttk.Treeview(lib, columns=("k", "s", "d"), show="headings", height=6)
        for col, title, w in (("k", "Vidéo", 300), ("s", "Statut", 160), ("d", "Date", 140)):
            self.t_lib.heading(col, text=title); self.t_lib.column(col, width=w, anchor="w")
        self.t_lib.pack(fill="both", expand=True)
        row = ttk.Frame(lib); row.pack(fill="x")
        self.b_preview = ttk.Button(row, text="👀 APERÇU", command=lambda: self.on_library("preview"))
        self.b_approve = ttk.Button(row, text="✅ APPROUVER", command=lambda: self.on_library("approve"))
        self.b_reject = ttk.Button(row, text="❌ REJETER", command=lambda: self.on_library("reject"))
        self.b_delete = ttk.Button(row, text="🗑 SUPPRIMER", command=lambda: self.on_library("delete"))
        for b in (self.b_preview, self.b_approve, self.b_reject, self.b_delete):
            b.pack(side="left", padx=3, pady=4)
        msg = ttk.LabelFrame(root, text="MESSAGES", padding=6); msg.pack(fill="both", padx=8, pady=8)
        self.l_msg = tk.Listbox(msg, height=7); self.l_msg.pack(fill="both", expand=True)
        self._shown = 0
        self._refresh_needed = threading.Event()
        self._status_q = queue.Queue()
        self._status_thread = threading.Thread(target=self._poll_status, daemon=True); self._status_thread.start()
        self.refresh_tables()
        self.root.after(200, self._tick)

    # boucle d'interface : messages, état (fil séparé), progression, demandes de PIN
    def _tick(self):
        if self.closed:
            return
        with self.centre.lock:
            new = self.centre.messages[self._shown:]; self._shown = len(self.centre.messages)
        for level, text, at in new:
            self.l_msg.insert("end", f"{at}  [{level}]  {text}")
            if level == "Erreur": self.l_msg.itemconfig("end", foreground="#b00020")
            elif level == "Avertissement": self.l_msg.itemconfig("end", foreground="#8a6d00")
        self.l_msg.see("end")
        try:
            while True:
                st = self._status_q.get_nowait()
                ram = "—" if st["ram"] is None else f"{st['ram']/2**20:.0f} Mio"
                cpu = "—" if st["cpu"] is None else f"{st['cpu']:.0f} %"
                busy = "—" if st["busy"] is None else f"{st['busy']:.0f} %"
                self.v_res.set(f"CPU {cpu} ; RAM disponible {ram} ; activité disque {busy}")
                self.v_engine.set(f"Moteur : {st['engine']}" + (" — rendu en cours" if st["rendering"] else ""))
                self.v_security.set("Sécurité : " + st["security"])
        except queue.Empty:
            pass
        p = self.centre.progress()
        if p:
            self.progress["value"] = p["percent"]
            rest = "—" if p["remaining"] is None else f"{p['remaining']:.0f} s"
            self.v_prog.set(f"Image {p['frame']} / {p['total']} — {p['percent']:.0f} % — écoulé {p['elapsed']:.0f} s — reste ≈ {rest}")
        elif not self.centre.busy:
            self.progress["value"] = 0; self.v_prog.set("Aucun rendu en cours")
        try:
            while True:
                label, slot = self._pin_requests.get_nowait()
                self._show_pin_dialog(label, slot)
        except queue.Empty:
            pass
        if self._refresh_needed.is_set():
            self._refresh_needed.clear(); self.refresh_tables()
        self.b_start.configure(state="disabled" if self.centre.busy else "normal")
        self.root.after(200, self._tick)

    def _poll_status(self):
        while not self.closed:
            try:
                self._status_q.put(self.centre.status())
            except Exception as error:
                self.centre.say("Avertissement", f"Mesures indisponibles ({type(error).__name__}).")
            for _ in range(int(STATUS_EVERY * 10)):
                if self.closed: return
                time.sleep(0.1)

    # PIN : fenêtre masquée (show="*"), jamais affiché ni journalisé ; appelée depuis le fil de travail
    def dialog_pin(self, label):
        slot = {"pin": None, "done": threading.Event()}
        self._pin_requests.put((label, slot))
        while not slot["done"].wait(0.2):
            if self.centre.cancel.is_set() or self.closed:
                raise Cancelled()
        pin, slot["pin"] = slot["pin"], None
        if pin is None:
            raise Cancelled()
        return pin

    def _show_pin_dialog(self, label, slot):
        tk, ttk = self.tk, self.ttk
        win = tk.Toplevel(self.root); win.title(label); win.transient(self.root); win.grab_set()
        ttk.Label(win, text=label + " (10 à 12 chiffres) :", padding=8).pack()
        entry = ttk.Entry(win, show="*", width=20); entry.pack(padx=8); entry.focus_set()
        self.pin_entry = entry
        def finish(ok):
            slot["pin"] = entry.get() if ok else None
            entry.delete(0, "end")
            win.grab_release(); win.destroy(); slot["done"].set()
        row = ttk.Frame(win, padding=8); row.pack()
        self.pin_ok = ttk.Button(row, text="Valider", command=lambda: finish(True)); self.pin_ok.pack(side="left", padx=4)
        ttk.Button(row, text="Annuler", command=lambda: finish(False)).pack(side="left", padx=4)
        entry.bind("<Return>", lambda e: finish(True))
        win.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        self.pin_window = win

    # actions
    def on_start(self):
        if self.centre.start(self.ask_pin, on_done=lambda code: self._refresh_needed.set()):          # jamais d'appel Tk depuis le fil de travail
            self.centre.say("Information", "Démarrage : contrôles préalables, puis PIN de réarmement.")

    def on_stop(self):
        self.centre.stop()

    def on_params(self):
        tk, ttk = self.tk, self.ttk
        win = tk.Toplevel(self.root); win.title("⚙ PARAMÈTRES (lecture seule)")
        for name, value, why in self.centre.parameters():
            f = ttk.Frame(win, padding=4); f.pack(fill="x")
            ttk.Label(f, text=name, width=30).pack(side="left")
            ttk.Label(f, text=value, width=48).pack(side="left")
            ttk.Label(f, text=why, foreground="#555").pack(side="left")
        self.params_window = win

    def selected(self):
        sel = self.t_lib.selection()
        return sel[0] if sel else None

    def on_library(self, action, confirm=None):
        from tkinter import messagebox
        key = self.selected()
        if key is None:
            self.centre.say("Avertissement", "Sélectionnez d'abord une vidéo de la bibliothèque.")
            return
        try:
            if action == "preview": self.centre.preview(key)
            elif action == "approve": self.centre.set_status(key, "approuvée")
            elif action == "reject": self.centre.set_status(key, "rejetée")
            elif action == "delete":
                ask = confirm or (lambda text: messagebox.askyesno("SUPPRIMER", text, parent=self.root))
                c1 = ask("Envoyer cette vidéo à la corbeille de Windows ?")
                c2 = c1 and ask("Confirmez une seconde fois : la vidéo part à la CORBEILLE (récupérable).")
                self.centre.delete(key, c1, c2)
                self.centre.say("Information", "Vidéo envoyée à la corbeille de Windows (récupérable).")
        except Exception as error:
            self.centre.say("Erreur", f"{type(error).__name__} : {error}")
        self.refresh_tables()

    def refresh_tables(self):
        keep = self.selected()
        self.t_lib.delete(*self.t_lib.get_children())
        for key, v in self.centre.load_library()["videos"].items():
            self.t_lib.insert("", "end", iid=key, values=(key[:8] + "…\\trial.mp4", v["statut"], v.get("date", "")))
        if keep and self.t_lib.exists(keep): self.t_lib.selection_set(keep)
        self.t_hist.delete(*self.t_hist.get_children())
        try:
            for r in self.centre.history():
                self.t_hist.insert("", "end", values=(r["tentative"] + "…", r["etat"],
                                   "" if r["duree"] is None else f"{r['duree']:.0f}", r["cause"] or r["raison"]))
        except Exception as error:
            self.centre.say("Avertissement", f"Historique illisible ({type(error).__name__}).")

    def on_close(self):
        self.closed = True
        try:
            self.centre.close()
        finally:
            self.root.destroy()

class _Tooltip:
    def __init__(self, tk, widget, text):
        self.tk, self.widget, self.text, self.win = tk, widget, text, None
        widget.bind("<Enter>", self.show); widget.bind("<Leave>", self.hide)
    def show(self, _=None):
        x, y = self.widget.winfo_rootx() + 10, self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.win = self.tk.Toplevel(self.widget); self.win.wm_overrideredirect(True); self.win.wm_geometry(f"+{x}+{y}")
        self.tk.Label(self.win, text=self.text, background="#ffffe0", relief="solid", borderwidth=1).pack()
    def hide(self, _=None):
        if self.win is not None: self.win.destroy(); self.win = None

# --- Lancement réel (Billel seul) -----------------------------------------------------------------------------------
def open_engine(factory):
    """Ouvre le moteur ; refus clair si le verrou du journal est déjà pris. Retourne (moteur, message d'erreur)."""
    from stop_lab import Blocked
    try:
        return factory(), None
    except Blocked as error:
        if "already owns" in str(error):
            return None, ("Le journal est déjà utilisé par une autre fenêtre (Pilotage-A1, render_once ou une autre "
                          "copie du tableau de bord). Fermez-la puis relancez.")
        return None, f"Ouverture refusée : {error}"

def reset_flag_at_startup(engine):
    """A2e-4 : appelée UNIQUEMENT avec un moteur ouvert, donc verrou OS du journal détenu par ce processus : aucun
    rendu n'est en cours ailleurs. real_render_enabled = true -> false (fonction existante recovery._flags_false).
    Retourne True si l'indicateur a été remis à false ; False s'il l'était déjà (rien n'est écrit)."""
    import eco_mode, recovery
    if eco_mode.load_flags(engine.settings)["real_render_enabled"] is not True:
        return False
    recovery._flags_false(engine)
    return True

def open_and_reset(factory):
    """Ouvre le moteur ; si le verrou est pris (rendu ou autre fenêtre en cours) : refus, RIEN n'est touché.
    Retourne (moteur, erreur, indicateur_remis_a_false)."""
    engine, error = open_engine(factory)
    if engine is None:
        return None, error, False
    try:
        return engine, None, reset_flag_at_startup(engine)
    except Exception:
        engine.close()
        raise

def main():
    import tkinter as tk
    from tkinter import messagebox
    import anchors
    from adaptive import Engine
    from windows_meter import WindowsMeter
    anchors.arm_real_anchors()                       # armement explicite, juste avant la création des ancres
    real = anchors.real_anchors(ESSAI)
    engine, error, reset = open_and_reset(lambda: Engine(HERE / "essais" / ESSAI, secrets.token_bytes(32), initialize=False,
                                               anchors=real))
    root = tk.Tk()
    if error:
        root.withdraw(); messagebox.showerror("VIRALAGENT ECO", error); root.destroy(); return 1
    meter = WindowsMeter()
    try:
        centre = Centre(engine, meter)
        if reset:
            centre.say("Information", "indicateur remis à false au démarrage (real_render_enabled était true ; "
                                      "aucun rendu en cours).")
        Dashboard(root, centre)
        root.mainloop()
    finally:
        meter.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())
