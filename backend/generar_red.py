"""
Neural Flow Baq - Generador de red SUMO
Ejecuta este script UNA VEZ para generar intersection.net.xml correctamente.

Uso:
    python generar_red.py
"""
import os, sys, subprocess, platform, textwrap

# ── Localizar SUMO_HOME ────────────────────────────────────────────────────────
SUMO_HOME = os.environ.get("SUMO_HOME", "")
if not SUMO_HOME:
    SUMO_HOME = r"C:\Program Files (x86)\Eclipse\Sumo" if platform.system() == "Windows" else "/usr/share/sumo"

EXE = ".exe" if platform.system() == "Windows" else ""
NETCONVERT = os.path.join(SUMO_HOME, "bin", f"netconvert{EXE}")
if not os.path.exists(NETCONVERT):
    NETCONVERT = f"netconvert{EXE}"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(SCRIPT_DIR, "sumo_config")
os.makedirs(OUT_DIR, exist_ok=True)

# ── Nodos ──────────────────────────────────────────────────────────────────────
nodes_xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<nodes>
    <node id="N" x="0"    y="300"  type="dead_end"/>
    <node id="S" x="0"    y="-300" type="dead_end"/>
    <node id="E" x="300"  y="0"    type="dead_end"/>
    <node id="W" x="-300" y="0"    type="dead_end"/>
    <node id="C" x="0"    y="0"    type="traffic_light"/>
</nodes>
"""

# ── Aristas (una por sentido, sin opuesto) ─────────────────────────────────────
# Solo cuatro aristas de entrada + cuatro de salida.
# netconvert inferirá conexiones y la lógica TL automáticamente.
edges_xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<edges>
    <edge id="NS"  from="N" to="C" numLanes="3" speed="13.89" priority="12"/>
    <edge id="SN"  from="S" to="C" numLanes="3" speed="13.89" priority="12"/>
    <edge id="EW"  from="E" to="C" numLanes="3" speed="13.89" priority="12"/>
    <edge id="WE"  from="W" to="C" numLanes="3" speed="13.89" priority="12"/>
    <edge id="NS_out" from="C" to="S" numLanes="3" speed="13.89" priority="12"/>
    <edge id="SN_out" from="C" to="N" numLanes="3" speed="13.89" priority="12"/>
    <edge id="EW_out" from="C" to="W" numLanes="3" speed="13.89" priority="12"/>
    <edge id="WE_out" from="C" to="E" numLanes="3" speed="13.89" priority="12"/>
</edges>
"""

# ── Conexiones explícitas ──────────────────────────────────────────────────────
connections_xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<connections>
    <connection from="NS"  to="NS_out" fromLane="0" toLane="0"/>
    <connection from="NS"  to="NS_out" fromLane="1" toLane="1"/>
    <connection from="NS"  to="NS_out" fromLane="2" toLane="2"/>
    <connection from="SN"  to="SN_out" fromLane="0" toLane="0"/>
    <connection from="SN"  to="SN_out" fromLane="1" toLane="1"/>
    <connection from="SN"  to="SN_out" fromLane="2" toLane="2"/>
    <connection from="EW"  to="EW_out" fromLane="0" toLane="0"/>
    <connection from="EW"  to="EW_out" fromLane="1" toLane="1"/>
    <connection from="EW"  to="EW_out" fromLane="2" toLane="2"/>
    <connection from="WE"  to="WE_out" fromLane="0" toLane="0"/>
    <connection from="WE"  to="WE_out" fromLane="1" toLane="1"/>
    <connection from="WE"  to="WE_out" fromLane="2" toLane="2"/>
</connections>
"""

nodes_path = os.path.join(OUT_DIR, "_tmp.nod.xml")
edges_path = os.path.join(OUT_DIR, "_tmp.edg.xml")
conn_path  = os.path.join(OUT_DIR, "_tmp.con.xml")
net_path   = os.path.join(OUT_DIR, "intersection.net.xml")

for path, content in [(nodes_path, nodes_xml), (edges_path, edges_xml), (conn_path, connections_xml)]:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

print(f"Usando netconvert: {NETCONVERT}")
print(f"Generando:         {net_path}")

cmd = [
    NETCONVERT,
    "--node-files",       nodes_path,
    "--edge-files",       edges_path,
    "--connection-files", conn_path,
    "--output-file",      net_path,
    "--tls.guess",        "true",          # netconvert genera la lógica TL automáticamente
    "--tls.default-type", "static",
    "--no-warnings",      "false",
    "--junctions.corner-detail", "5",
    "--sidewalks.guess",  "false",
    "--crossings.guess",  "false",
]

result = subprocess.run(cmd, capture_output=True, text=True)

for path in [nodes_path, edges_path, conn_path]:
    try: os.remove(path)
    except: pass

if result.returncode == 0 and os.path.exists(net_path):
    print(f"\n✓ Red generada: {net_path}  ({os.path.getsize(net_path):,} bytes)")

    # ── Mostrar los IDs de carriles generados para actualizar config.py ──────
    import xml.etree.ElementTree as ET
    tree = ET.parse(net_path)
    root = tree.getroot()
    lanes = [lane.get("id") for edge in root.findall("edge")
             for lane in edge.findall("lane")
             if not edge.get("id", "").startswith(":")]

    print("\nCarriles generados (necesitas estos IDs en config.py):")
    for l in sorted(lanes):
        print(f"  {l}")

    # Separar NS vs EW automáticamente
    ns_lanes = [l for l in lanes if l.startswith("NS") or l.startswith("SN")]
    ew_lanes = [l for l in lanes if l.startswith("EW") or l.startswith("WE")]
    print(f"\nNS_LANES = {ns_lanes}")
    print(f"EW_LANES = {ew_lanes}")
    print("\nCopia esas dos listas en backend/config.py (reemplaza NS_LANES y EW_LANES)")
    print("\nAhora ejecuta: python api.py")
else:
    print("\n✗ Error:")
    print(result.stdout[-3000:])
    print(result.stderr[-3000:])
    sys.exit(1)