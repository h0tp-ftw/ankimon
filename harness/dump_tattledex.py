#!/usr/bin/env python3
"""Extract in-game Tattledex descriptions from a Super Mariomon .gba ROM."""

import argparse
import csv
import json
import struct
from pathlib import Path

# Standard pokeemerald Gen 3 character map (plus Super Mariomon punctuation)
GEN3_CHARMAP = {
    0x00: " ",
    0x36: ";",
    0x5C: "(",
    0x5D: ")",
    0x86: ">",
    0xAB: "!",
    0xAC: "?",
    0xAD: ".",
    0xAE: "-",
    0xB0: "...",
    0xB1: '"',
    0xB2: '"',
    0xB3: "'",
    0xB4: "'",
    0xB5: "♂",
    0xB6: "♀",
    0xB8: ",",
    0xBA: "/",
    0xF0: ":",
    0xFA: " ",
    0xFB: " ",
    0xFE: " ",
}
for _i in range(10):
    GEN3_CHARMAP[0xA1 + _i] = chr(ord("0") + _i)
for _i in range(26):
    GEN3_CHARMAP[0xBB + _i] = chr(ord("A") + _i)
    GEN3_CHARMAP[0xD5 + _i] = chr(ord("a") + _i)

GEN3_ENCODE = {
    v: k
    for k, v in GEN3_CHARMAP.items()
    if len(v) == 1 and k not in (0xFA, 0xFB, 0xFE)
}
GEN3_ENCODE[" "] = 0x00

POKEDEX_ENTRY_STRIDE = 36


def encode_gen3(text: str, terminate: bool = True) -> bytes:
    """Encode an ASCII string into Gen 3 bytes."""
    raw = bytes(GEN3_ENCODE[ch] for ch in text)
    return raw + b"\xff" if terminate else raw


def decode_gen3(rom: bytes, offset: int, max_len: int = 512) -> str | None:
    """Decode a 0xFF-terminated Gen 3 string at `offset`, collapsing line breaks."""
    if offset < 0 or offset >= len(rom):
        return None
    out: list[str] = []
    i = offset
    end = min(len(rom), offset + max_len)
    while i < end:
        b = rom[i]
        if b == 0xFF:
            return " ".join("".join(out).split())
        if b in (0xFD, 0xFC):  # variable placeholder / text control code
            i += 2
            continue
        ch = GEN3_CHARMAP.get(b)
        if ch is None:
            return None
        out.append(ch)
        i += 1
    return None


def _find_all(haystack: bytes, needle: bytes) -> list[int]:
    hits: list[int] = []
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            break
        hits.append(idx)
        start = idx + 1
    return hits


def find_pokedex_table(rom: bytes) -> int:
    """Locate the description pointer of entry #1 (Piranha Plant / 20001) in gPokedexEntries."""
    piranha_prefix = encode_gen3("An invasive, hostile weed.", terminate=False)
    jabble_prefix = encode_gen3("A tiny mosquito-like creature.", terminate=False)

    for str_off in _find_all(rom, piranha_prefix):
        ptr_bytes = struct.pack("<I", 0x08000000 + str_off)
        for tbl_off in _find_all(rom, ptr_bytes):
            jabble_ptr_off = tbl_off + 135 * POKEDEX_ENTRY_STRIDE
            if jabble_ptr_off + 4 > len(rom):
                continue
            jabble_ptr = struct.unpack_from("<I", rom, jabble_ptr_off)[0]
            j_off = jabble_ptr - 0x08000000
            if 0 <= j_off < len(rom) and rom[j_off : j_off + len(jabble_prefix)] == jabble_prefix:
                return tbl_off

    raise RuntimeError("Could not locate Mariomon gPokedexEntries table in ROM.")


