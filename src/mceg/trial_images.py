"""Compare PNG pixels and every page of a PDF at a fixed resolution."""

import subprocess


DPI = 144


def _render(path):
    prefix = path.with_suffix("")
    command = ["pdftoppm", "-r", str(DPI), "-png", str(path), str(prefix)]
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True)
    pages = sorted(path.parent.glob(prefix.name + "-*.png"))
    if result.returncode or not pages or b"Error:" in result.stderr:
        raise ValueError("Failed to render PDF with pdftoppm")
    return pages


def compare_images(reference, candidate):
    try:
        from PIL import Image, ImageChops, __version__
    except ImportError as exc:
        raise ValueError("Install Pillow to compare images") from exc

    def pixels(path):
        # Check the IHDR bit depth before Pillow can reduce a 16-bit RGB file.
        with path.open("rb") as stream:
            header = stream.read(25)
        if len(header) != 25 or header[24] > 8:
            raise ValueError("Expected a PNG with at most eight bits per channel")
        try:
            with Image.open(path, formats=["PNG"]) as image:
                if image.n_frames != 1:
                    raise ValueError("Expected a single-frame PNG")
                return image.convert("RGBA")
        except Image.DecompressionBombError as exc:
            raise ValueError("Image exceeds Pillow's safety limit") from exc

    metrics = dict(pillow=__version__, max_channel_delta=0, pages=[])
    if reference.suffix == ".pdf":
        version = subprocess.run(["pdftoppm", "-v"], capture_output=True)
        metrics.update(dpi=DPI, renderer=version.stderr.decode(errors="replace").split("\n")[0])
        left, right = _render(reference), _render(candidate)
    elif reference.suffix == ".png":
        left, right = [reference], [candidate]
    else:
        raise ValueError("Use image rules with PNG or PDF files")
    if len(left) != len(right):
        raise ValueError("PDF page counts differ")
    for page, (a, b) in enumerate(zip(left, right), 1):
        x, y = pixels(a), pixels(b)
        if x.size != y.size:
            raise ValueError(f"Image dimensions differ on page {page}")
        delta = max(high for _, high in ImageChops.difference(x, y).getextrema())
        metrics["pages"].append(dict(page=page, width=x.width, height=x.height, max_channel_delta=delta))
        metrics["max_channel_delta"] = max(metrics["max_channel_delta"], delta)
    return metrics
