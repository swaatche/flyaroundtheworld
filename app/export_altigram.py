"""Export des publications Altigram en une page HTML autonome (images intégrées), à garder ou partager."""
import base64
import html
import io
from datetime import datetime
from pathlib import Path

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
LARGEUR_MAX = 1280   # les captures sont réduites pour garder un fichier raisonnable


def _image(cap, svg_secours):
    """Image d'une capture en data URI (JPEG réduit si Pillow est disponible, sinon fichier tel quel)."""
    f = cap.get("fichier")
    if f and Path(f).exists():
        try:
            from PIL import Image
            with Image.open(f) as im:
                im = im.convert("RGB")
                if im.width > LARGEUR_MAX:
                    im = im.resize((LARGEUR_MAX, round(im.height * LARGEUR_MAX / im.width)))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=82)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            ext = Path(f).suffix.lower().lstrip(".")
            mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext, "png")
            return f"data:image/{mime};base64," + base64.b64encode(Path(f).read_bytes()).decode()
    try:
        return "data:image/svg+xml;base64," + base64.b64encode(svg_secours(cap).encode()).decode()
    except Exception:
        return None


def _date(iso):
    d = datetime.fromisoformat(iso)
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


def _nb(n):
    return f"{int(n):,}".replace(",", " ")


def generer(moteur, svg_secours):
    c = moteur.c
    s = c["social"]
    prof = moteur.profil_ig()
    e = html.escape
    caps = {x["id"]: x for x in s.get("captures", [])}
    cache = {}

    def img(cid):
        if cid not in cache:
            cache[cid] = _image(caps[cid], svg_secours) if cid in caps else None
        return cache[cid]

    avatar = img(prof["avatar"]) if prof.get("avatar") else None
    posts = list(reversed(s.get("posts", [])))
    grille, fil = [], []
    for p in posts:
        u = img(p["capture_id"]) if p.get("capture_id") else None
        sous = (f"Partenariat rémunéré avec {e(p.get('marque') or p.get('mention') or '')}" if p.get("type") == "sponsorise" or p.get("marque")
                else e(p.get("lieu") or ""))
        visuel = (f'<img src="{u}" alt="">' if u else
                  f'<div class="resume"><b>{e(p.get("legende") or "")}</b>' +
                  (f'<span>{e(p["stats"].get("itineraire", ""))} · objectif {e(p["stats"].get("objectif", ""))}</span>' if p.get("stats") else "") + "</div>")
        grille.append(f'<a href="#p-{p["id"]}" class="tuile">{visuel}</a>')
        legende = e(p.get("legende") or "").replace("\n", "<br>")
        partage = f'<div class="partage">Repartagé par {e(", ".join(p["partage_par"]))}</div>' if p.get("partage_par") else ""
        fil.append(f'''<article id="p-{p["id"]}"><header><span class="av">{f'<img src="{avatar}" alt="">' if avatar else e(prof["nom"][:1].upper())}</span>
<div><b>{e(prof["pseudo"])}</b><small>{sous}</small></div></header>
<div class="visuel">{visuel}</div>
<div class="corps"><div class="likes">{_nb(p.get("likes", 0))} J'aime · {_nb(p.get("commentaires", 0))} commentaires</div>
<div class="leg"><b>{e(prof["pseudo"])}</b> {legende}</div>{partage}<time>{_date(p["horloge"])}</time></div></article>''')
    sp = c.get("sponsor")
    bio = "<br>".join(x for x in [e(prof.get("bio") or ""), "✈️ Tour du monde en solitaire",
                                  f"🤝 avec {e(sp['nom'])}" if sp and sp.get("actif") else "", f"🔗 {e(prof['lien'])}" if prof.get("lien") else ""] if x)
    return f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(prof["pseudo"])} · Altigram</title><style>
:root{{--fond:#fff;--texte:#111;--sec:#737373;--trait:#dbdbdb}}
@media (prefers-color-scheme:dark){{:root{{--fond:#000;--texte:#f5f5f5;--sec:#a8a8a8;--trait:#262626}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--fond);color:var(--texte);font:14px/1.4 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}}
main{{max-width:640px;margin:0 auto;padding:24px 16px 60px}}
.haut{{display:flex;gap:28px;align-items:center}}.haut .av{{width:96px;height:96px;flex:none}}
.av{{display:inline-grid;place-items:center;border-radius:50%;overflow:hidden;background:#3a3a3a;color:#fff;font-weight:700}}.av img{{width:100%;height:100%;object-fit:cover}}
h1{{font-size:20px;margin:0 0 8px;font-weight:600}}.cpt{{display:flex;gap:22px}}.cpt b{{display:block;font-size:16px}}
.bio{{margin:14px 0 20px}}.bio b{{display:block}}
.grille{{display:grid;grid-template-columns:repeat(3,1fr);gap:3px;border-top:1px solid var(--trait);padding-top:3px;margin-bottom:40px}}
.tuile{{aspect-ratio:1;overflow:hidden;background:#222;display:block;color:inherit;text-decoration:none}}.tuile img{{width:100%;height:100%;object-fit:cover;display:block}}
.resume{{height:100%;display:flex;flex-direction:column;justify-content:center;gap:6px;padding:12px;background:linear-gradient(135deg,#405de6,#c13584);color:#fff;font-size:12px;text-align:center}}
article{{border:1px solid var(--trait);border-radius:8px;margin:0 0 24px;overflow:hidden}}
article header{{display:flex;gap:10px;align-items:center;padding:10px 12px}}article header .av{{width:34px;height:34px;font-size:13px}}
article header small{{display:block;color:var(--sec);font-size:12px}}.visuel img{{width:100%;display:block}}.visuel .resume{{aspect-ratio:1}}
.corps{{padding:10px 12px 12px}}.likes{{font-weight:600;margin-bottom:4px}}.partage{{color:var(--sec);font-size:12px;margin-top:4px}}
time{{display:block;color:var(--sec);font-size:11px;text-transform:uppercase;margin-top:6px}}
footer{{color:var(--sec);font-size:12px;text-align:center}}
@media (max-width:480px){{.haut{{gap:16px}}.haut .av{{width:72px;height:72px}}.cpt{{gap:14px}}}}
</style></head><body><main>
<section class="haut"><span class="av">{f'<img src="{avatar}" alt="">' if avatar else e(prof["nom"][:1].upper())}</span>
<div><h1>{e(prof["pseudo"])}</h1><div class="cpt"><div><b>{_nb(len(posts))}</b>publications</div><div><b>{_nb(s.get("followers", 0))}</b>followers</div></div></div></section>
<div class="bio"><b>{e(prof["nom"])}</b>{bio}</div>
<div class="grille">{"".join(grille)}</div>
{"".join(fil) or "<p>Aucune publication.</p>"}
<footer>Exporté d'Altigram · Fly Around the World · {_date(moteur.horloge_actuelle().isoformat())}</footer>
</main></body></html>'''
