"""Flight numbers (SK1415) to radio callsigns (SAS1415), which is what aircraft transmit."""

from __future__ import annotations

import re

# IATA airline code -> ICAO callsign prefixes
AIRLINES: dict[str, tuple[str, ...]] = {
    k: tuple(v.split("/"))
    for k, v in (
        pair.split(":")
        for pair in (
            "SK:SAS DY:NOZ/NSZ D8:NSZ WF:WIF AY:FIN FI:ICE BT:BTI DX:DTR 6B:BLX TF:SCW RC:FLI GL:GRL N0:NBT "
            "LH:DLH BA:BAW AF:AFR KL:KLM FR:RYR U2:EZY/EJU W6:WZZ W4:WMT LX:SWR OS:AUA SN:BEL IB:IBE VY:VLG TP:TAP "
            "AZ:ITY LO:LOT EI:EIN A3:AEE OU:CTN JU:ASL RO:ROT FB:LZB HV:TRA TO:TVF EW:EWG X3:TUI BY:TOM LS:EXS VS:VIR "
            "UX:AEA TK:THY PC:PGT XQ:SXS LY:ELY "
            "DL:DAL UA:UAL AA:AAL WN:SWA B6:JBU AS:ASA F9:FFT NK:NKS AC:ACA WS:WJA AM:AMX LA:LAN/TAM AV:AVA CM:CMP "
            "G3:GLO AD:AZU "
            "EK:UAE QR:QTR EY:ETD SV:SVA GF:GFA WY:OMA KU:KAC FZ:FDB G9:ABY RJ:RJA MS:MSR ET:ETH AT:RAM KQ:KQA SA:SAA "
            "SQ:SIA TG:THA CX:CPA NH:ANA JL:JAL KE:KAL OZ:AAR QF:QFA NZ:ANZ AI:AIC 6E:IGO MH:MAS GA:GIA VN:HVN PR:PAL "
            "CI:CAL BR:EVA CA:CCA MU:CES CZ:CSN HU:CHH HY:UZB KC:KZR "
            "5X:UPS FX:FDX CV:CLX QY:BCS"
        ).split()
    )
}

_IATA = re.compile(r"^([A-Z0-9]{2})(\d{1,4}[A-Z]?)$")
_ICAO = re.compile(r"^([A-Z]{3})(\d{1,4}[A-Z]?)$")


def clean(value: str) -> str:
    """Upper case, letters and digits only."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _number_variants(number: str) -> list[str]:
    """27 is sent as SAS27 by some and SAS027 by others."""
    if not number.isdigit():
        return [number]
    short = number.lstrip("0") or "0"
    return list(dict.fromkeys([number, short, short.zfill(3)]))


def candidates(query: str) -> list[str]:
    """Callsigns a flight number or callsign can show up as, best guess first."""
    query = clean(query)
    if match := _ICAO.match(query):
        return [match[1] + n for n in _number_variants(match[2])]
    if (match := _IATA.match(query)) and match[1] in AIRLINES:
        return [prefix + n for prefix in AIRLINES[match[1]] for n in _number_variants(match[2])]
    return [query]
