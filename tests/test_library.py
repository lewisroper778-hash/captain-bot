import os
import time

from reportlab.pdfgen import canvas


def pdf(path, pages):
    c = canvas.Canvas(str(path))
    for text in pages:
        for i, line in enumerate(text.split("\n")):
            c.drawString(50, 780 - 15 * i, line)
        c.showPage()
    c.save()
    os.utime(path, (time.time() - 60,) * 2)


def test_pdf_is_searchable_by_page(world_library):
    lib = world_library
    pdf(lib.folder / "A320 Guide.pdf", ["Introduction\nThis guide covers systems", "PACK 1 FAULT\nSet PACK 1 to OFF, wait, then reset.\nLimit is 260 C",
                                        "Hydraulics\nGreen system pressure is 3000 psi"])
    assert lib.sync() == ["Added A320 Guide.pdf (3 pages)"]
    assert lib.sync() == []
    best = lib.search("how do I clear a pack fault?")[0]
    assert (best.title, best.page) == ("A320 Guide", 2) and best.source == "A320 Guide, p.2"
    assert lib.search("green hydraulic pressure")[0].page == 3
    assert lib.search("cats and dogs please", strict=True) == []


def test_changed_and_deleted_files(world_library):
    lib = world_library
    file = lib.folder / "sop.txt"
    file.write_text("Taxi speed twenty knots")
    os.utime(file, (1, 1))
    lib.sync()
    file.write_text("Taxi speed thirty knots maximum")
    os.utime(file, (2, 2))
    lib.sync()
    assert [p.text for p in lib.search("taxi speed")] == ["Taxi speed thirty knots maximum"]
    assert lib.remove_manual("sop.txt") and not file.exists() and lib.search("taxi speed") == []
    assert not lib.remove_manual("../captain.db")


def test_broken_and_scanned_files_are_explained(world_library):
    lib = world_library
    (lib.folder / "bad.pdf").write_bytes(b"not a pdf")
    pdf(lib.folder / "scan.pdf", [""])
    report = " ".join(lib.sync())
    assert "Couldn't use bad.pdf" in report and "probably a scan" in report


def test_notes_win_and_can_be_forgotten(world_library):
    lib = world_library
    (lib.folder / "m.txt").write_text("APU start requires battery")
    lib.sync()
    ident = lib.add_note("APU start on our Fenix needs EFB ground power first", "Lewis")
    assert lib.search("APU start")[0].kind == "note"
    assert lib.remove_note(ident) and not lib.remove_note(ident)
    assert lib.search("APU start")[0].kind == "manual"


def test_search_survives_odd_text(world_library):
    for text in ('"', "AND OR NOT", "a*b(c)", "NEAR(", "😂", "'; DROP TABLE notes;--", "x" * 5000):
        world_library.search(text)
