import base64
import json
import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHARA_KEYWORD = b"chara"


def _pack_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """封裝單一 PNG Chunk（長度 + 類型 + 資料 + CRC32）"""
    length = struct.pack(">I", len(data))
    crc_val = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    crc = struct.pack(">I", crc_val)
    return length + chunk_type + data + crc


def _parse_hex_color(hex_color: str) -> tuple[int, int, int]:
    """解析 #RRGGBB 或 #RGB 為 (R, G, B) 元組"""
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if len(clean) != 6:
        return (43, 58, 74)  # 預設 #2B3A4A
    try:
        return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))
    except ValueError:
        return (43, 58, 74)


def generate_solid_png_bytes(
    width: int = 256,
    height: int = 256,
    hex_color: str = "#2B3A4A",
) -> bytes:
    """使用純 Python 標準庫生成帶微漸層質感的純色 PNG 位元組"""
    r0, g0, b0 = _parse_hex_color(hex_color)

    # IHDR: width, height, bit_depth=8, color_type=2 (RGB), compression=0, filter=0, interlace=0
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr_chunk = _pack_chunk(b"IHDR", ihdr_data)

    # 建立帶細微垂直明暗層次與外框線的掃描線資料（每列開頭 filter byte = 0）
    raw_rows = bytearray()
    for y in range(height):
        # 輕微垂直明暗變化 (-8 ~ +8) 營造卡面質感
        shade = int(((height / 2 - y) / max(1, height)) * 14)
        rr = max(0, min(255, r0 + shade))
        gg = max(0, min(255, g0 + shade))
        bb = max(0, min(255, b0 + shade))

        raw_rows.append(0)  # Filter type 0 (None)
        if y < 3 or y >= height - 3:
            # 頂部與底部微亮邊框
            br = min(255, r0 + 28)
            bg = min(255, g0 + 28)
            bb_edge = min(255, b0 + 28)
            raw_rows.extend(bytes((br, bg, bb_edge)) * width)
        else:
            br = min(255, r0 + 28)
            bg = min(255, g0 + 28)
            bb_edge = min(255, b0 + 28)
            edge_px = bytes((br, bg, bb_edge)) * 3
            mid_px = bytes((rr, gg, bb)) * max(0, width - 6)
            raw_rows.extend(edge_px + mid_px + edge_px)

    compressed = zlib.compress(bytes(raw_rows), level=6)
    idat_chunk = _pack_chunk(b"IDAT", compressed)
    iend_chunk = _pack_chunk(b"IEND", b"")

    return PNG_SIGNATURE + ihdr_chunk + idat_chunk + iend_chunk


def _iter_png_chunks(png_bytes: bytes) -> list[tuple[bytes, bytes]]:
    """解構 PNG 所有 Chunks，回傳 [(chunk_type, chunk_data), ...]"""
    if not png_bytes.startswith(PNG_SIGNATURE):
        raise ValueError("無效的 PNG 檔案標頭（非標準 PNG 格式）。")

    chunks: list[tuple[bytes, bytes]] = []
    pos = len(PNG_SIGNATURE)
    total = len(png_bytes)

    while pos + 8 <= total:
        length = struct.unpack(">I", png_bytes[pos:pos + 4])[0]
        chunk_type = png_bytes[pos + 4:pos + 8]
        data_start = pos + 8
        data_end = data_start + length
        crc_end = data_end + 4
        if crc_end > total:
            raise ValueError("PNG 檔案資料區段不完整或已損毀。")
        chunk_data = png_bytes[data_start:data_end]
        chunks.append((chunk_type, chunk_data))
        pos = crc_end
        if chunk_type == b"IEND":
            break

    return chunks


