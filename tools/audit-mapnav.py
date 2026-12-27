#!/usr/bin/env python3
"""Read-only MapNav audit. Does not export any map names, coordinates or instructions.

Run with a legally supplied original JEWELS.MAP. Optionally compare the original
Lingo dump ZIP with the map. Only counts and numeric indexing are reported.
"""
import argparse
import hashlib
import re
import struct
import zipfile
from pathlib import Path


def audit_map(data):
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def word(pos):
        require(0 <= pos <= len(data) - 2, "truncated word")
        return struct.unpack_from(">H", data, pos)[0]

    def align(pos):
        return pos + (pos % 2)

    require(len(data) >= 6, "truncated map header")
    node_count, hotspot_count, first_node = struct.unpack_from(">HHH", data)
    require(0 < node_count < 32768 and first_node < node_count, "invalid node count/first index")
    pos = 6
    nodes = []
    for i in range(node_count):
        require(pos + 9 <= len(data), f"truncated node {i + 1}")
        count, offset = word(pos + 2), word(pos + 6)
        end = pos + 9 + data[pos + 8]
        require(end <= len(data), f"truncated node name {i + 1}")
        name = data[pos + 9:end].decode("latin-1")
        nodes.append((count, offset, name))
        pos = align(end)
    table_end = pos
    require(len({name for _, _, name in nodes}) == node_count, "duplicate node names")
    require(sum(count for count, _, _ in nodes) == hotspot_count, "header hotspot count mismatch")

    ranges = []
    conditions = instructions = 0
    for i, (count, offset, _) in enumerate(nodes):
        pos = offset
        for j in range(count):
            at = f"node {i + 1}, hotspot {j + 1}"
            require(table_end <= pos <= len(data) - 17, f"invalid hotspot offset ({at})")
            size = word(pos)
            end = pos + size
            require(size >= 17 and end <= len(data), f"invalid hotspot size ({at})")
            condition = align(pos + 17 + data[pos + 16])
            require(condition <= end, f"truncated evaluation name ({at})")
            for _ in range(word(pos + 14)):
                require(condition + 8 <= end, f"truncated condition ({at})")
                size = word(condition)
                condition_end = condition + size
                require(size >= 8 and condition_end <= end, f"invalid condition size ({at})")
                instruction = condition + 8
                for _ in range(word(condition + 6)):
                    require(instruction + 3 <= condition_end, f"truncated instruction ({at})")
                    instruction = align(instruction + 3 + data[instruction + 2])
                    require(instruction <= condition_end, f"invalid instruction size ({at})")
                    instructions += 1
                conditions += 1
                condition = condition_end
            ranges.append((pos, end))
            pos = end
    ranges.sort()
    require(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])), "overlapping hotspot records")
    print(f"MAP SHA-256: {hashlib.sha256(data).hexdigest()}")
    print(f"PASS: {node_count} nodes, {hotspot_count} hotspots, {conditions} conditions, {instructions} instructions")
    print(f"Hotspot records contiguous: {all(a[1] == b[0] for a, b in zip(ranges, ranges[1:]))}")
    return nodes


def audit_legacy_hidden(data, nodes, node, hotspot):
    """Model the original Windows MapNav hidden table, not a proposed engine fix."""
    # The original DLL initializes one byte per hotspot by walking records
    # consecutively from the first record. Confirm that this is equivalent
    # to the parsed node ordering before predicting any initial flag.
    flat = []
    pos = next((offset for count, offset, _ in nodes if count), None)
    for i, (count, offset, _) in enumerate(nodes, 1):
        if count and pos != offset:
            raise ValueError("legacy sequential hidden table differs from node ordering")
        for j in range(1, count + 1):
            flat.append((i, j, int(data[pos + 12] != 0)))
            pos += struct.unpack_from(">H", data, pos)[0]
    index = sum(count for count, _, _ in nodes[:node - 1]) + hotspot - 1
    print(f"Legacy hidden table index: {index} (zero-based)")
    if not 0 <= index < len(flat):
        print("Legacy hidden access outside allocated table; no value predicted")
        return
    target_node, target_hotspot, initial = flat[index]
    print(f"Legacy hidden target: Lingo node {target_node}, hotspot {target_hotspot}")
    print(f"Legacy initial flag: {initial} (live flag may change)")


def audit_save_requests(nodes, dump):
    # The optional authoring check is specific to the game's original save
    # helpers. Neither their source nor the map's contents are redistributed.
    with zipfile.ZipFile(dump) as archive:
        save = archive.read("dumps/cipher/stage/shared.dxr-MovieScript-406.lingo").decode("latin-1")
        restore = archive.read("dumps/cipher/shared.dxr-MovieScript-1004.lingo").decode("latin-1")
    requests = re.findall(r'(?i)setHideShowString\("([^"]+)"\)', save)
    if not requests:
        raise ValueError("save-state helper requests not found")
    by_name = {name.lower(): (i + 1, count) for i, (count, _, name) in enumerate(nodes)}
    invalid = []
    for request in requests:
        match = re.fullmatch(r"(.+)H([0-9])", request, re.I)
        if not match or match[1].lower() not in by_name:
            raise ValueError("named hotspot request does not match map")
        node, size = by_name[match[1].lower()]
        hotspot = int(match[2])
        if not 1 <= hotspot <= size:
            invalid.append((request, node, hotspot, size))
    print(f"Original save-state requests: {len(requests)}, invalid: {len(invalid)}")
    for request, node, hotspot, size in invalid:
        print(f"  Lingo node {node}, hotspot {hotspot}, available {size} (no names shown)")
        for handler in ("showHotSpotByName", "hideHotSpotByName"):
            body = re.search(r"(?im)^on " + handler + r"\b[\s\S]*?(?=^on\b|\Z)", restore)
            if not body:
                raise ValueError("restore handler not found")
            # Verify against the original helper's general W...S... branch
            # and its explicit name comparisons; report only matching status.
            generic = (
                len(request) >= 3 and request[0].upper() == "W" and request[2].upper() == "S"
                and '(char 1 of hotSpotName = "W") and (char 3 of hotSpotName = "S")' in body[0]
            )
            explicit = bool(re.search(r'(?i)if hotSpotName = "' + re.escape(request) + r'" then', body[0]))
            print(f"    {handler}: known generic or explicit matching branch: {generic or explicit}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("--dump-zip", type=Path, help="optional original Lingo script dump, not included")
    parser.add_argument("--node", type=int, help="one-based Lingo node index")
    parser.add_argument("--hotspot", type=int, help="one-based Lingo hotspot index")
    parser.add_argument("--legacy-hidden", action="store_true", help="compare Windows DLL flattened hidden-table indexing")
    args = parser.parse_args()
    if (args.node is None) != (args.hotspot is None):
        parser.error("--node and --hotspot must be supplied together")
    if args.legacy_hidden and args.node is None:
        parser.error("--legacy-hidden requires --node and --hotspot")
    try:
        data = args.map.read_bytes()
        nodes = audit_map(data)
        if args.node is not None:
            if not 1 <= args.node <= len(nodes):
                raise ValueError("requested node does not exist")
            count = nodes[args.node - 1][0]
            valid = 1 <= args.hotspot <= count
            print(f"Lingo node {args.node}: {count} hotspots; query {args.hotspot}: {'valid' if valid else 'out of range'}")
            if args.legacy_hidden:
                audit_legacy_hidden(data, nodes, args.node, args.hotspot)
        if args.dump_zip is not None:
            audit_save_requests(nodes, args.dump_zip)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Audit failed: {exc}\n")


if __name__ == "__main__":
    main()
