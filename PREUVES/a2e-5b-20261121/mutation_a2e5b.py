"""Tests par MUTATION A2e-5b : chaque mutation modifie EN MÉMOIRE le texte réel d'une fonction de mf_decode ou de
l'encodeur (aucun fichier modifié), puis relance des tests ciblés de test_a2e5b ; au moins un doit échouer.
Usage : python -IBS -X utf8 mutation_a2e5b.py <copie>"""
import inspect, io, sys, textwrap, unittest
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import mf_decode as M
import test_a2e5b as T

def run(names):
    suite = unittest.TestSuite()
    for n in names: suite.addTests(unittest.defaultTestLoader.loadTestsFromName(n, T))
    r = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    if r.testsRun == 0: raise SystemExit("aucun test exécuté")
    return r

def compiled(fn, pairs, namespace):
    src = textwrap.dedent(inspect.getsource(fn))
    for a, b in pairs:
        if a not in src: raise SystemExit(f"motif introuvable dans {fn.__name__} : {a!r}")
        src = src.replace(a, b)
    ns = {}; exec(compile(src, f"<mutation {fn.__name__}>", "exec"), namespace, ns)
    return ns[fn.__name__]

def mf(name, pairs):
    return [patch.object(M, name, compiled(getattr(M, name), pairs, M.__dict__))]

def encoder(pairs):
    orig = T.load_encoder
    def loader():
        mod = orig(); mod.validation_error = compiled(mod.validation_error, pairs, mod.__dict__); return mod
    return [patch.object(T, "load_encoder", loader)]

PT, FL, RC, VE = "PaddedType.", "Flow.", "RealCopy.", "ValidationErrorFile."
MUTATIONS = [
  ("Sous-type non vérifié", lambda: mf("check_padded_type", [("if get_guid(mt, SUBTYPE) != RGB32:", "if False:")]),
     [PT + "test_t02_subtype"]),
  ("Taille non vérifiée", lambda: mf("check_padded_type", [("if padded is None or size != (padded, height):", "if padded is None:")]),
     [PT + "test_t03_size"]),
  ("Largeur élargie quelconque (multiple de 16)", lambda: mf("check_padded_type",
        [("size != (padded, height)", "size[1] != height or size[0] % 16")]), [PT + "test_t03_size"]),
  ("Zone utile non vérifiée", lambda: mf("check_padded_type", [("if area != struct.pack(", "if False and struct.pack(")]),
     [PT + "test_t04_visible_area"]),
  ("Zone utile : décalage x accepté", lambda: mf("check_padded_type",
        [('struct.pack("<HhHhii", 0, 0, 0, 0, width, height)', 'area[:2] + area[2:4] + struct.pack("<Hhii", 0, 0, width, height)')]),
     [PT + "test_t04_visible_area"]),
  ("Stride absent accepté", lambda: mf("check_padded_type",
        [('raise InvalidMedia("changed type refused: stride missing")', "return padded * 4")]), [PT + "test_t05_stride"]),
  ("Valeur du stride non vérifiée", lambda: mf("check_padded_type", [("if abs(signed) != padded * 4:", "if False:")]),
     [PT + "test_t05_stride"]),
  ("Longueur de surface élargie non vérifiée", lambda: mf("samples", [("if len(data) != row*height:", "if False:")]),
     [FL + "test_f06_padded_length_refused"]),
  ("Recadrage décalé (8 pixels)", lambda: mf("samples", [("data[y*row:y*row + keep]", "data[y*row + 32:y*row + 32 + keep]")]),
     [FL + "test_f01_one_change_at_first_frame_cropped_top_down", RC + "test_r01_real_copy_now_passes"]),
  ("Signe du stride perdu", lambda: mf("samples", [("out_stride = keep if padded_stride > 0 else -keep", "out_stride = keep")]),
     [FL + "test_f02_negative_stride_sign_kept"]),
  ("2 changements acceptés", lambda: mf("samples", [("if padded_stride is not None:\n", "if False:\n")]),
     [FL + "test_f04_second_change_refused"]),
  ("Changement après l'image 0 accepté", lambda: mf("samples", [("if frame != 0 or data is None:", "if data is None:")]),
     [FL + "test_f05_change_after_first_frame_refused"]),
  ("Autres drapeaux acceptés", lambda: mf("samples", [("unexpected = flags & ~(EOS | TYPE_CHANGED)", "unexpected = 0")]),
     [FL + "test_f07_other_flags_and_index_refused"]),
  ("idx ≠ 0 accepté", lambda: mf("samples", [("        if idx:\n", "        if False:\n")]),
     [FL + "test_f07_other_flags_and_index_refused"]),
  ("Surface non élargie : longueur non vérifiée", lambda: mf("samples", [("if len(data) != width*height*4:", "if False:")]),
     [FL + "test_f03_without_change_unchanged_behaviour"]),
  ("Fichier d'erreur non écrit", lambda: encoder([("        marker(folder,\"validation-error.json\"", "        (lambda *a: None)(folder,\"validation-error.json\"")]),
     [VE + "test_v01_exact_message_and_frame", RC + "test_r05_validation_error_json_on_damaged_copy"]),
  ("Message d'erreur altéré", lambda: encoder([('"message":str(error)', '"message":type(error).__name__')]),
     [VE + "test_v01_exact_message_and_frame"]),
]
results = []
for label, mk, names in MUTATIONS:
    with ExitStack() as st:
        for p in mk(): st.enter_context(p)
        r = run(names)
    caught = len(r.failures) + len(r.errors)
    results.append(caught)
    print(f"{'DETECTEE ' if caught else 'NON DETECTEE'}  {caught}/{r.testsRun}  {label}", flush=True)
print(f"BILAN : {sum(1 for c in results if c)}/{len(results)} mutations détectées")
