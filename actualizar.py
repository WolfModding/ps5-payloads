"""Actualiza payloads.json e icons.json: última versión de cada fuente de fuentes.json, copiada en la release
«payloads» de este repositorio (si el autor borra una versión, a nadie se le rompe nada).
Uso: python actualizar.py   (necesita gh con sesión o GH_TOKEN)."""
import base64
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

AQUI = Path(__file__).parent
REPO = os.environ.get("GITHUB_REPOSITORY", "WolfModding/ps5-payloads")
TAG = "payloads"
BASE = f"https://github.com/{REPO}/releases/download/{TAG}/"
NOMBRE = "WolF MoDDinG 🐺"


def gh(*a):
    return subprocess.run(["gh", *a], capture_output=True, text=True, check=True, encoding="utf-8").stdout


def api(ruta):
    return json.loads(gh("api", ruta))


def elegir(assets, f):
    """El archivo de la release: el que cumple «asset», o el único .elf/.bin/.zip."""
    if f.get("asset"):
        c = [a for a in assets if re.fullmatch(f["asset"], a["name"], re.I)]
    else:
        c = [a for a in assets if a["name"].lower().endswith((".elf", ".bin"))] or \
            [a for a in assets if a["name"].lower().endswith(".zip")]
    if len(c) != 1:
        raise ValueError(f"{len(c)} candidatos en {[a['name'] for a in assets]}")
    return c[0]


def descargar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "WolfModding-payloads"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def binario(datos, nombre):
    """Si es un zip, saca el .elf/.bin de dentro."""
    if not nombre.lower().endswith(".zip"):
        return datos, Path(nombre).suffix
    z = zipfile.ZipFile(io.BytesIO(datos))
    dentro = [n for n in z.namelist() if n.lower().endswith((".elf", ".bin"))]
    if len(dentro) != 1:
        raise ValueError(f"zip con {dentro}")
    return z.read(dentro[0]), Path(dentro[0]).suffix


def version_segura(tag):
    return re.sub(r"[^0-9A-Za-z._-]", "_", tag)


OFICIAL = "https://itsplk.github.io/ps5-payloads-mirror/"


def iconos_oficiales():
    """Iconos PNG reales del repositorio oficial del Payload Manager, por id y por nombre."""
    leer = lambda f: json.loads(urllib.request.urlopen(OFICIAL + f, timeout=60).read())
    cat, ic = leer("payloads_v2.json")["payloads"], leer("icons.json")["icons"]
    por = {}
    for x in cat:
        if x.get("icon_key") in ic:
            por[x["id"]] = por[normal(x["name"])] = ic[x["icon_key"]]
    return por


def normal(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def iniciales(nombre):
    """Sin icono oficial: iniciales del payload (no son de WolF, así que nada de su cara)."""
    letras = "".join(w[0] for w in re.split(r"[\s_-]+", nombre) if w)[:2].upper() or nombre[:2].upper()
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='128' height='128'>"
           f"<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#39ff14'/>"
           f"<stop offset='1' stop-color='#0a8f2a'/></linearGradient></defs>"
           f"<rect width='128' height='128' rx='28' fill='url(#g)'/><rect x='6' y='6' width='116' height='116' rx='23' fill='#0d1117'/>"
           f"<text x='64' y='82' font-family='Arial,sans-serif' font-size='48' font-weight='bold' fill='#39ff14' "
           f"text-anchor='middle'>{letras}</text></svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def main():
    fuentes = json.loads((AQUI / "fuentes.json").read_text(encoding="utf-8"))
    previo = {p["id"]: p for p in json.loads((AQUI / "payloads.json").read_text(encoding="utf-8")).get("payloads", [])} \
        if (AQUI / "payloads.json").exists() else {}
    try:
        gh("release", "view", TAG, "-R", REPO)
    except subprocess.CalledProcessError:
        gh("release", "create", TAG, "-R", REPO, "--title", "Payloads WolF MoDDinG",
           "--notes", "Copia de los payloads de payloads.json. Cada uno es obra de su autor (enlace en «source»).")
    subidos = {a["name"]: a["id"] for a in api(f"repos/{REPO}/releases/tags/{TAG}")["assets"]}
    salida, errores, nuevos = [], [], []
    for f in fuentes:
        try:
            rel = api(f"repos/{f['repo']}/releases/latest")
            a = elegir(rel["assets"], f)
            nombre_arch = f"{f['id']}_{version_segura(rel['tag_name'])}"
            ya = next((n for n in subidos if Path(n).stem == nombre_arch), None)
            ant = previo.get(f["id"], {})
            if ya and ant.get("filename") == ya and ant.get("asset_updated") == a["updated_at"]:
                p = ant  # mismo archivo que la última vez: no se descarga otra vez
            else:
                datos, ext = binario(descargar(a["browser_download_url"]), a["name"])
                arch = nombre_arch + ext
                with tempfile.TemporaryDirectory() as t:
                    (Path(t) / arch).write_bytes(datos)
                    gh("release", "upload", TAG, str(Path(t) / arch), "-R", REPO, "--clobber")
                subidos[arch] = 0
                nuevos.append(f"{f['nombre']} {rel['tag_name']}")
                p = {"filename": arch, "url": BASE + arch, "checksum": hashlib.sha256(datos).hexdigest()}
            dueno = f["repo"].split("/")[0]
            salida.append({
                "id": f["id"], "name": f["nombre"], "filename": p["filename"], "url": p["url"],
                "description": f["descripcion"], "version": rel["tag_name"],
                "last_update": rel["published_at"][:10], "category": f["categoria"], "checksum": p["checksum"],
                "author": dueno, "source": f"https://github.com/{f['repo']}",
                "details_url": f"https://raw.githubusercontent.com/{f['repo']}/HEAD/README.md",
                "icon_key": f["id"], "asset_updated": a["updated_at"], **({"video": f["video"]} if f.get("video") else {})})
        except Exception as e:  # si falla una fuente se queda la versión anterior
            errores.append(f"{f['id']}: {e}")
            if f["id"] in previo:
                salida.append(previo[f["id"]])
    catalogo = {"name": NOMBRE, "icons_url": "icons.json",
                "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                "payloads": salida}
    (AQUI / "payloads.json").write_text(json.dumps(catalogo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        oficiales = iconos_oficiales()
    except Exception as e:  # si el oficial no responde, se quedan los iconos de antes
        errores.append(f"iconos oficiales: {e}")
        oficiales = json.loads((AQUI / "icons.json").read_text(encoding="utf-8"))["icons"]
    iconos = {"icons": {f["id"]: oficiales.get(f["id"]) or oficiales.get(normal(f["nombre"])) or iniciales(f["nombre"]) for f in fuentes}}
    (AQUI / "icons.json").write_text(json.dumps(iconos, indent=1) + "\n", encoding="utf-8")
    usados = {p["filename"] for p in salida}
    for n, i in subidos.items():  # versiones viejas fuera de la release
        if n not in usados and i:
            gh("api", "-X", "DELETE", f"repos/{REPO}/releases/assets/{i}")
    print(f"{len(salida)} payloads; nuevos: {nuevos or 'ninguno'}")
    for e in errores:
        print("ERROR", e)


if __name__ == "__main__":
    main()
