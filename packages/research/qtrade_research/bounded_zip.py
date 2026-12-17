from zipfile import ZipFile

MAX_BUNDLE_BYTES = 16 * 1024 * 1024


def read_zip_member(archive: ZipFile, name: str, limit: int) -> bytes:
    entry = archive.getinfo(name)
    if entry.file_size > limit or entry.flag_bits & 1:
        raise ValueError("The session bundle contains an oversized or encrypted entry")
    with archive.open(entry) as member:
        content = member.read(limit + 1)
    if len(content) != entry.file_size or len(content) > limit:
        raise ValueError("The session archive entry size is invalid")
    return content
