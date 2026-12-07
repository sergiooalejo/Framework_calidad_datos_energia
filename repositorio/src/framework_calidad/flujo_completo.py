"""Ejecución controlada del protocolo vigente con respaldo previo."""
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

PASOS = (
    ('Comprobar proyecto y datos', ['scripts/flujo_trabajo.py', 'validar']),
    ('Ejecutar calidad de datos (hito 3)', ['scripts/flujo_trabajo.py', 'ejecutar', 'hito3']),
    ('Verificar calidad de datos', ['-m', 'Code.data_quality.verificar']),
    ('Ejecutar experimentos vigentes (hito 4)', ['scripts/flujo_trabajo.py', 'ejecutar', 'hito4']),
    ('Verificar experimentos', ['-m', 'Code.experiments.verificar']),
)


def estado_muestra(root):
    """Compara las huellas de las tres entradas H4 registradas para la muestra."""
    root = Path(root)
    manifiesto = root / 'z_findings/results/external_validation/muestra_alertas_h4_v2_epm_50.manifiesto.json'
    try:
        entradas = json.loads(manifiesto.read_text(encoding='utf-8'))['entradas']
        actual = root / 'z_findings/results/experiments'
        for nombre in ('puntajes_reales.csv.gz', 'calibracion.csv', 'manifiesto.json'):
            hashes = [valor for ruta, valor in entradas.items() if Path(ruta).name == nombre]
            if len(hashes) != 1:
                return 'No se pudo comprobar la procedencia de la muestra.'
            if hashlib.sha256((actual / nombre).read_bytes()).hexdigest() != hashes[0]:
                return 'La muestra existente corresponde a entradas H4 diferentes; revisa su procedencia antes de usarla.'
        return 'Las entradas H4 coinciden con las registradas para la muestra existente.'
    except (OSError, KeyError, ValueError):
        return 'No se pudo comprobar la procedencia de la muestra existente.'


def ejecutar(root, progreso=None):
    root = Path(root)
    carpeta = root / 'z_findings' / 'respaldos'
    carpeta.mkdir(parents=True, exist_ok=True)
    bloqueo = carpeta / '.flujo_en_curso'
    try:
        with bloqueo.open('x', encoding='utf-8') as f:
            f.write('Ejecución en curso. No eliminar mientras esté activa.\n')
    except FileExistsError as exc:
        raise RuntimeError('Ya existe un bloqueo de ejecución. Si una ejecución anterior se interrumpió, comprueba que terminó antes de retirar z_findings/respaldos/.flujo_en_curso.') from exc
    respaldo = carpeta / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    registro = {'inicio_utc': datetime.now(timezone.utc).isoformat(), 'estado': 'en_curso', 'pasos': [],
                'respaldo': str(respaldo.relative_to(root))}
    try:
        respaldo.mkdir()
        for name in ('results', 'audits'):
            origen = root / 'z_findings' / name
            if origen.exists():
                shutil.copytree(origen, respaldo / name)
        def guardar():
            (respaldo / 'ejecucion.json').write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding='utf-8')
        guardar()
        for numero, (nombre, comando) in enumerate(PASOS, 1):
            if progreso:
                progreso(numero, nombre)
            resultado = subprocess.run([sys.executable, '-B', *comando], cwd=root, text=True,
                                       encoding='utf-8', errors='replace', capture_output=True)
            registro['pasos'].append({'nombre': nombre, 'codigo': resultado.returncode,
                                      'salida': resultado.stdout, 'error': resultado.stderr})
            guardar()
            if resultado.returncode:
                registro['estado'] = 'error'
                guardar()
                raise RuntimeError(f'Falló: {nombre}. Revisa el registro {respaldo.relative_to(root)}/ejecucion.json. {resultado.stderr[-1500:]}')
        registro['estado'] = 'correcto'
        registro['fin_utc'] = datetime.now(timezone.utc).isoformat()
        guardar()
        return respaldo
    finally:
        bloqueo.unlink(missing_ok=True)
