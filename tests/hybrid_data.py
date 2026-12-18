"""Dati fittizi, tre viste locali sullo stesso catalogo. Non crea ACL."""

from pathlib import Path

from knowledge import files as fs
from knowledge import hybrid

RULES = {"comuni": ["demo-testi"], "ruoli": {"staff": ["demo-crm", "demo-onboarding"], "manager": ["demo-kpi"]},
         "bots": {"vendite": {"reparto": "sales", "base": ["demo-listino"]},
                  "acquisti": {"reparto": "acquisti", "base": ["demo-ordini"]}}}
PEOPLE = {"ada": {"vendite": {"ruoli": ["staff"], "aggiungi": ["demo-fiere"], "escludi": ["demo-onboarding"]}},
          "bruno": {"vendite": {"ruoli": ["manager"], "aggiungi": ["demo-privata"]}},
          "carla": {"acquisti": {}}}
ALL = {"demo-testi", "demo-crm", "demo-kpi", "demo-onboarding", "demo-fiere", "demo-listino", "demo-privata", "demo-lead", "demo-ordini"}


def skill(root, name):
    folder = root / "skills" / name
    folder.mkdir(parents=True)
    text = "Solo per testi ufficiali." if name == "demo-testi" else f"Procedura dimostrativa {name}."
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {text}\n---\n\n# Istruzioni {name}\n", encoding="utf-8")


def seal(path):
    fs.save(path / "release.json", {"version": "1.0.0", "files": fs.inventory(path, ("release.json", "esiti"))})


def publish(base, person, rules, revision):
    delivery = base / person / "Profilo"
    fs.save(delivery / "operatore.yaml", {"schema": 1, "operatore_id": person, "revisione": revision,
                                          "bots": hybrid.compose(rules, PEOPLE[person])})
    seal(delivery)


def seed(path):
    base = Path(path)
    sales, common, purchasing = base / "Vendite", base / "Comune", base / "Acquisti"
    for folder, slug in [(sales, "sales"), (common, "sistema"), (purchasing, "acquisti")]:
        (folder / "conoscenza").mkdir(parents=True)
        fs.save(folder / "reparto.yaml", {"reparto_id": slug})
        (folder / "conoscenza" / "guida.md").write_text(f"Guida {slug}: prima edizione", encoding="utf-8")
    for area, bot in [(sales, "vendite"), (sales, "altro"), (purchasing, "acquisti")]:
        folder = area / "bots" / bot
        fs.save(folder / "distribution.yaml", {"name": bot, "version": "1.0.0", "description": "Bot dimostrativo"})
        (folder / "SOUL.md").write_text(f"# {area.name}\nConsulta kb_leggi per le schede aziendali.\n", encoding="utf-8")
        seal(folder)
    skill(purchasing, "demo-ordini")
    for name in sorted(ALL - {"demo-privata", "demo-ordini"}):
        skill(common if name == "demo-testi" else sales, name)
    for area in [common, sales, purchasing]:
        seal(area / "skills")
    skill(base / "bruno/Profilo", "demo-privata")
    for person in PEOPLE:
        fs.save(base / person / "Deposito/operatore.yaml", {"operatore_id": person})
        publish(base, person, RULES, 1)


def paths(base, person):
    roots = [str(base / name) for name in ("Comune", "Vendite", "Acquisti")]
    return roots, str(base / person / "Profilo"), str(base / person / "Deposito")
