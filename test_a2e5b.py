"""A2e-5b — correction du faux refus de validation (largeur 1080 codée en 1088 par H.264).
Aucun rendu réel. Preuve réelle sur des COPIES temporaires (essais\\<hex>\\, supprimées à la fin) du vrai trial.mp4
(7b2d522b…) et des 16 images approuvées ; les originaux ne sont jamais modifiés. quiz_guards.py n'est pas modifié.
Conditions de la correction 1 simulées avec de vrais types Media Foundation (MFCreateMediaType) et un lecteur scripté."""
import ctypes as c
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mf_decode as M
from mf_decode import InvalidMedia, MAJOR, SUBTYPE, SIZE, STRIDE, VIDEO, RGB32
from h264_native import GUID, P, U, gid, check, run, rel, key, mf, runtime
import quiz_guards as quiz
from test_light import BASE

REAL = HERE / "essais" / "console-locale" / "19505a058e2f471fb90d59693d5a6639" / "trial.mp4"
REAL_SHA = "7b2d522bc57c43358b4d7ba19b5ceba1a30555a824c906041811f8d2a426cc3d"
FRAMES = HERE / "essais" / "console-locale" / "approved-frames"
NV12 = "3231564e" + M.TAIL
W, H, PW = 1080, 1920, 1088