def embed_chara_metadata(png_bytes: bytes, char_data: dict) -> bytes:
    """
    將角色資料字典序列化為 UTF-8 JSON -> Base64，
    寫入 PNG 的 tEXt chunk (keyword='chara') 並插入於 IEND 之前。
    若原圖已存在舊的 chara tEXt chunk，則自動替換。
    """
    chunks = _iter_png_chunks(png_bytes)

    json_str = json.dumps(char_data, ensure_ascii=False, separators=(",", ":"))
    b64_payload = base64.b64encode(json_str.encode("utf-8"))
    text_chunk_data = CHARA_KEYWORD + b"\x00" + b64_payload
    chara_chunk = _pack_chunk(b"tEXt", text_chunk_data)

    out_parts = [PNG_SIGNATURE]
    inserted = False

    for c_type, c_data in chunks:
        # 過濾既有的 chara 標籤避免重複
        if c_type == b"tEXt" and c_data.startswith(CHARA_KEYWORD + b"\x00"):
            continue
        if c_type == b"IEND":
            out_parts.append(chara_chunk)
            inserted = True
        out_parts.append(_pack_chunk(c_type, c_data))

    if not inserted:
        out_parts.append(chara_chunk)
        out_parts.append(_pack_chunk(b"IEND", b""))

    return b"".join(out_parts)


def extract_chara_metadata(png_bytes: bytes) -> dict | None:
    """從 PNG 位元組解析 tEXt chunk 中的 chara JSON 資料，找不到時回傳 None"""
    chunks = _iter_png_chunks(png_bytes)
    for c_type, c_data in chunks:
        if c_type == b"tEXt":
            sep_idx = c_data.find(b"\x00")
            if sep_idx == -1:
                continue
            keyword = c_data[:sep_idx]
            if keyword == CHARA_KEYWORD:
                b64_bytes = c_data[sep_idx + 1:]
                raw_json = base64.b64decode(b64_bytes).decode("utf-8-sig")
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict):
                    return parsed
    return None


def read_char_card(file_path: Path) -> dict:
    """
    統一讀取角色卡：
    - .png：優先解析 PNG tEXt chunk 中的 'chara' Base64 JSON
    - .json：直接以 UTF-8-SIG 解析純文字 JSON
    """
    if not file_path.exists():
        raise FileNotFoundError(f"找不到角色卡檔案：{file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError(f"角色卡 JSON 格式錯誤：{file_path}")
        return data

    if suffix == ".png":
        png_bytes = file_path.read_bytes()
        data = extract_chara_metadata(png_bytes)
        if data is None:
            raise ValueError(f"PNG 檔案未包含有效的 'chara' 角色卡 metadata：{file_path}")
        return data

    raise ValueError(f"不支援的角色卡檔案格式：{file_path.suffix}")


def write_char_card_png(
    dest_png_path: Path,
    char_data: dict,
    source_png_path: Path | None = None,
    default_hex_color: str = "#2B3A4A",
) -> Path:
    """
    將角色資料寫入 PNG 角色卡：
    1. 若指定 source_png_path（且為有效 PNG），保留其原圖像素與尺寸重新封裝 metadata
    2. 否則若 dest_png_path 已存在且為有效 PNG，保留既有卡面圖像更新 metadata
    3. 否則自動生成 256x256 純色質感預設 PNG 並寫入 metadata
    """
    base_png_bytes: bytes | None = None

    if source_png_path is not None and source_png_path.exists():
        raw = source_png_path.read_bytes()
        if not raw.startswith(PNG_SIGNATURE):
            raise ValueError("來源底圖必須為標準 PNG 格式檔案。")
        base_png_bytes = raw
    elif dest_png_path.exists():
        raw = dest_png_path.read_bytes()
        if raw.startswith(PNG_SIGNATURE):
            base_png_bytes = raw

    if base_png_bytes is None:
        base_png_bytes = generate_solid_png_bytes(
            width=256, height=256, hex_color=default_hex_color
        )

    final_png = embed_chara_metadata(base_png_bytes, char_data)
    dest_png_path.parent.mkdir(parents=True, exist_ok=True)
    dest_png_path.write_bytes(final_png)
    return dest_png_path