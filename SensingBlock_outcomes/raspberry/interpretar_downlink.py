"""Interpretacio del NOU downlink acordat pel grup (encara no provat en hardware).

Format: 3 bytes: [msg_type=0x01, health, action].
Els missatges son codis de DEMOSTRACIO d'una aplicacio, no diagnosi
ni instruccions mediques verificades.
La prova antiga 02 00 01 96 NO te aquest format i no s'ha d'interpretar aixi.
"""

HEALTH = {0: "GOOD", 1: "STABLE", 2: "WARNING", 3: "CRITICAL"}
ACTIONS = {
    0: "NONE",
    1: "REST",
    2: "TAKE MEDICATION",
    3: "REPEAT MEASUREMENT",
    4: "VISIT DOCTOR",
    5: "CALL 112",
}


def interpretar_downlink(hex_bytes):
    """Interpreta '01 02 03' o bytes equivalents; rebutja formats diferents.

    Retorna dict amb camps textuals o None quan el format no es reconegut.
    No executa accions automatiques.
    """
    try:
        if isinstance(hex_bytes, (bytes, bytearray)):
            dades = bytes(hex_bytes)
        else:
            dades = bytes.fromhex(str(hex_bytes).strip())
    except (ValueError, TypeError):
        return None

    if len(dades) != 3 or dades[0] != 0x01:
        return None
    estat = HEALTH.get(dades[1])
    accio = ACTIONS.get(dades[2])
    if estat is None or accio is None:
        return None
    return {"tipus": dades[0], "estat": estat, "accio": accio}
