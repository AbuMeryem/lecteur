"""Fabrique assets/fonts/WthSousTitres.ttf : Inter figee a 600, taille optique 28 (celle des sous-titres de l'appli).

VLC ne sait pas regler une police variable : pour qu'il dessine avec la meme lettre que nous quand il prend le relais,
il lui faut une police fixe, sous un nom a elle. Usage unique : pip install fonttools, puis python gen_police_secours.py.
Inter est sous licence SIL OFL 1.1 : la version derivee reste sous la meme licence (champs de licence conserves)."""
import os

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

DOSSIER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")
NOM = "WTH Sous-titres"

f = instancer.instantiateVariableFont(TTFont(os.path.join(DOSSIER, "Inter-VF.ttf")), {"wght": 600, "opsz": 28})
noms = f["name"]
for i in (16, 17, 21, 22, 25):
    noms.removeNames(nameID=i)
for i, v in ((1, NOM), (2, "Regular"), (3, NOM + " 600"), (4, NOM), (6, "WTHSousTitres-Regular")):
    noms.removeNames(nameID=i)
    noms.setName(v, i, 3, 1, 0x409)
# declaree « normale » : VLC la prend telle quelle, sans chercher ni fabriquer une graisse
f["OS/2"].usWeightClass = 400
f["OS/2"].fsSelection = (f["OS/2"].fsSelection & ~0x21) | 0x40
f["head"].macStyle = 0
if "STAT" in f:
    del f["STAT"]
sortie = os.path.join(DOSSIER, "WthSousTitres.ttf")
f.save(sortie)
print(sortie, os.path.getsize(sortie) // 1024, "Ko")