def extract_all(rom_path: Path) -> dict[int, str]:
    """Extract Mariomon Tattledex descriptions keyed by Ankimon species_id (20001..20162)."""
    rom = rom_path.read_bytes()
    base_ptr_off = find_pokedex_table(rom)
    rom_end = 0x08000000 + len(rom)

    def read_dex_index(dex_idx: int) -> str | None:
        ptr = struct.unpack_from("<I", rom, base_ptr_off + dex_idx * POKEDEX_ENTRY_STRIDE)[0]
        if 0x08000000 <= ptr < rom_end:
            return decode_gen3(rom, ptr - 0x08000000)
        return None

    results: dict[int, str] = {}
    # 20001..20152 map 1:1 to Tattledex indices 0..151
    for idx in range(152):
        txt = read_dex_index(idx)
        if txt:
            results[20001 + idx] = txt

    # Ankimon 20160 (Virus Fever) and 20161 (Virus Weird) map to Tattledex 152 and 153
    for species_id, dex_idx in ((20160, 152), (20161, 153)):
        txt = read_dex_index(dex_idx)
        if txt:
            results[species_id] = txt

    # Alternate battle forms share their base species' Tattledex entry:
    # 20153 Fuzzy Swarm -> 20056 Fuzzy, 20154 Rex (Squished) -> 20046 Rex,
    # 20155..20157 Hammer Bro forms -> 20031 Hammer Bro,
    # 20158 Uproot (Naked) -> 20089 Uproot, 20159 Wiggler (Angry) -> 20041 Wiggler,
    # 20162 Super Sonic -> 20151 Spoiler
    form_to_base = {
        20153: 20056,
        20154: 20046,
        20155: 20031,
        20156: 20031,
        20157: 20031,
        20158: 20089,
        20159: 20041,
        20162: 20151,
    }
    for form_id, base_id in form_to_base.items():
        if base_id in results:
            results[form_id] = results[base_id]

    return results


def update_csv(csv_path: Path, descriptions: dict[int, str]) -> int:
    """Update `flavor_text` in `pokemon_species_flavor_text.csv` for English (language_id=9) rows.

    Preserves the vanilla rows byte-for-byte (LF endings and existing quoting)
    and only rewrites the Mariomon tail (`20001..20162`) with LF endings.
    """
    import io

    raw_text = csv_path.read_text(encoding="utf-8")
    first_line = raw_text.splitlines()[0]
    fieldnames = next(csv.reader([first_line]))

    marker = "\n20001,"
    split_pos = raw_text.find(marker)
    if split_pos != -1:
        prefix = raw_text[: split_pos + 1]
        tail_text = first_line + "\n" + raw_text[split_pos + 1 :]
        rows = list(csv.DictReader(io.StringIO(tail_text)))
    else:
        prefix = first_line + "\n"
        rows = list(csv.DictReader(io.StringIO(raw_text)))

    updated = 0
    for row in rows:
        sid = int(row["species_id"])
        if sid in descriptions and row.get("language_id") == "9":
            row["flavor_text"] = descriptions[sid]
            updated += 1

    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fieldnames, lineterminator="\n")
    writer.writerows(rows)
    csv_path.write_text(prefix + out.getvalue(), encoding="utf-8", newline="")
    return updated


def update_json(json_path: Path, descriptions: dict[int, str]) -> int:
    """Update `pokedex_flavor.json` for Ankidex with extracted Mariomon descriptions."""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    updated = 0
    for sid, text in descriptions.items():
        data[str(sid)] = text
        updated += 1
    json_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return updated


def main() -> None:
    ap = argparse.ArgumentParser(description="Dump Super Mariomon Tattledex descriptions from .gba")
    ap.add_argument("rom", type=Path, help="Path to patched Super Mariomon .gba ROM")
    ap.add_argument("--out", type=Path, help="Optional JSON output path")
    ap.add_argument("--apply", type=Path, help="Optional path to pokemon_species_flavor_text.csv to update")
    ap.add_argument("--apply-json", type=Path, help="Optional path to ankidex/pokedex_flavor.json to update")
    args = ap.parse_args()

    descriptions = extract_all(args.rom)
    print(f"Extracted {len(descriptions)}/162 descriptions.")
    for sample_id in (20001, 20108, 20136, 20160, 20161):
        print(f"  {sample_id}: {descriptions.get(sample_id, '<missing>')}")

    if args.out:
        args.out.write_text(json.dumps(descriptions, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {args.out}")

    if args.apply:
        count = update_csv(args.apply, descriptions)
        print(f"Updated {count} rows in {args.apply}")

    if args.apply_json:
        count = update_json(args.apply_json, descriptions)
        print(f"Updated {count} entries in {args.apply_json}")


if __name__ == "__main__":
    main()
