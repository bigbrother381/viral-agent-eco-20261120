import sys, ctypes as c
from contextlib import ExitStack
from pathlib import Path
sys.path.insert(0, r"C:\dev\viral-agent-eco-20261120\atelier")
import chat_lion_miroir as A
out = Path(r"C:\dev\viral-agent-eco-20261120\atelier\preuves\apercus"); out.mkdir(parents=True, exist_ok=True)
with ExitStack() as st:
    tok = c.c_size_t(); A.G_["startup"](c.byref(tok), c.byref(A.Startup(1, None, False, False)), None); st.callback(A.gd.GdiplusShutdown, tok)
    cv = A.Canvas(540, 960, st)
    for t in (0.8, 3.2, 4.8, 7.4, 8.1, 9.3, 10.0, 12.3, 13.6):
        A.frame(cv, t); cv.save_png(out / f"apercu-{t:05.2f}.png")
print("police :", cv.font_name)