def load_encoder():
    spec = importlib.util.spec_from_file_location("encodeur_a2e5b", HERE / "encode-block-puzzle.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)      # n'exécute pas main()
    return mod

def area(x=0, y=0, cx=W, cy=H):
    import struct
    return struct.pack("<HhHhii", 0, x, 0, y, cx, cy)

class MediaType:
    """Vrai IMFMediaType construit pour le test (aucun fichier, aucun décodeur)."""
    def __init__(self, subtype=RGB32, size=(PW, H), geometric=area(), minimum=None, stride=PW * 4):
        self.mt = P(); check(M.mf.MFCreateMediaType(c.byref(self.mt)))
        key(self.mt, 24, MAJOR, c.POINTER(GUID), c.byref(gid(VIDEO)))
        key(self.mt, 24, SUBTYPE, c.POINTER(GUID), c.byref(gid(subtype)))
        key(self.mt, 22, SIZE, c.c_uint64, (size[0] << 32) | size[1])
        if stride is not None: key(self.mt, 21, STRIDE, U, stride & 0xffffffff)
        for attr, blob in ((M.GEOMETRIC_APERTURE, geometric), (M.MINIMUM_DISPLAY_APERTURE, minimum)):
            if blob is not None:
                buf = (c.c_ubyte * len(blob)).from_buffer_copy(blob)
                run(self.mt, 26, [c.POINTER(GUID), c.POINTER(c.c_ubyte), U], [c.byref(gid(attr)), buf, len(blob)])
    def close(self): rel(self.mt)

class PaddedType(unittest.TestCase):
    """Chaque condition de la correction 1 sur le nouveau type courant (relu après le drapeau)."""
    def setUp(self):
        self.rt = runtime(); self.rt.__enter__(); self.addCleanup(self.rt.__exit__, None, None, None)
    def check_type(self, **kw):
        t = MediaType(**kw)
        try: return M.check_padded_type(t.mt, W, H)
        finally: t.close()
    def test_t01_expected_type_accepted_both_signs(self):
        self.assertEqual(self.check_type(), 4352)
        self.assertEqual(self.check_type(stride=-4352), -4352)
        self.assertEqual(self.check_type(geometric=None, minimum=area()), 4352)      # zone utile par l'ouverture minimale
    def test_t02_subtype(self):
        with self.assertRaisesRegex(InvalidMedia, "subtype is not RGB32"): self.check_type(subtype=NV12)
    def test_t03_size(self):
        for size in ((1096, H), (W, H), (PW, 1936), (1104, H)):
            with self.subTest(size=size), self.assertRaisesRegex(InvalidMedia, "unexpected size"): self.check_type(size=size)
        with self.assertRaisesRegex(InvalidMedia, "unexpected size"): M.check_padded_type(MediaType().mt, 640, 360)
    def test_t04_visible_area(self):
        for geo in (area(x=8), area(y=2), area(cx=PW), area(cy=1912), area(cx=1072)):
            with self.subTest(geo=geo.hex()), self.assertRaisesRegex(InvalidMedia, r"visible area is not \(0,0,1080,1920\)"):
                self.check_type(geometric=geo)
        with self.assertRaisesRegex(InvalidMedia, "visible area is not"): self.check_type(geometric=None, minimum=None)
        with self.assertRaisesRegex(InvalidMedia, "visible area is not"): self.check_type(geometric=area(x=8), minimum=area())
        with self.assertRaisesRegex(InvalidMedia, "malformed visible area|unreadable visible area"):
            self.check_type(geometric=area()[:12])
    def test_t05_stride(self):
        with self.assertRaisesRegex(InvalidMedia, "stride missing"): self.check_type(stride=None)
        for s in (4320, -4320, 4356, 0, 8704):
            with self.subTest(stride=s), self.assertRaisesRegex(InvalidMedia, "unexpected stride"): self.check_type(stride=s)

def padded_frame(y_value=lambda y: y % 251, pad=b"\xff" * 32):
    return b"".join(bytes([y_value(y)]) * (W * 4) + pad for y in range(H))

class Flow(unittest.TestCase):
    """Lecteur scripté : drapeaux, index, longueurs, recadrage (read_sample et le relu du type sont simulés)."""
    def run_samples(self, script, stride=4352):
        it = iter(script)
        with patch.object(M, "read_sample", lambda reader: next(it)), \
             patch.object(M, "current_padded_stride", lambda reader, w, h: stride):
            return list(M.samples(None, W, H, 4320))
    def test_f01_one_change_at_first_frame_cropped_top_down(self):
        frame = padded_frame()
        rows = self.run_samples([(0, 0x20, 0, 333333, frame), (0, 0, 333333, 333333, frame), (0, 2, 0, None, None)])
        self.assertEqual(len(rows), 2)
        for stamp, duration, data, stride in rows:
            self.assertEqual((len(data), stride), (W * H * 4, 4320))                 # format livré inchangé
            self.assertNotIn(b"\xff", data)                                           # colonnes 1080..1087 retirées
            self.assertEqual(data[:W * 4], bytes([0]) * (W * 4)); self.assertEqual(data[-W * 4:], bytes([(H - 1) % 251]) * (W * 4))
    def test_f02_negative_stride_sign_kept(self):
        rows = self.run_samples([(0, 0x20, 0, 333333, padded_frame()), (0, 2, 0, None, None)], stride=-4352)
        self.assertEqual(rows[0][3], -4320)
    def test_f03_without_change_unchanged_behaviour(self):
        plain = bytes(W * H * 4)
        rows = self.run_samples([(0, 0, 0, 333333, plain), (0, 2, 0, None, None)])
        self.assertEqual(rows[0][2:], (plain, 4320))
        with self.assertRaisesRegex(InvalidMedia, r"truncated decoded surface \(frame 0\)"):
            self.run_samples([(0, 0, 0, 333333, padded_frame())])                   # surface élargie SANS drapeau
    def test_f04_second_change_refused(self):
        f = padded_frame()
        with self.assertRaisesRegex(InvalidMedia, r"second decoder type change refused \(frame 1\)"):
            self.run_samples([(0, 0x20, 0, 333333, f), (0, 0x20, 333333, 333333, f)])
    def test_f05_change_after_first_frame_refused(self):
        with self.assertRaisesRegex(InvalidMedia, r"decoder type change refused after the first frame \(frame 1\)"):
            self.run_samples([(0, 0, 0, 333333, bytes(W * H * 4)), (0, 0x20, 333333, 333333, padded_frame())])
        with self.assertRaisesRegex(InvalidMedia, "type change refused after the first frame"):
            self.run_samples([(0, 0x20, 0, None, None)])                             # changement sans image
    def test_f06_padded_length_refused(self):
        f = padded_frame()
        for data in (f[:-1], f + b"\0", bytes(W * H * 4)):
            with self.subTest(n=len(data)), self.assertRaisesRegex(InvalidMedia, "unexpected padded surface length"):
                self.run_samples([(0, 0x20, 0, 333333, data)])
    def test_f07_other_flags_and_index_refused(self):
        for flag in (0x1, 0x4, 0x10, 0x100, 0x200, 0x22 | 0x1, 0x8):
            with self.subTest(flag=hex(flag)), self.assertRaisesRegex(InvalidMedia, "unexpected flag"):
                self.run_samples([(0, flag, 0, 333333, padded_frame())])
        with self.assertRaisesRegex(InvalidMedia, r"stream index 1 \(frame 0\)"):
            self.run_samples([(1, 0, 0, 333333, bytes(W * H * 4))])
    def test_f08_type_check_failure_propagates(self):
        def bad(reader, w, h): raise InvalidMedia("changed type refused: unexpected stride 4320")
        it = iter([(0, 0x20, 0, 333333, padded_frame())])
        with patch.object(M, "read_sample", lambda r: next(it)), patch.object(M, "current_padded_stride", bad), \
             self.assertRaisesRegex(InvalidMedia, "unexpected stride"):
            list(M.samples(None, W, H, 4320))
    def test_f09_frame_index_attached(self):
        try: self.run_samples([(0, 0, 0, 333333, bytes(W * H * 4)), (0, 0x20, 333333, 333333, padded_frame())])
        except InvalidMedia as error: self.assertEqual(error.frame, 1)
        else: self.fail("refus attendu")

@unittest.skipUnless(REAL.is_file(), "vidéo réelle du 3e essai absente")
class RealCopy(unittest.TestCase):
    """Preuve réelle sur COPIES : validate_mp4 (inchangé) passe ; refus maintenus pour référence fausse, vidéo
    tronquée ou abîmée. Les originaux sont relus (SHA) avant et après."""
    @classmethod
    def setUpClass(cls):
        assert hashlib.sha256(REAL.read_bytes()).hexdigest() == REAL_SHA
        cls.frames_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FRAMES.iterdir()}
    @classmethod
    def tearDownClass(cls):
        assert hashlib.sha256(REAL.read_bytes()).hexdigest() == REAL_SHA                       # original intact
        assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FRAMES.iterdir()} == cls.frames_before
    def setUp(self):
        self.tmp = BASE / ("a2e5b-" + uuid.uuid4().hex); self.tmp.mkdir()
        self.addCleanup(shutil.rmtree, self.tmp, True)                               # copies temporaires retirées
        shutil.copytree(FRAMES, self.tmp / "approved-frames")
        self.folder = self.tmp / uuid.uuid4().hex; self.folder.mkdir()
        self.mp4 = self.folder / "trial.mp4"; shutil.copyfile(REAL, self.mp4)
    def validate(self, swap=None):
        with quiz.pin_poses(self.tmp / "approved-frames", quiz.MANIFEST, quiz.MANIFEST_SHA) as poses:
            if swap: poses = dict(poses); poses[swap[0]] = poses[swap[1]]
            with quiz.locked(self.mp4) as opened:
                return quiz.validate_mp4(self.mp4, opened, poses, lambda: None)
    def test_r01_real_copy_now_passes(self):
        proof = self.validate()
        self.assertEqual(proof, dict(frames=540, width=1080, height=1920, fps=30, reveal_frame=270, last_frame=539,
                                     audio_tracks=0, sha256=REAL_SHA))
    def test_r02_wrong_reference_refused(self):
        with self.assertRaisesRegex(InvalidMedia, r"visual mismatch at frame 0"): self.validate(swap=(0, 270))
    def test_r03_truncated_refused(self):
        data = REAL.read_bytes(); self.mp4.write_bytes(data[:len(data) * 6 // 10])
        with self.assertRaises((OSError, ValueError)): self.validate()
    def test_r04_damaged_refused(self):
        data = bytearray(REAL.read_bytes()); mid = len(data) // 2
        data[mid:mid + 65536] = bytes(65536); self.mp4.write_bytes(bytes(data))      # 64 Kio écrasés au milieu
        with self.assertRaises((OSError, ValueError)) as ctx: self.validate()
        self.damaged_message = str(ctx.exception)
    def test_r05_validation_error_json_on_damaged_copy(self):
        data = bytearray(REAL.read_bytes()); mid = len(data) // 2
        data[mid:mid + 65536] = bytes(65536); self.mp4.write_bytes(bytes(data))
        try: self.validate()
        except (OSError, ValueError) as error: expected = (type(error), str(error))
        else: self.fail("la copie abîmée devait être refusée")
        enc = load_encoder()
        with self.assertRaises(SystemExit) as ctx: enc.validation_entry(self.folder)
        self.assertEqual(ctx.exception.code, 71)                                     # code et classement inchangés
        doc = json.loads((self.folder / "validation-error.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["message"], expected[1]); self.assertTrue(doc["type"].endswith(expected[0].__name__))
        self.assertRegex(doc["heure"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertFalse((self.folder / "decoded.json").exists())

class ValidationErrorFile(unittest.TestCase):
    def setUp(self):
        self.tmp = BASE / ("a2e5b-" + uuid.uuid4().hex); self.folder = self.tmp / uuid.uuid4().hex
        self.folder.mkdir(parents=True); self.addCleanup(shutil.rmtree, self.tmp, True)
    def entry(self, error):
        self.folder = self.tmp / uuid.uuid4().hex; self.folder.mkdir()             # dossier neuf (fichier écrit en « x »)
        enc = load_encoder()
        @__import__("contextlib").contextmanager
        def poses(*a): yield {}
        @__import__("contextlib").contextmanager
        def locked(*a): yield None
        def fail(*a): raise error
        with patch.object(quiz, "pin_poses", poses), patch.object(quiz, "locked", locked), \
             patch.object(quiz, "validate_mp4", fail), self.assertRaises(SystemExit) as ctx:
            enc.validation_entry(self.folder)
        self.assertEqual(ctx.exception.code, 71)
        return json.loads((self.folder / "validation-error.json").read_text(encoding="utf-8"))
    def test_v01_exact_message_and_frame(self):
        doc = self.entry(M.refused("second decoder type change refused", 7))
        self.assertEqual(doc["message"], "second decoder type change refused (frame 7)")
        self.assertEqual((doc["type"], doc["image"]), ("mf_decode.InvalidMedia", 7))
    def test_v02_frame_from_message_or_unknown(self):
        self.assertEqual(self.entry(InvalidMedia("visual mismatch at frame 270"))["image"], 270)
        doc = self.entry(OSError("lecture impossible")); self.assertIsNone(doc["image"])
        self.assertEqual((doc["type"], doc["message"]), ("builtins.OSError", "lecture impossible"))
    def test_v03_no_secret_fields(self):
        self.assertEqual(set(self.entry(InvalidMedia("x"))), {"type", "message", "heure", "image"})

class Static(unittest.TestCase):
    def test_s01_quiz_guards_and_manifest_unchanged(self):
        avant = HERE / "PREUVES" / "a2e-5b-20261121" / "avant" / "quiz_guards.py"      # copie prise en phase 0
        self.assertEqual((HERE / "quiz_guards.py").read_bytes(), avant.read_bytes())
        self.assertEqual(hashlib.sha256(quiz.MANIFEST.read_bytes()).hexdigest(), quiz.MANIFEST_SHA)

if __name__ == "__main__":
    unittest.main(verbosity=2)
