def write_manifest(path, contents):
    # Stage beside the destination so the final rename stays on the same filesystem.
    temporary = path.with_suffix(".new")
    temporary.write_text(contents, encoding="utf-8")
    # Use a sibling temporary file to keep the replacement on one filesystem.
    temporary.replace(path)


def remove_manifest(path):
    # The caller shows "already removed" for FileNotFoundError, so propagate it.
    # TODO: tidy this
    # path.unlink(missing_ok=True)
    path.unlink()
