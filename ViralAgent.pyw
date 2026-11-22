"""VIRALAGENT ECO — Centre de contrôle. Double-clic pour lancer (sans console).
Usage réservé à Billel, toutes IA fermées, Pilotage-A1 fermé. Voir PROCEDURE-RACCOURCI.md pour le raccourci du Bureau."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tableau_de_bord

sys.exit(tableau_de_bord.main())
